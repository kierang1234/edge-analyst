"""Build and send the two emails. Confidence is a 0-100 rating of how much lines up: it is NOT a chance of
winning. Every evidence figure printed here is read from a results file, the scan's measured history or
the journal, with its sample size; anything else says "untested"."""
from __future__ import annotations

import html
import os
import re
import smtplib
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
from pathlib import Path

import numpy as np
import pandas as pd

from . import smc
from .draw import chart_png

ROOT = Path(__file__).resolve().parents[2]
SITE = "https://edge-analyst.onrender.com"
STOCKS = ["NVDA", "AAPL", "MSFT", "AMZN", "GOOGL", "META", "AVGO", "TSLA", "AMD", "NFLX", "MU", "PLTR", "COIN", "CRWD"]
SKIP = {"QQQ", "SPY"}  # the same markets as US100 / US500
HIGH = 50
WARNING = ("No setup has passed validation, so none of these is an approved trade. They are the system's best current candidates. "
           "Paper trade them or treat them as ideas to check yourself.")
CONF_NOTE = ("Confidence is a 0-100 rating of how much lines up right now (50+ shows as High). It is not a chance of winning, and it is "
             "untested as a predictor: the Library study found no single confluence that clearly separated winners from losers.")
# Local (Mac) send times, chosen to land about 30 minutes before Tokyo, London and New York, and roughly 4-hourly otherwise.
SETUP_TIMES = [(23, 30), (3, 30), (7, 30), (11, 30), (14, 0), (18, 30)]
MOVER_TIME = (15, 15)
LATE_LIMIT_MIN = 40  # a Mac that wakes later than this skips the send rather than mailing old setups


def in_window(now: datetime, times: list) -> bool:
    for h, m in times:
        for day in (0, -1):
            due = (now + timedelta(days=day)).replace(hour=h, minute=m, second=0, microsecond=0)
            if due <= now <= due + timedelta(minutes=LATE_LIMIT_MIN):
                return True
    return False


def markets_open(utc: datetime) -> bool:
    """Index futures are shut from Friday 22:00 to Sunday 22:00 UTC."""
    d, h = utc.weekday(), utc.hour
    return not (d == 5 or (d == 4 and h >= 22) or (d == 6 and h < 22))


def tier(score) -> str:
    return "High" if score >= HIGH else "Medium" if score >= 30 else "Low"


def cost_adjusted_rr(plan: dict, cost_r) -> float | None:
    rr = plan.get("rr_tp1")
    if rr is None:
        return None
    c = cost_r or 0.0
    return round((rr - c) / (1 + c), 2)


def pick_setups(cards: list, n: int = 10) -> list:
    """US100 first whatever its score, then the highest confidence, one entry per market."""
    usable = [c for c in cards if (c.get("plan") or {}).get("entry") and (c.get("plan") or {}).get("stop") and c["symbol"] not in SKIP]
    usable.sort(key=lambda c: (c["symbol"] != "US100", -(c.get("score") or 0)))
    return usable[:n]


def evidence_line(card: dict) -> str:
    o = card.get("odds") or {}
    if not o.get("n"):
        return "Measured history: untested for this market and plan."
    bits = [f"{o['n']} past trades"]
    if o.get("p_profit") is not None:
        bits.append(f"{o['p_profit']:.0f}% profitable")
    if o.get("exp_r") is not None:
        bits.append(f"{o['exp_r']:+.2f}R average after estimated costs")
    if o.get("own_os") is not None:
        bits.append(f"{o['own_os']:+.2f}R on the out-of-sample part")
    return ("Measured on this market's recent Yahoo history: " + ", ".join(bits) +
            (". Marked as having an edge." if o.get("has_edge") else ". Not enough to count as an edge."))


def age_minutes(bars: list, tf: str) -> int:
    secs = {"5m": 300, "15m": 900, "1H": 3600, "1D": 86400}.get(tf, 3600)
    return int((time.time() - bars[-1]["t"] - secs) / 60)


def event_risk(symbol: str) -> list:
    try:
        from ..altdata.calendar import event_risk as er
        now = pd.Timestamp.now(tz="UTC")
        out = []
        for e in er(symbol, now, now + pd.Timedelta(days=3))[:4]:
            e = dict(e)
            out.append(f"{e.get('event') or e.get('kind')} ({e.get('when_et')})")
        return out
    except Exception:
        return ["Event calendar unavailable: check manually"]


def journal_record() -> str:
    """How the system's own logged scan plans did by confidence band: the real test of the rating."""
    try:
        from ..journal import Journal
        rows = Journal().plans("source='scan' AND status='settled' AND triggered=1", limit=100000)
    except Exception:
        return "Results by confidence: unavailable (the journal database couldn't be reached)."
    hi, lo = [], []
    for p in rows:
        m = re.search(r'"score":(\d+)', p.get("snapshot") or "")
        if m and p.get("realised_r") is not None:
            (hi if int(m.group(1)) >= HIGH else lo).append(p["realised_r"])

    def fmt(name, r):
        if not r:
            return f"{name}: no settled plans yet"
        a = np.array(r)
        return f"{name}: {len(a)} settled, {(a > 0).mean() * 100:.0f}% won, {a.mean():+.2f}R average" + (" (too few to judge)" if len(a) < 30 else "")
    return "How logged scan plans have done by confidence so far: " + fmt("High", hi) + "; " + fmt("Low/Medium", lo) + "."


E = html.escape


def _card_html(i: int, c: dict, cid: str, have: list, lack: list, events: list, extra: str = "") -> str:
    p = c["plan"]
    score = c.get("score") or 0
    t = tier(score)
    color = "#16a34a" if t == "High" else "#d97706" if t == "Medium" else "#6b7280"
    side = p.get("side", c.get("side", "")).upper()
    rr = cost_adjusted_rr(p, (c.get("odds") or {}).get("cost_r"))
    rows = [("Entry", f"{p['entry']:,.2f}", p.get("entry_note") or ""), ("Stop loss", f"{p['stop']:,.2f}", ""),
            ("Target 1", f"{p['tp1']:,.2f}" if p.get("tp1") else "–", f"{p.get('rr_tp1', '–')}R"), ("Target 2", f"{p['tp2']:,.2f}" if p.get("tp2") else "–", f"{p.get('rr_tp2', '–')}R"),
            ("Reward to risk after est. costs", f"{rr}R" if rr is not None else "untested", "T1; costs are unconfirmed estimates"),
            ("Hold", c.get("hold") or "", f"Timeframe {c.get('tf', '')}")]
    table = "".join(f'<tr><td style="padding:3px 10px 3px 0;color:#6b7280">{E(a)}</td><td style="padding:3px 10px 3px 0;font-weight:700">{E(str(b))}</td><td style="color:#6b7280;font-size:12px">{E(str(d))}</td></tr>' for a, b, d in rows)
    lst = lambda xs, mark, col: "".join(f'<div style="font-size:13px"><span style="color:{col}">{mark}</span> {E(x)}</div>' for x in xs)
    link = f"{SITE}/?m=trade&t={E(c['symbol'])}"
    return f"""<div style="border:1px solid #e5e7eb;border-radius:10px;padding:14px;margin:14px 0;font-family:Arial,sans-serif;color:#111">
<div style="font-size:17px;font-weight:700">{i}. {E(c.get('name') or c['symbol'])} &middot; {E(side)}
<span style="background:{color};color:#fff;border-radius:12px;padding:2px 10px;font-size:13px;margin-left:6px">Confidence {score}/100 &middot; {t}</span></div>
<div style="color:#6b7280;font-size:13px;margin:3px 0 8px">Scan verdict: {E(str(c.get('verdict') or ''))} &middot; {E(str(c.get('trend_label') or ''))} &middot; Price {c.get('price')} &middot; <b>NOT VALIDATED</b></div>
{extra}<img src="cid:{cid}" alt="Chart of {E(c['symbol'])}" style="width:100%;max-width:760px;border-radius:6px">
<table style="border-collapse:collapse;margin:8px 0;font-size:14px">{table}</table>
<div style="font-size:13px;margin:6px 0"><b>Evidence.</b> {E(evidence_line(c))}</div>
<div style="margin:6px 0"><b style="font-size:13px">Confluences lined up</b>{lst(have, '&#10003;', '#16a34a') or '<div style="font-size:13px;color:#6b7280">None</div>'}{lst(lack, '&#10007;', '#dc2626')}</div>
<div style="margin:6px 0"><b style="font-size:13px">For</b>{lst((c.get('pros') or [])[:5], '+', '#16a34a')}<b style="font-size:13px">Against / what invalidates it</b>{lst((c.get('cons') or [])[:5], '&minus;', '#dc2626')}
<div style="font-size:13px">A close through the stop ({p['stop']:,.2f}) invalidates the plan.</div></div>
<div style="font-size:13px;margin:6px 0"><b>Event risk, next 3 days:</b> {E('; '.join(events)) if events else 'none on the calendar'}</div>
<a href="{link}" style="display:inline-block;background:#2563eb;color:#fff;text-decoration:none;padding:9px 16px;border-radius:8px;font-size:14px;font-weight:700">View on Edge Analyst</a>
<span style="font-size:12px;color:#6b7280;margin-left:8px">If you take it, log it from the Journal button there.</span></div>"""


def build_card(i: int, c: dict, extra: str = "") -> tuple:
    bars = [b for b in c["series"] if b.get("c") is not None][-300:]
    z = smc.detect(bars)
    have, lack = smc.confluences(c, bars, z)
    side = (c["plan"].get("side") or c.get("side") or "").upper()
    png = chart_png(c, bars, z, f"{c['symbol']} {c.get('tf', '')} {side}   Confidence {c.get('score') or 0}/100   NOT VALIDATED")
    cid = f"chart{i}"
    return _card_html(i, c, cid, have, lack, event_risk(c["symbol"]), extra), cid, png


def _page(title: str, intro: str, cards: str, foot: str) -> str:
    return f"""<div style="max-width:800px;margin:auto;font-family:Arial,sans-serif;color:#111">
<h2 style="margin:0 0 6px">{E(title)}</h2>
<div style="background:#fef3c7;border-radius:8px;padding:10px;font-size:14px;margin:8px 0">{E(WARNING)}</div>
<div style="font-size:14px;margin:8px 0">{intro}</div>{cards}
<div style="font-size:12px;color:#6b7280;margin-top:14px">{foot}<br>{E(CONF_NOTE)}<br>Prices come from Yahoo and may be delayed. US100 is charted from Nasdaq futures shifted to the index level, so your broker's prices may differ by a few points. Costs are unconfirmed estimates. Not financial advice; paper trading only.</div></div>"""


def build_setups(cards: list, failed: list, session: str) -> dict:
    picks = pick_setups(cards)
    parts, images = [], []
    for i, c in enumerate(picks, 1):
        h, cid, png = build_card(i, c)
        parts.append(h)
        images.append((cid, png))
    age = [age_minutes(c["series"], c.get("tf", "1H")) for c in picks if c.get("series")]
    note = f"{len(picks)} setups, US100 first, then by confidence. Newest chart data is {min(age) if age else '?'} minutes old."
    if len(picks) < 5:
        note += " Fewer than 5 markets had a usable plan this time."
    if failed:
        note += f" Couldn't load: {', '.join(f['symbol'] for f in failed)}."
    top = picks[0] if picks else None
    subject = f"Edge {session}: " + (f"{top['symbol']} {top['plan'].get('side', '')} {top.get('score', 0)}/100 + {len(picks) - 1} more" if top else "no usable setups")
    return {"subject": subject, "html": _page(f"Best setups: {session}", E(note), "".join(parts), E(journal_record())), "images": images}


# ---------------------------------------------------------------- big-mover watch
def _events_evidence() -> str:
    """The event-study rows, read from EVENTS.md."""
    try:
        got = []
        for line in (ROOT / "EVENTS.md").read_text().splitlines():
            m = line.split("|")
            if len(m) > 9 and m[1].strip() in ("insider_buy_follow", "congress_buy_follow"):
                name = "Insider buys" if m[1].strip().startswith("insider") else "Congress buys"
                got.append(f"{name}: {m[4].strip()} trades, {m[5].strip()} won, {m[6].strip()} average, {m[3].strip()}, percentile {m[8].strip()} against random entries")
        return "In-sample only, today's Nasdaq-100 stocks (survivorship bias): " + "; ".join(got) + "."
    except OSError:
        return "Insider and congress signals: untested."


def public_filings(symbol: str, store=None) -> dict:
    """Recent filings by the date they became PUBLIC, never the trade date (that would be look-ahead)."""
    from ..altdata.store import AltStore
    store = store or AltStore()
    now = pd.Timestamp.now(tz="UTC").tz_localize(None)
    a = store.load("insider", "symbol=? AND filing_date>=?", (symbol, str((now - pd.Timedelta(days=30)).date())))
    buys = a[a["code"] == "P"] if len(a) else a
    sells = a[a["code"] == "S"] if len(a) else a
    c = store.load("congress", "ticker=? AND filing_date>=?", (symbol, str((now - pd.Timedelta(days=45)).date())))
    kinds = c["type"].astype(str).str.upper() if len(c) else pd.Series(dtype=str)
    return {"insider_buyers": int(buys["owner"].nunique()) if len(buys) else 0, "insider_sellers": int(sells["owner"].nunique()) if len(sells) else 0,
            "insider_buy_value": float(buys["value"].sum()) if len(buys) else 0.0,
            "congress_buys": int(kinds.str.startswith("P").sum()) if len(c) else 0, "congress_sells": int(kinds.str.startswith("S").sum()) if len(c) else 0}


def mover_score(rvol: float, flow: float, f: dict, above_vwap: bool) -> tuple:
    """(score 0-100, 'rise' or 'fall', reasons). A heuristic built from volume, flow and public filings; untested."""
    up = flow >= 0
    pts, why = min(40.0, max(0.0, (rvol - 1) * 40)), [f"Volume {rvol:.1f}x normal for this time of day"]
    pts += min(30.0, abs(flow) / 0.5 * 30)
    why.append(f"Estimated order flow {flow * 100:+.0f}% net {'buying' if up else 'selling'} (from price bars, not the real tape)")
    if up == above_vwap:
        pts += 10
        why.append(f"Price {'above' if up else 'below'} session VWAP")
    if up:
        if f["insider_buyers"]:
            pts += 10 + 5 * (f["insider_buyers"] > 1)
            why.append(f"{f['insider_buyers']} insider buyer(s) publicly filed in the last 30 days (${f['insider_buy_value']:,.0f})")
        if f["congress_buys"]:
            pts += 5
            why.append(f"{f['congress_buys']} congress purchase(s) filed in the last 45 days")
    else:
        if f["insider_sellers"] >= 3:
            pts += 10
            why.append(f"{f['insider_sellers']} insiders publicly filed sales in the last 30 days (many are pre-planned)")
        if f["congress_sells"]:
            pts += 5
            why.append(f"{f['congress_sells']} congress sale(s) filed in the last 45 days")
    return int(round(min(100.0, pts))), "rise" if up else "fall", why


def scan_mover(symbol: str, max_age_min: int = 45) -> dict | None:
    from ..data.rvol import rvol_time_of_day
    from ..flow import _signed_volume
    from ..providers import YahooProvider
    df = YahooProvider(symbol).prices("60d", "15m")
    if df is None or len(df) < 100:
        return None
    df = df.copy()
    df.index = df.index.tz_convert("UTC")
    df = df[df.index + pd.Timedelta(minutes=15) <= pd.Timestamp.now(tz="UTC")]  # completed bars only
    r = rvol_time_of_day(df, "15m")
    if r.empty or pd.isna(r["cum_rvol"].iloc[-1]):
        return None
    last = r.index[-1]
    if pd.Timestamp.now(tz="UTC") - last > pd.Timedelta(minutes=max_age_min):
        return None  # no session running
    day = last.tz_convert("America/New_York").date()
    s = df.loc[r.index[[i.tz_convert("America/New_York").date() == day for i in r.index]]]
    vol = float(s["Volume"].sum())
    flow = float(_signed_volume(s).sum() / vol) if vol else 0.0
    vwap = float((((s["High"] + s["Low"] + s["Close"]) / 3) * s["Volume"]).sum() / vol) if vol else float(s["Close"].iloc[-1])
    px = float(s["Close"].iloc[-1])
    return {"symbol": symbol, "rvol": float(r["cum_rvol"].iloc[-1]), "flow": flow, "above_vwap": px > vwap, "price": px,
            "move": (px / float(df[df.index < s.index[0]]["Close"].iloc[-1]) - 1) * 100, "day_high": float(s["High"].max()), "day_low": float(s["Low"].min())}


def rank_movers(symbols: list, top: int = 8) -> tuple:
    with ThreadPoolExecutor(4) as ex:
        rows = list(ex.map(lambda s: _safe(scan_mover, s), symbols))
    out = []
    for m in filter(None, rows):
        if m["rvol"] < 1.2:
            continue
        f = _safe(public_filings, m["symbol"]) or {"insider_buyers": 0, "insider_sellers": 0, "insider_buy_value": 0.0, "congress_buys": 0, "congress_sells": 0}
        m["score"], m["dir"], m["why"] = mover_score(m["rvol"], m["flow"], f, m["above_vwap"])
        out.append(m)
    return sorted(out, key=lambda x: -x["score"])[:top], sum(1 for x in rows if x)


def _safe(fn, *a):
    try:
        return fn(*a)
    except Exception:
        return None


def filings_through() -> str:
    try:
        from ..altdata.store import AltStore
        a = AltStore().load("insider", "filing_date>=?", ("2020-01-01",))
        return str(a["filing_date"].max())[:10]
    except Exception:
        return "unknown"


def mover_plan(m: dict, atr: float) -> dict:
    """Entry beyond the session extreme in the surge's direction; stop 1 ATR back; targets 1.5R and 3R. Untested."""
    up = m["dir"] == "rise"
    sgn = 1 if up else -1
    entry = m["day_high"] if up else m["day_low"]
    return {"side": "long" if up else "short", "entry": entry, "stop": entry - sgn * atr, "tp1": entry + sgn * 1.5 * atr, "tp2": entry + sgn * 3 * atr,
            "rr_tp1": 1.5, "rr_tp2": 3.0, "atr": atr, "risk_points": atr,
            "entry_note": f"Only on a 15-minute close beyond today's {'high' if up else 'low'}"}


def build_movers(movers: list, cards: dict, scanned: int) -> dict:
    parts, images = [], []
    for i, m in enumerate(movers, 1):
        c = cards.get(m["symbol"])
        if not c or not (c.get("plan") or {}).get("entry"):
            continue
        want = "long" if m["dir"] == "rise" else "short"
        clash = "" if c["plan"].get("side") == want else f'<div style="color:#dc2626;font-size:13px;font-weight:700">The higher-timeframe scan leans {E(c["plan"].get("side", ""))}, against this surge: extra caution.</div>'
        atr = c["plan"].get("atr") or c["plan"].get("risk_points") or m["price"] * 0.005
        c = {**c, "plan": mover_plan(m, float(atr)), "side": want, "score": m["score"], "odds": {"cost_r": (c.get("odds") or {}).get("cost_r")}}
        why = "".join(f'<div style="font-size:13px">&bull; {E(x)}</div>' for x in m["why"])
        extra = f"""<div style="background:#f3f4f6;border-radius:8px;padding:8px;margin:6px 0"><b>Big-mover watch {m['score']}/100: possible {m['dir']}</b> &middot; {m['move']:+.1f}% today {why}
<div style="font-size:13px;margin-top:4px">When to sell: at target 1 or 2, or 15 minutes before the New York close at the latest.</div></div>{clash}"""
        h, cid, png = build_card(len(parts) + 1, c, extra)
        parts.append(h)
        images.append((cid, png))
    intro = (f"Scanned {scanned} stocks in the New York session. A volume surge means the big money is already arriving, so this can't get you in ahead of it: "
             "it finds moves in progress, ranked by volume, estimated order flow and recent public filings. The watch score is untested. "
             f"<br><br><b>What past filings data showed.</b> {E(_events_evidence())} Insider data is public filings through {E(filings_through())}.")
    if not parts:
        intro += "<br><br><b>No stock had an unusual volume surge at this check.</b>"
    subject = f"Edge big-mover watch: {movers[0]['symbol']} {movers[0]['score']}/100 + {len(parts) - 1} more" if parts else "Edge big-mover watch: no surges"
    return {"subject": subject, "html": _page("Big-mover watch: New York session", intro, "".join(parts), ""), "images": images}


# ---------------------------------------------------------------- sending
def creds() -> tuple:
    from ..data.alpaca import load_dotenv
    load_dotenv()
    f, t, p = os.environ.get("QS_EMAIL_FROM"), os.environ.get("QS_EMAIL_TO"), os.environ.get("QS_EMAIL_APP_PASSWORD")
    if not (f and t and p):
        raise SystemExit("Email isn't set up yet: run python -m quantscreen.notify setup")
    return f, t, p.replace(" ", "")


def send(mail: dict) -> None:
    sender, to, pw = creds()
    msg = EmailMessage()
    msg["Subject"], msg["From"], msg["To"] = mail["subject"], sender, to
    msg.set_content("This email needs HTML to show the charts. " + WARNING)
    msg.add_alternative(mail["html"], subtype="html")
    body = msg.get_payload()[1]
    for cid, png in mail["images"]:
        body.add_related(png, "image", "png", cid=f"<{cid}>", filename=f"{cid}.png")
    with smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=60) as s:
        s.login(sender, pw)
        s.send_message(msg)


def session_label(now: datetime) -> str:
    h = now.hour + now.minute / 60
    if h >= 22 or h < 3:
        return "Asia open"
    if h < 7:
        return "Asia session"
    if h < 11:
        return "London open"
    if h < 13.5:
        return "London session"
    if h < 16:
        return "New York open"
    return "New York session"


def run_setups() -> dict:
    from app.pack import run_scan
    from ..scan import TRADE_UNIVERSE
    cards, failed = run_scan("trade", "hours", TRADE_UNIVERSE + STOCKS, None, max_age_s=60)
    return build_setups(cards, failed, session_label(datetime.now()))


def run_movers() -> dict:
    from app.pack import run_scan
    from ..data.universe import NASDAQ100_LIQUID
    from ..scan import INVEST_UNIVERSE
    movers, scanned = rank_movers(list(dict.fromkeys(NASDAQ100_LIQUID + INVEST_UNIVERSE)))
    cards = {}
    if movers:
        got, _ = run_scan("trade", "1h", [m["symbol"] for m in movers], None, max_age_s=60)
        cards = {c["symbol"]: c for c in got}
    return build_movers(movers, cards, scanned)

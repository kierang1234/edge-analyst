"""Build and send the two emails. Confidence is a 0-100 rating of how much lines up: it is NOT a chance of
winning. Every evidence figure printed here is read from a results file, the scan's measured history or
the journal, with its sample size; anything else says "untested"."""
from __future__ import annotations

import html
import json
import os
import re
import smtplib
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

from . import confluence, confluence_v2, confluence_v3, smc, track
from .draw import chart_png

ROOT = Path(__file__).resolve().parents[2]
SITE = "https://edge-analyst.onrender.com"
T212_LIST = ROOT / "data" / "t212_cfds.txt"
FX_PAIRS = ["EURUSD", "GBPUSD", "USDJPY", "AUDUSD", "NZDUSD", "USDCAD", "USDCHF", "EURGBP", "EURJPY", "GBPJPY", "AUDJPY", "EURCHF", "EURAUD", "GBPAUD"]
STOCKS = ["NVDA", "AAPL", "MSFT", "AMZN", "GOOGL", "META", "AVGO", "TSLA", "AMD", "NFLX", "MU", "PLTR", "COIN", "CRWD"]
SKIP = {"QQQ", "SPY"}  # the same markets as US100 / US500
# Not emailed: thinly traded futures, crypto (not in the user's Trading 212 CFD list), and bonds (user's call on 10 Nov 2026,
# after they lost -0.49R a trade over 529 in-sample trades: research/RESULTS.md).
FAVOURITES = ["US100", "US500", "GOLD", "OIL", "DE40"]  # the user's main markets: listed first, checks unchanged
VOLUME_PROXY = {"DE40": "EXS1.DE"}  # the DAX index has no volume on Yahoo; the iShares Core DAX ETF trades the same Xetra hours
NOT_EMAILED = {"LUMBER", "RICE", "FCATTLE", "LCATTLE", "LEANHOG", "SOYMEAL", "SOYOIL", "COTTON", "BTCUSD", "ETHUSD",
               "US10YR", "USBOND", "US5YR", "US2YR", "UBOND"}
MIN_STOCK_DOLLAR_VOL = 300e6  # average traded value per session a stock or ETF needs to be emailed
# What Trading 212 calls each market, so a card can be found in the app.
T212_NAME = {"US100": "TECH100", "US500": "USA500", "US30": "USA30", "US2000": "USA2000", "DE40": "GER40", "JP225": "JPN225",
             "GOLD": "XAUUSD", "SILVER": "XAGUSD", "OIL": "CRUDE", "VIX": "VOLX"}
HIGH = 50
WARNING = ("No setup has passed validation, so none of these is an approved trade. They are the system's best current candidates. "
           "Paper trade them or treat them as ideas to check yourself.")
CONF_NOTE = ("Confidence is a 0-100 rating of how much lines up right now (50+ shows as High). It is not a chance of winning, and it is "
             "untested as a predictor: the Library study found no single confluence that clearly separated winners from losers.")
RULES_NOTE = ("Passing the checks does not make a trade high-probability. This rule set is untested, so its win rate is unknown until it has been "
              "forward tested. Order flow is estimated from price bars, not the real tape.")
# Local (Mac) send times, chosen to land about 30 minutes before Tokyo, London and New York, and roughly 4-hourly otherwise.
# Hourly at 5 past, from 07:05 to 21:05 Mac (UK) time. Only slots inside the London or New York session send (sessions_open),
# so the window follows both clocks when either changes for daylight saving.
SETUP_TIMES = [(h, 5) for h in range(7, 22)]
LONDON_HOURS, NEW_YORK_HOURS = ((8, 0), (16, 30)), ((9, 30), (16, 0))
MOVER_TIME = (15, 15)
LATE_LIMIT_MIN = 40  # a Mac that wakes later than this skips the send rather than mailing old setups


def due_slot(now: datetime, times: list) -> datetime | None:
    """The latest scheduled time within LATE_LIMIT_MIN before now, or None."""
    best = None
    for h, m in times:
        for day in (0, -1):
            due = (now + timedelta(days=day)).replace(hour=h, minute=m, second=0, microsecond=0)
            if due <= now <= due + timedelta(minutes=LATE_LIMIT_MIN) and (best is None or due > best):
                best = due
    return best


def in_window(now: datetime, times: list) -> bool:
    for h, m in times:
        for day in (0, -1):
            due = (now + timedelta(days=day)).replace(hour=h, minute=m, second=0, microsecond=0)
            if due <= now <= due + timedelta(minutes=LATE_LIMIT_MIN):
                return True
    return False


def sessions_open(utc: datetime) -> bool:
    """True while the London (08:00-16:30 London time) or New York (09:30-16:00 New York time, 13:00 on a half day) session is open.
    Weekdays only; not on NYSE holidays, nor on 25 / 26 December and 1 January for London."""
    from zoneinfo import ZoneInfo

    from ..data.sessions import ny_close_min
    for tz, (a, b) in (("Europe/London", LONDON_HOURS), ("America/New_York", NEW_YORK_HOURS)):
        loc = utc.astimezone(ZoneInfo(tz))
        if tz == "America/New_York":
            m = ny_close_min(loc.date())
            if m is None:
                continue
            b = divmod(m, 60)
        elif (loc.month, loc.day) in ((12, 25), (12, 26), (1, 1)):
            continue
        if loc.weekday() < 5 and a <= (loc.hour, loc.minute) < b:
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
    secs = TF_SECS.get(tf, 3600)
    return int((time.time() - bars[-1]["t"] - secs) / 60)


def alt_local() -> bool:
    """Is the full public-data database here? On the Mac yes; in the cloud (GitHub Actions) no, and an empty one would
    otherwise read as 'no filings', which is wrong: there, events come from the committed snapshot and filings say unavailable."""
    from ..altdata.store import DB_PATH
    try:
        from ..altdata.store import AltStore
        return DB_PATH.exists() and len(AltStore(DB_PATH).load("events")) > 0
    except Exception:
        return False


def event_risk(symbol: str) -> list:
    try:
        from ..altdata.calendar import event_risk as er
        from ..altdata.calendar import filter_events
        now = pd.Timestamp.now(tz="UTC")
        if alt_local():
            rows = er(symbol, now, now + pd.Timedelta(days=3))
        else:
            from ..altdata.snapshot import load_for_site
            snap = load_for_site()
            rows = filter_events(snap.get("events", []), symbol, now, now + pd.Timedelta(days=3))
            if not snap or (now - pd.Timestamp(snap["generated_at"])).days > 7:
                return ["Event calendar out of date (snapshot over 7 days old): check manually"] + [f"{e['event']} ({e['when_et']})" for e in rows[:3]]
        out = []
        for e in rows[:4]:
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
TF_SECS = {"5m": 300, "15m": 900, "1H": 3600, "4H": 14400, "1D": 86400}
UK, NY, HK = ZoneInfo("Europe/London"), ZoneInfo("America/New_York"), ZoneInfo("Asia/Hong_Kong")
PROXY = {"US100": "QQQ", "US500": "SPY"}  # ETFs that stand in for the index when reading news, holders and options


def _card_html(i: int, c: dict, charts: list, extra: str = "") -> str:
    """charts: [(cid, label)] shown in order (4H, 1H, 15m)."""
    p = c["plan"]
    score = c.get("score") or 0
    t = tier(score)
    color = "#16a34a" if t == "High" else "#d97706" if t == "Medium" else "#6b7280"
    side = p.get("side", c.get("side", "")).upper()
    rr = cost_adjusted_rr(p, (c.get("odds") or {}).get("cost_r"))
    rows = [("Entry", f"{p['entry']:,.2f}", p.get("entry_note") or ""), ("Stop loss", f"{p['stop']:,.2f}", ""),
            ("Target 1", f"{p['tp1']:,.2f}" if p.get("tp1") else "–", f"{p.get('rr_tp1', '–')}R"), ("Target 2", f"{p['tp2']:,.2f}" if p.get("tp2") else "–", f"{p['rr_tp2']}R" if p.get("rr_tp2") else ""),
            ("Reward to risk after est. costs", f"{rr}R" if rr is not None else "untested", "T1; costs are unconfirmed estimates"),
            ("Hold", c.get("hold") or "", f"Timeframe {c.get('tf', '')}")]
    meaning = {"Entry": "where you get in", "Stop loss": "if hit, you lose 1R", "Target 1": "first target: take half, move the stop to entry",
               "Target 2": "second target for the rest", "Reward to risk after est. costs": "what T1 pays per 1R risked, after costs",
               "Hold": "how long the trade is meant to last"}
    table = "".join(f'<li style="margin:2px 0"><b>{E(a)}</b>: {E(str(b))}' + (f' <span style="color:#6b7280">({E(str(d))})</span>' if d else "")
                    + f' <span style="color:#6b7280">: {E(meaning.get(a, ""))}</span></li>' for a, b, d in rows)
    link = f"{SITE}/?m=trade&t={E(c['symbol'])}"
    return f"""<div style="border:1px solid #e5e7eb;border-radius:10px;padding:14px;margin:14px 0;font-family:Arial,sans-serif;color:#111">
<div style="font-size:17px;font-weight:700">{'<span style="background:#ca8a04;color:#fff;border-radius:12px;padding:2px 10px;font-size:13px;margin-right:6px">TOP PICK</span>' if top_pick(c["check"]) else ''}{i}. {E(c.get('name') or c['symbol'])} &middot; Trading 212: <b>{E(t212_label(c))}</b> &middot; {E(side)}
<div style="font-size:13px;font-weight:400;color:#374151;margin-top:2px">Passed rules {E(RULES_LABEL.get(c["check"].get("rules", "v3"), ""))}{" (also passed " + E(", ".join(c["check"].get("also") or [])) + ")" if c["check"].get("also") else ""}</div>
<span style="background:{color};color:#fff;border-radius:12px;padding:2px 10px;font-size:13px;margin-left:6px">Confidence {score}/100 &middot; {t}</span>
<span style="background:#1f2937;color:#fff;border-radius:12px;padding:2px 10px;font-size:13px;margin-left:6px">{E(success_badge(c))}</span></div>
<div style="color:#6b7280;font-size:13px;margin:3px 0 8px">Scan verdict: {E(str(c.get('verdict') or ''))} &middot; {E(str(c.get('trend_label') or ''))} &middot; {E(f"Live price {p['live']:,.2f} at {p['live_at']} (checked just before sending)" if p.get("live") is not None else f"Price {c.get('price')}")}
&middot; Chart data to {E(_data_to(c))} &middot; <b>NOT VALIDATED</b></div>
{extra}{"".join(f'<div style="font-size:12px;color:#6b7280;margin:8px 0 2px">{E(lab)}</div><img src="cid:{cid}" alt="{E(lab)}" style="width:100%;max-width:760px;border-radius:6px">' for cid, lab in charts)}
<div style="font-weight:700;margin-top:8px">The trade</div><ul style="margin:4px 0 8px 18px;padding:0;font-size:14px">{table}</ul>
{_case_html(c)}
{_checks_html(c["check"])}
{_verdict_html(c)}
{_plan_html(c)}
{_catalysts_html(c["catalysts"])}
<a href="{link}" style="display:inline-block;background:#2563eb;color:#fff;text-decoration:none;padding:9px 16px;border-radius:8px;font-size:14px;font-weight:700">View on Edge Analyst</a>
<span style="font-size:12px;color:#6b7280;margin-left:8px">If you take it, log it from the Journal button there.</span></div>"""


def _data_to(c: dict) -> str:
    b = c.get("bars") or []
    return f"{datetime.fromtimestamp(b[-1]['t'] + 3600, timezone.utc).astimezone(UK):%a %H:%M} UK (last completed 1H bar)" if b else "unknown"


def build_card(i: int, c: dict, extra: str = "") -> tuple:
    """c has been through qualify(), so c["check"] holds the checks and the bars they ran on."""
    res = c["check"]
    side = c["plan"]["side"].upper()
    name = t212_label(c)
    charts = []
    h4 = with_emas(confluence_v2.to_4h(c["bars"]))
    if len(h4) >= 30:
        charts.append(("4H: the sweep, structure and where price is drawn to", chart_png(c, h4, smc.detect(h4), f"{name} 4H {side}   context: 4H sweep, liquidity, structure")))
    charts.append(("1H: the checks, with Stochastic RSI and order flow", chart_png(c, c["bars"], res["z"], f"{name} 1H {side}   {confluence.passed(res)}/{len(res['required'])} steps   {confluence.bonus(res)}/{len(res['preferred'])} confirmations   NOT VALIDATED", res["overlay"])))
    m15 = with_emas(c.get("bars_15m") or fetch_bars(c, "15m") or [])
    if len(m15) >= 30:
        charts.append(("15m: the entry zone, stop and targets up close", chart_png(c, m15, smc.detect(m15), f"{name} 15m {side}   entry detail")))
    imgs = [(f"chart{i}_{k}", png) for k, (_, png) in enumerate(charts)]
    labels = [(cid, label) for (cid, _), (label, _) in zip(imgs, charts)]
    c = {**c, "catalysts": catalysts(c["symbol"])}
    return _card_html(i, c, labels, extra), imgs


def _tick(ok: bool) -> str:
    return '<span style="color:#16a34a">&#10003;</span>' if ok else '<span style="color:#dc2626">&#10007;</span>'


# What each result means for the trade: (if it passed, if it failed). Plain descriptions, not measured effects.
# What each result means for the trade: (if it passed, if it failed). Plain descriptions, not measured effects.
MEANING = {
    "1. Liquidity sweep": ("Stops were taken and price came back: that is where the move starts.",
                           "No liquidity was taken recently, so there is no trigger and no trade."),
    "2. Bias (4H structure + 4H EMAs)": ("The 4H structure and trend agree, and the sweep went against them: price grabbed stops before moving the bias's way.",
                                         "The 4H has no clear bias, or the only sweep pointed against it. Trading it would go against the bigger trend, so no trade."),
    "3. Break of structure": ("The 1H has broken structure the bias's way after the sweep, confirming the turn.",
                              "The turn isn't confirmed on the 1H yet."),
    "4. Major confluence (IFVG / FVG / order block)": ("There is a zone (IFVG, FVG or order block) to enter from with a tight stop.",
                                                       "There is no zone to enter from, so no defined entry."),
    "5. Same-day target": ("A target can be reached before 21:00 UK, so the trade closes the same day with no overnight funding.",
                           "No target can be reached today, so it would need an overnight hold: skipped."),
    "6. Edge Analyst scan agrees": ("The Edge Analyst scan points the same way and its confidence isn't low.",
                                    "The Edge Analyst scan points the other way or its confidence is low, so it's skipped."),
    "Stochastic RSI": ("Momentum is turning your way from an extreme.",
                       "Momentum hasn't turned yet, so entering now could be early."),
    "Volume": ("Volume is above normal: participants are behind the move.",
               "Volume is ordinary, so the move may lack fuel and stall."),
    "EMA 8 / 21 / 50": ("The short-term trend lines are lined up your way.",
                        "The short-term trend lines aren't lined up your way, so expect choppier price action."),
    "Order flow (estimated)": ("Estimated buying or selling pressure is on your side recently.",
                               "Estimated pressure isn't clearly on your side: close to even, or against you, recently."),
    "SMT divergence": ("A related market didn't make the same new high or low: a sign the sweep was a trap.",
                       "No divergence with the related market, or none could be checked."),
    "Equilibrium": ("You're buying in the cheap half (or selling in the expensive half) of the 4H range.",
                    "The entry is on the wrong side of the 4H range midpoint, so there's less room to the target."),
    "Order block": ("An order block sits at the entry, adding to the zone.",
                    "No order block at the entry."),
    # v2's steps
    "1. Volume": ("Volume spiked recently: participants are behind the move.", "No recent volume spike, so the move may lack fuel."),
    "2. Higher-timeframe liquidity sweep": ("4H stops were taken and price came back: that set the direction.", "No 4H sweep, so no direction."),
    "3. Break of structure + FVG / IFVG / order block": ("Structure turned the trade's way and there is a zone to enter from.", "The turn isn't confirmed or there's no zone."),
    "4. Targets: equilibrium or liquidity": ("There is room to a target at least 2R away.", "Not enough room to a target."),
    "4H bias": ("The 4H structure agrees with the direction.", "This is against the 4H structure, so treat it as counter-trend."),
    "4H draw": ("The target is a 4H level, which larger players watch.", "The target is only a 1H level, so the move may be smaller."),
}
RULES_LABEL = {"v3": "v3 (your order: liquidity, bias, confluence; same-day only)",
               "v2": "v2 (4H sweep first; can need an overnight hold, so overnight funding may apply)"}


def summary(res: dict) -> str:
    """One paragraph: what passed and what the failed checks mean together."""
    if res.get("rules") == "v2":
        failed = [r[0] for r in res["required"] + res["preferred"] if not r[1]]
        head = (("TOP PICK: " if top_pick(res) else "") + f"v2: all {len(res['required'])} steps passed (including the Edge Analyst scan) and "
                f"{confluence.bonus(res)} of {len(res['preferred'])} confirmations.")
        return head + (" Nothing failed." if not failed else " What failed means: " + " ".join(MEANING.get(x, ("", ""))[1] for x in failed))
    n_dir = sum(1 for r in res["preferred"][:3] if r[1])
    n_ext = sum(1 for r in res["preferred"][3:] if r[1])
    failed = [r[0] for r in res["required"] + res["preferred"] if not r[1]]
    head = (("TOP PICK: " if top_pick(res) else "") + f"All {len(res['required'])} steps passed, {n_dir} of 3 direction signals agree "
            f"(Stochastic RSI, volume, EMAs) and {n_ext} of {len(res['preferred']) - 3} extras.")
    if near(res):
        miss = [r[0] for r in res["required"] if not r[1]]
        lead = (f"5 of {len(res['required'])} steps: missing {', '.join(miss)}, so it is weaker than a full setup." if miss else
                f"All {len(res['required'])} steps passed, but too few direction signals for a full setup.")
        head = (f"{lead} {n_dir} of 3 direction signals agree "
                f"and {n_ext} of {len(res['preferred']) - 3} extras."
                + (" Warning: fewer than 2 direction signals agree, so momentum and trend aren't backing this direction yet." if n_dir < confluence_v3.MIN_DIRECTION else ""))
    elif not full(res):
        head = f"Not a trade: {sum(1 for r in res['required'] if r[1])} of {len(res['required'])} steps passed and {n_dir} of 3 direction signals."
    if not failed:
        return head + " Nothing failed."
    return head + " What failed means: " + " ".join(MEANING.get(f, ("", ""))[1] for f in failed)


def _checks_html(res: dict) -> str:
    def row(r):
        mean = MEANING.get(r[0], ("", ""))[0 if r[1] else 1]
        return (f'<div style="font-size:13px;margin-top:3px">{_tick(r[1])} <b>{E(r[0])}:</b> {E(r[2])}'
                f'<div style="color:#4b5563;margin-left:18px">{E(mean)}</div></div>')
    pref = res["preferred"]
    if res.get("rules") == "v2":
        return (f'<div style="margin:8px 0;background:#dcfce7;border-radius:8px;padding:8px;font-size:13px"><b>{E(summary(res))}</b></div>'
                f'<div style="margin:8px 0"><b style="font-size:13px">v2 steps, in order (all must pass)</b>{"".join(row(r) for r in res["required"])}'
                f'<div style="margin-top:6px"><b style="font-size:13px">Confirmations: {confluence.bonus(res)} of {len(pref)}</b></div>{"".join(row(r) for r in pref)}</div>')
    color = "#fef9c3" if top_pick(res) else "#dcfce7"
    return (f'<div style="margin:8px 0;background:{color};border-radius:8px;padding:8px;font-size:13px"><b>{E(summary(res))}</b></div>'
            f'<div style="margin:8px 0"><b style="font-size:13px">Steps, in order: liquidity, bias, structure, confluence, target, scan (all must pass)</b>{"".join(row(r) for r in res["required"])}'
            f'<div style="margin-top:6px"><b style="font-size:13px">Where it\'s heading: {sum(1 for r in pref[:3] if r[1])} of 3 (needs {confluence_v3.MIN_DIRECTION})</b></div>{"".join(row(r) for r in pref[:3])}'
            f'<div style="margin-top:6px"><b style="font-size:13px">Also checked: {sum(1 for r in pref[3:] if r[1])} of {len(pref) - 3}</b></div>{"".join(row(r) for r in pref[3:])}</div>')


def _insample(rules: str = "v3") -> dict:
    try:
        return json.loads((ROOT / "backtests" / f"email_{rules}_insample.json").read_text())
    except (OSError, ValueError):
        return {}


def measured(symbol: str, res: dict, study: dict | None = None) -> dict | None:
    """The in-sample figures that apply: this market's group, for full or close setups (research/email_v2_study.py)."""
    rules = res.get("rules", "v3")
    s = study if study is not None else _insample(rules)
    sym = (s.get("symbols") or {}).get(symbol) or {}
    group = sym.get("group") or ("stocks" if is_stock(symbol) else None)
    g = (s.get("groups") or {}).get(group) if group else None
    if not g:
        return None
    kind = "full"
    own_key = "full" if rules == "v2" else "all"
    own = sym.get(own_key) if (sym.get(own_key) or {}).get("n", 0) >= 30 else None
    return {"group": group, "kind": kind, "from": g["from"], "to": g["to"], "stats": g[kind], "own": own}


def success_badge(c: dict) -> str:
    """The measured past success rate for this kind of setup (its rule set and market group), with sample size, or 'untested'."""
    try:  # the strategy book's out-of-sample record comes first (user's request, 22 Nov 2026: name the strategy and its accuracy)
        from ..book.live import email_label
        lab = email_label(c["check"].get("rules", "v3"), c["symbol"])
        if lab.get("trades"):
            return (f"Strategy {lab['id']} {lab['name']}: won {lab['won_pct']:.0f}% of {lab['trades']} past out-of-sample trades "
                    f"({lab['from']} to {lab['to']}, {lab['net_r']:+.2f}R a trade)")
        prefix = f"Strategy {lab['id']} {lab['name']}. "
    except Exception:
        prefix = ""
    m = measured(c["symbol"], c["check"])
    st = (m or {}).get("stats") or {}
    if not st.get("n"):
        return prefix + "Past success rate: untested"
    return prefix + f"Past success rate: {st['won_pct']:.0f}% of {st['n']} trades (past data, in-sample)"


# Evidence only (user's call, 13 Nov 2026): a card is sent as a trade only if its rule set, on its market group, made money on average
# after estimated costs in the in-sample study with at least MIN_EVIDENCE_N trades. Full setups only: 5 of 6 and POTENTIAL are
# untested. Whole groups, never single markets picked because they won. In-sample is not proof; the sent-card tracker is the check.
EVIDENCE_ONLY = True
MIN_EVIDENCE_N = 30


def evidence(c: dict) -> tuple:
    """(ok, reason). ok when the card may be sent as a trade under the evidence-only rule."""
    res = c["check"]
    from ..proof import PROVEN_ONLY, RULE
    if PROVEN_ONLY:  # user's call, 21 Nov 2026: in-sample results are not proof; nothing is sent as a trade until a rule set is proven
        m = measured(c["symbol"], res) if full(res) else None
        st = ((m or {}).get("stats") or {})
        past = f" (in-sample: {st['n']} trades, {st['avg_r']:+.2f}R, not proof)" if st.get("n") else ""
        return False, f"{res.get('rules', 'v3')} has no proven out-of-sample positive R{past}. {RULE}"
    if not full(res):
        return False, "5 of 6 / POTENTIAL setups have no measured results"
    m = measured(c["symbol"], res)
    st = (m or {}).get("stats") or {}
    if not st.get("n"):
        return False, f"no past results for {res.get('rules', 'v3')} on this market"
    if st["n"] < MIN_EVIDENCE_N:
        return False, f"{res.get('rules', 'v3')} on {m['group']}: only {st['n']} past trades"
    if st["avg_r"] <= 0:
        return False, f"{res.get('rules', 'v3')} on {m['group']} lost money in past data ({st['n']} trades, {st['avg_r']:+.2f}R average)"
    return True, f"{res.get('rules', 'v3')} on {m['group']}: {st['n']} past trades, {st['won_pct']:.0f}% won, {st['avg_r']:+.2f}R average (in-sample)"


def evidence_groups() -> list:
    """['v2 full setups on index futures (87 trades, +0.03R)', ...]: what the evidence-only rule currently lets through."""
    out = []
    for rules in ("v3", "v2"):
        for g, v in sorted((_insample(rules).get("groups") or {}).items()):
            st = v.get("full") or {}
            if g not in ("bonds",) and st.get("n", 0) >= MIN_EVIDENCE_N and st.get("avg_r", -1) > 0:
                out.append(f"{rules} full setups on {g} ({st['n']} trades, {st['avg_r']:+.2f}R)")
    return out


def tradeable(c: dict) -> bool:
    return sendable(c["check"]) and (not EVIDENCE_ONLY or evidence(c)[0])


def likelihood_text(m: dict | None) -> tuple:
    """(headline, explanation) built from measured numbers only."""
    if not m or not m["stats"].get("n"):
        return "Untested", "There is no measured history for this market with these rules, so its chance of profit is unknown."
    st = m["stats"]
    head = (f"In-sample, {m['group']} setups passing these rules: {st['n']} trades, {st['won_pct']:.0f}% won, {st['avg_r']:+.2f}R average after estimated costs "
            f"({m['from']} to {m['to']}, development data before the holdout; not out-of-sample)")
    if m["own"]:
        head += f". This market alone: {m['own']['n']} trades, {m['own']['won_pct']:.0f}% won, {m['own']['avg_r']:+.2f}R"
    se = st.get("se_r") or 0
    if st["n"] < 30:
        why = "Fewer than 30 trades, too few to judge."
    elif st["avg_r"] - 2 * se > 0:
        why = "Positive in-sample by more than its error margin, but not yet confirmed on new data."
    elif st["avg_r"] + 2 * se < 0:
        why = "These lost money on average in-sample, so the odds are against this kind of trade unless something has changed."
    else:
        why = "Close to break-even after costs: the rules haven't shown an edge here, so treat it as roughly a coin flip and size small."
    return head + ".", why


def _case_html(c: dict) -> str:
    res = c["check"]
    head, why = likelihood_text(measured(c["symbol"], res))
    if res.get("levels_from") == "fallback":
        why += (" These figures are for full v3 setups; this POTENTIAL trade is missing the same-day target, so its own rate is untested "
                "and it may need an overnight hold.")
    passed = [MEANING[r[0]][0] for r in res["required"] + res["preferred"] if r[1] and r[0] in MEANING]
    failed = [MEANING[r[0]][1] for r in res["required"] + res["preferred"] if not r[1] and r[0] in MEANING]
    pts, lines = analyst_verdict(c)
    against = failed + [f"Edge Analyst check: {x}" for ok, x in lines if not ok]
    events = (c.get("catalysts") or {}).get("events") or []
    if events and "unavailable" not in events[0]:
        against.append("Scheduled events in the next 3 days can move price through the stop: " + "; ".join(events))
    soon = ff_before_close((c.get("catalysts") or {}).get("ff"))
    if soon:
        against.append("High-impact news before today's 21:00 UK close-out (Forex Factory): " + "; ".join(_ff_line(e) for e in soon)
                       + ". Consider waiting until after it, or sizing down.")
    p, A = c["plan"], res["plan"]["atr"] if res.get("plan") else None
    far = abs((p.get("tp2") or p["tp1"]) - p["entry"]) / A if A else None
    label, advice, bars = res["hold"]
    if res.get("rules") == "v2" and far:
        hold = (f"<b>{E(label)}</b>. Hold for {E(advice)}. The furthest target is about {far:.0f} 1H ATRs away; close it after {bars} hours of trading if "
                f"neither target nor the stop is hit. If this runs past Trading 212's daily cut-off you pay overnight funding. (A rule of thumb, untested.)")
    else:
        hold = None
    if hold is None:
        hold = (f"<b>Same day</b>: {E(advice)}. The furthest target is about {far:.0f} 1H ATRs away, close enough to reach in the hours left; "
                f"if neither target nor the stop is hit, close it at market by 21:00 UK. (Trading 212 charges overnight funding on positions held past its daily cut-off.)") if far else E(advice)
    strength = ("Top pick" if top_pick(res) else "Full setup" if full(res) else "POTENTIAL: 5 of 6 steps, 2+ direction signals" if potential(res)
                else "Weaker: one step or direction signals missing")
    lst = lambda xs: "".join(f"<li>{E(x)}</li>" for x in xs) or "<li>Nothing</li>"
    return (f'<div style="margin:8px 0;font-size:13px;border-left:4px solid #2563eb;padding-left:10px">'
            f'<div><b>Setup strength: {E(strength)}</b> ({total(res)} of {len(res["required"]) + len(res["preferred"])} checks). Strength counts what lined up; it is not a probability.</div>'
            f'<div style="margin-top:6px"><b>Likelihood of profit.</b> {E(head)} <b>{E(why)}</b></div>'
            f'<div style="margin-top:6px"><b>Why it\'s a strong trade</b><ul style="margin:2px 0;padding-left:18px">{lst(passed)}</ul></div>'
            f'<div><b>What\'s against it</b><ul style="margin:2px 0;padding-left:18px">{lst(against)}</ul></div>'
            f'<div><b>How long to hold, and why.</b> {hold}</div></div>')


def _verdict_html(c: dict) -> str:
    pts, lines = analyst_verdict(c)
    label = "Best the system can show" if pts == 3 else "Mixed" if pts == 2 else "Weak"
    body = "".join(f'<div style="font-size:13px">{_tick(ok)} {E(x)}</div>' for ok, x in lines)
    return (f'<div style="margin:8px 0;background:#eff6ff;border-radius:8px;padding:8px"><b style="font-size:13px">Edge Analyst verdict: {label} ({pts} of 3)</b>{body}'
            '<div style="font-size:13px;margin-top:4px"><b>Highly probable? Not proven.</b> No setup has passed validation, so the system cannot call any trade high-probability yet.</div></div>')


def is_stock(symbol: str) -> bool:
    from ..instruments import resolve
    return resolve(symbol)["kind"] == "stock/etf"


def t212_list(path: Path = T212_LIST) -> list:
    """Symbols from the user's own export of their Trading 212 CFDs, one per line (Yahoo-style ticker or market name; # starts a comment)."""
    if not path.exists():
        return []
    return [s for s in (l.split("#")[0].strip() for l in path.read_text().splitlines()) if s]


def scan_universe() -> list:
    """Every market the system can price, plus the user's own list. Trading 212 blocks automated reading of its instrument list, so it can't be fetched."""
    from ..data.universe import NASDAQ100_LIQUID
    from ..instruments import INSTRUMENTS
    from ..scan import INVEST_UNIVERSE, TRADE_UNIVERSE
    u = TRADE_UNIVERSE + list(INSTRUMENTS) + FX_PAIRS + NASDAQ100_LIQUID + INVEST_UNIVERSE + STOCKS + t212_list()
    return [s for s in dict.fromkeys(u) if s not in NOT_EMAILED and not s.endswith(".HK")]


def dollar_volume(series: list) -> float | None:
    """Average traded value per session over the bars given (close x volume, summed by UTC date)."""
    days: dict = {}
    for b in series:
        if b.get("v") and b.get("c"):
            d = datetime.fromtimestamp(b["t"], timezone.utc).date()
            days[d] = days.get(d, 0.0) + b["v"] * b["c"]
    return sum(days.values()) / len(days) if days else None


def tradable(c: dict) -> bool:
    """Only liquid Trading 212 CFDs are emailed: no thin futures, no crypto, no Hong Kong lines, and stocks need real turnover."""
    s = c["symbol"]
    if s in NOT_EMAILED or s.endswith(".HK"):
        return False
    if not is_stock(s):
        return True
    dv = dollar_volume((c.get("series") or [])[-70:])
    return dv is not None and dv >= MIN_STOCK_DOLLAR_VOL


def t212_label(c: dict) -> str:
    return T212_NAME.get(c["symbol"], c["symbol"])


def entry_window(symbol: str, bars: list, tf: str) -> tuple:
    """(first time to act, cancel time), aware UTC datetimes: the next bar after the last completed one. Stocks wait for the New York session."""
    secs = TF_SECS.get(tf, 3600)
    start = datetime.fromtimestamp(bars[-1]["t"] + secs, timezone.utc)
    if not is_stock(symbol):
        return start, start + timedelta(seconds=4 * secs)
    et = start.astimezone(HK if symbol.endswith(".HK") else NY)  # both exchanges run 09:30 to 16:00 local
    opens = et.replace(hour=9, minute=30, second=0, microsecond=0)
    if et.weekday() > 4 or et >= opens.replace(hour=16, minute=0):
        opens += timedelta(days=1)
    elif et > opens:
        opens = et
    while opens.weekday() > 4:
        opens += timedelta(days=1)
    close = opens.replace(hour=16, minute=0)
    return opens.astimezone(timezone.utc), min(close, opens + timedelta(seconds=4 * secs)).astimezone(timezone.utc)


def bias_reasons(c: dict) -> list:
    res, side = c["check"], c["plan"]["side"]
    by = {r[0]: r[2] for r in res["required"] + res["preferred"]}
    if res.get("rules") == "v2":
        good = [r[0] for r in res["preferred"] if r[1]]
        bad = [r[0] for r in res["preferred"] if not r[1]]
        return [f"Volume first: {by['1. Volume']}.", f"Direction: {by['2. Higher-timeframe liquidity sweep']}.",
                f"Confluence: {by['3. Break of structure + FVG / IFVG / order block']}.", f"Targets: {by['4. Targets: equilibrium or liquidity']}.",
                f"Edge Analyst scan: {by['6. Edge Analyst scan agrees']}.",
                "Agrees: " + (", ".join(good) or "nothing") + ". Doesn't: " + (", ".join(bad) or "nothing") + ".",
                f"Time in the trade: {res['hold'][1]}.", f"So the bias is {side.upper()} while the swept 4H level holds."]
    good = [r[0] for r in res["preferred"] if r[1]]
    bad = [r[0] for r in res["preferred"] if not r[1]]
    return [f"Liquidity: {by['1. Liquidity sweep']}.",
            f"Bias: {by['2. Bias (4H structure + 4H EMAs)']}.",
            f"Structure: {by['3. Break of structure']}.",
            f"Confluence: {by['4. Major confluence (IFVG / FVG / order block)']}.",
            f"Where it's heading: Stochastic RSI {by['Stochastic RSI']}; volume {by['Volume']}; EMAs {by['EMA 8 / 21 / 50']}.",
            f"Target: {by['5. Same-day target']}.",
            f"Edge Analyst scan: {by['6. Edge Analyst scan agrees']}.",
            "Agrees: " + (", ".join(good) or "nothing") + ". Doesn't: " + (", ".join(bad) or "nothing") + ".",
            f"So the bias is {side.upper()} while the swept level holds, and the trade is closed by 21:00 UK today."]


def _plan_html(c: dict) -> str:
    p, sym = c["plan"], c["symbol"]
    start, stop_by = entry_window(sym, c["bars"], c.get("tf", "1H"))
    zone = c["check"]["overlay"]["zone"]
    fmt = lambda d: d.astimezone(UK).strftime("%a %d %b %H:%M")
    half = f"At Target 1 ({p['tp1']:,.2f}) take part off." + (f" Let the rest run to Target 2 ({p['tp2']:,.2f})." if p.get("tp2") else "")
    steps = [f"Expected hold: <b>{E(c['check']['hold'][0])}</b>. Check the chart at <b>{fmt(start)} UK</b> (the next bar after this signal). Skip it if any item under News and events lands before then.",
             f"<b>{E(p['side'].upper())} at {p['entry']:,.2f}</b>, in the {E(zone['kind'])} between {zone['bot']:,.2f} and {zone['top']:,.2f}.",
             f"Cancel it if it hasn't filled by <b>{fmt(stop_by)} UK</b>, or if price reaches Target 1 first.",
             f"Stop loss at <b>{p['stop']:,.2f}</b>, past the sweep. A close through that level means the idea was wrong.",
             E(half) + " The exit split is a suggestion and hasn't been tested."]
    return ('<div style="margin:8px 0;font-size:13px"><b>Why this bias</b>' + "".join(f"<div>&bull; {E(x)}</div>" for x in bias_reasons(c)) +
            '<div style="margin-top:6px"><b>Trade plan</b></div><ol style="margin:4px 0;padding-left:20px">' + "".join(f"<li>{x}</li>" for x in steps) + "</ol></div>")


def news_headlines(symbol: str, limit: int = 3) -> list | None:
    """Recent Yahoo headlines (title, source, age in hours). None means the feed failed. Headlines are shown as information only."""
    import yfinance as yf
    try:
        raw = yf.Ticker(PROXY.get(symbol, symbol)).get_news(count=10)
    except Exception:
        return None
    now, out = datetime.now(timezone.utc), []
    for n in raw or []:
        n = n.get("content") or n
        when = n.get("pubDate") or n.get("displayTime")
        try:
            ts = datetime.fromisoformat(str(when).replace("Z", "+00:00"))
        except ValueError:
            continue
        hours = (now - ts).total_seconds() / 3600
        if n.get("title") and hours <= 72:
            out.append((n["title"], (n.get("provider") or {}).get("displayName") or "Yahoo", int(hours)))
    return out[:limit]


def catalysts(symbol: str) -> dict:
    """News, calendar, public filings and big-money readings for one market. Anything that fails says so."""
    target = PROXY.get(symbol, symbol)
    out = {"events": event_risk(symbol), "news": _safe(news_headlines, symbol), "filings": None, "money": None, "proxy": target if target != symbol else None, "applies": is_stock(target) or target in PROXY.values()}
    out["ff"] = _safe(ff_events, symbol)
    if is_stock(symbol) and not symbol.endswith(".HK"):  # SEC and Congress filings cover US shares only
        out["filings"] = _safe(public_filings, symbol)
    if out["applies"]:
        m = _safe(_big_money, target)
        out["money"] = m["summary"] if m else None
    return out


def filings_current(through: str, today: datetime | None = None, days: int = 30) -> bool:
    """A 30-day count of insider filings only means something if the data reaches the last 30 days."""
    try:
        return ((today or datetime.now()) - datetime.strptime(through, "%Y-%m-%d")).days <= days
    except ValueError:
        return False


def _big_money(symbol: str) -> dict:
    from ..bigmoney import big_money
    return big_money(symbol)


def ff_events(symbol: str, days: int = 3, rows: list | None = None, now: datetime | None = None) -> list | None:
    """High and medium impact Forex Factory events for this market's currencies over the next `days` days. None if the feed failed."""
    from ..altdata import forexfactory as ff
    rows = rows if rows is not None else ff.fetch()
    if rows is None:
        return None
    now = now or datetime.now(timezone.utc)
    return ff.events_for(symbol, now, now + timedelta(days=days), rows)


def ff_before_close(events: list | None, now: datetime | None = None) -> list:
    """High-impact events between now and today's 21:00 UK close-out."""
    now = now or datetime.now(timezone.utc)
    cut = now.astimezone(UK).replace(hour=21, minute=0, second=0, microsecond=0).astimezone(timezone.utc)
    return [e for e in (events or []) if e[2] == "High" and now <= e[0] <= cut]


def _ff_line(e: tuple) -> str:
    when, cur, imp, title, fc, prev = e
    extra = ", ".join(x for x in (f"forecast {fc}" if fc else "", f"previous {prev}" if prev else "") if x)
    return f"{when.astimezone(UK):%a %H:%M} UK {cur} {title} ({imp}{'; ' + extra if extra else ''})"


def _catalysts_html(k: dict) -> str:
    rows = [f"<b>Calendar, next 3 days:</b> {E('; '.join(k['events'])) if k['events'] else 'nothing scheduled'}"]
    ff = k.get("ff", [])
    if ff is None:
        rows.append("<b>Forex Factory:</b> calendar feed unavailable at this check, so check forexfactory.com manually.")
    else:
        rows.append("<b>Forex Factory, high and medium impact, next 3 days:</b> " + (E("; ".join(_ff_line(e) for e in ff[:8])) if ff else "nothing for this market's currencies"))
    if k["news"] is None:
        rows.append("<b>Headlines:</b> Yahoo news unavailable at this check, so check manually.")
    elif k["news"]:
        rows.append("<b>Headlines:</b> " + "; ".join(f"{E(t)} ({E(src)}, {h}h ago)" for t, src, h in k["news"]))
    else:
        rows.append("<b>Headlines:</b> none in the last 3 days.")
    f = k["filings"]
    if f:
        through = filings_through()
        insider = (f"{f['insider_buyers']} insider buyer(s) (${f['insider_buy_value']:,.0f}) and {f['insider_sellers']} seller(s) filed in 30 days" if filings_current(through)
                   else f"insider data stops at {through} (the SEC publishes it quarterly), so recent insider trades can't be seen here")
        bits = [insider, f"Congress: {f['congress_buys']} buy(s), {f['congress_sells']} sale(s) filed in 45 days"]
        rows.append("<b>Public filings:</b> " + "; ".join(E(b) for b in bits) + ". Dated by when they became public; many sales are pre-planned.")
    if k["money"]:
        tag = f" (read from {E(k['proxy'])}, a proxy)" if k["proxy"] else ""
        rows.append(f"<b>Big money{tag}:</b> " + " ".join(E(x) for x in k["money"]) + " Holder changes come from the last quarterly filing; dark-pool and block trades need a paid feed and aren't included.")
    elif not k["applies"]:
        rows.append("<b>Big money and filings:</b> not available for this market.")
    else:
        rows.append("<b>Big money:</b> unavailable at this check.")
    return '<div style="font-size:13px;margin:8px 0;background:#f3f4f6;border-radius:8px;padding:8px"><b>News and events</b>' + "".join(f'<div style="margin-top:3px">{r}</div>' for r in rows) + "</div>"


def completed(series: list, tf: str, now: float | None = None) -> list:
    """Drop any bar still forming: signals use finished bars only."""
    secs, now = TF_SECS.get(tf, 3600), now if now is not None else time.time()
    return [b for b in series if b.get("c") is not None and b["t"] + secs <= now][-300:]





def total(res: dict) -> int:
    return confluence.passed(res) + confluence.bonus(res)


def full(res: dict) -> bool:
    return bool(res.get("ok")) and res.get("plan") is not None


def top_pick(res: dict) -> bool:
    """All steps, all 3 direction signals and at least 2 extras: the most lined up the rules allow. Not a measured edge."""
    if res.get("rules") == "v2":
        return full(res) and confluence.bonus(res) >= 4
    return full(res) and bool(res.get("top"))


def rank_picks(good: list, n: int = 10) -> list:
    """Top picks first; within each, the user's favourite markets first, then most checks passed."""
    order = sorted(good, key=lambda c: (not top_pick(c["check"]), not full(c["check"]), not c["check"].get("plan"), not potential(c["check"]),
                                        c["symbol"] not in FAVOURITES, -total(c["check"])))
    out, seen = [], set()
    for c in order:
        if c["symbol"] not in seen:
            seen.add(c["symbol"])
            out.append(c)
    return out[:n]


MIN_STEPS_V3 = 5  # the user's call (10 Nov 2026): v3 setups with 5 of its 6 steps are sent too, labelled 5 of 6


def near(res: dict) -> bool:
    """A v3 setup missing one step (break of structure or the scan; the others build the plan). Sent whatever its direction
    signals say (user's call, 11 Nov 2026); the card shows how many agree and warns when fewer than 2 do."""
    return res.get("rules", "v3") == "v3" and not full(res) and res.get("plan") is not None and confluence.passed(res) >= MIN_STEPS_V3


def n_direction(res: dict) -> int:
    return sum(1 for r in res["preferred"][:3] if r[1]) if res.get("rules", "v3") == "v3" else 0


def potential(res: dict) -> bool:
    """POTENTIAL (user's call, 11 Nov 2026): a v3 setup with 5 of 6 steps and at least 2 of 3 direction signals, with or without
    levels. Without levels the missing step is the same-day target, so the card says the entry, stop and targets aren't set yet."""
    return (res.get("rules", "v3") == "v3" and not full(res) and confluence.passed(res) >= MIN_STEPS_V3
            and n_direction(res) >= confluence_v3.MIN_DIRECTION)


def sendable(res: dict) -> bool:
    """Full setups, v3 setups with 5 of 6 steps and levels, and POTENTIAL setups (5 of 6 + 2 of 3 direction, levels or not).
    Never on stale bars, and never once the live price check has dropped it."""
    return (full(res) or near(res) or potential(res)) and not res.get("stale") and not res.get("dropped")


def analyst_verdict(c: dict) -> tuple:
    """The Edge Analyst's own checks, separate from the six. (points of 3, lines). Says 'not proven' until a setup passes validation."""
    o = c.get("scan_odds") or {}
    agree = c.get("scan_side") == c["plan"]["side"]
    score = c.get("score") or 0
    lines = [(score >= HIGH, f"Confidence {score}/100 ({tier(score)})"),
             (agree, f"Scan bias {'agrees' if agree else 'disagrees'}: scan says {c.get('scan_side') or 'no side'}, verdict {c.get('verdict') or 'none'}"),
             (bool(o.get("has_edge")), (f"Measured edge on this market's scan plan: {o['n']} past trades, {o.get('exp_r', 0):+.2f}R average after estimated costs" if o.get("n") else "Measured edge: untested for this market")
              + ("" if o.get("has_edge") else ", not enough to count as an edge"))]
    return sum(1 for ok, _ in lines if ok), lines


def fetch_1h(c: dict) -> list | None:
    return fetch_bars(c, "1h")


def fetch_bars(c: dict, interval: str = "1h") -> list | None:
    """60 days of completed bars (1h, or 15m for the entry chart). None if Yahoo fails.
    GER40 takes its volume from the DAX ETF (VOLUME_PROXY), matched bar by bar.
    Markets with a 24-hour future (US100, US500, US30, US2000) always use it, shifted to the card's price level, so overnight
    and London moves are seen even while the cash index is the scan's feed."""
    from ..instruments import INSTRUMENTS
    from ..providers import YahooProvider
    feed = c.get("feed") or {}
    fut = (INSTRUMENTS.get(c["symbol"]) or {}).get("fut")
    src = fut or feed.get("src") or c["symbol"]
    try:
        df = YahooProvider(src).prices("60d", interval)
    except Exception:
        return None
    proxy = VOLUME_PROXY.get(c["symbol"])
    if proxy:
        try:
            pv = YahooProvider(proxy).prices("60d", interval)["Volume"]
            pv.index = pv.index.tz_convert("UTC")
            df = df.copy()
            df.index = df.index.tz_convert("UTC")
            df["Volume"] = pv.reindex(df.index).fillna(0).to_numpy()
        except Exception:
            pass  # keep the index's own (empty) volume: the volume checks then fail, as they should without data
    df = df.copy()
    df.index = df.index.tz_convert("UTC")
    if fut and feed.get("src") != fut and c.get("price"):
        shift = float(c["price"]) - float(df["Close"].iloc[-1])  # cash-futures basis right now
    else:
        shift = feed.get("shift") or 0.0
    if interval == "1h":
        SOURCE[c["symbol"]] = (src, shift)  # the live price check reads the same feed at the same offset
    bars = [{"t": int(ts.timestamp()), "o": o + shift, "h": h + shift, "l": l + shift, "c": cl + shift, "v": float(v or 0)}
            for ts, o, h, l, cl, v in zip(df.index, df["Open"], df["High"], df["Low"], df["Close"], df["Volume"])]
    return completed(bars, {"1h": "1H", "15m": "15m"}[interval])


SOURCE: dict = {}  # symbol -> (Yahoo symbol, price offset) used for its 1H bars this run

# Freshness (13 Nov 2026): TSLA was sent as a long at 08:28, 12:47 and 15:17 UK from Thursday's bars, because a US stock's
# first 1H bar of the day only completes at 15:30 UK, and by then it had fallen 13 points at the open.
FRESH_MAX_S = 75 * 60      # the last completed 1H bar must have ended within 75 minutes
LIVE_MAX_AGE_S = 20 * 60   # the live price must be from the last 20 minutes
MOVE_AGAINST_R = 0.5       # dropped if price has already moved half the risk towards the stop since the signal
MIN_LIVE_RR = 1.0          # a 'buy now' entry re-priced at the live price must still offer 1R to Target 1


def stale(bars: list | None, now: float) -> str | None:
    """Why these bars are too old to trade from, or None if the last completed 1H bar is recent."""
    if not bars:
        return "no bars"
    end = bars[-1]["t"] + 3600
    if end >= now - FRESH_MAX_S:
        return None
    when = datetime.fromtimestamp(end, timezone.utc).astimezone(UK)
    return f"its last completed 1H bar ended {when:%a %H:%M} UK (market closed, or today's first bar hasn't finished)"


def live_quote(c: dict, since: int) -> dict | None:
    """The latest price from 5-minute bars, the bar still forming included, on the same feed and offset as the 1H bars,
    with the high and low since the signal bar closed. Used only to drop or re-price a card at sending time, never in the checks."""
    from ..providers import YahooProvider
    src, shift = SOURCE.get(c["symbol"], (c["symbol"], 0.0))
    try:
        df = YahooProvider(src).prices("5d", "5m")
    except Exception:
        return None
    df = df.dropna(subset=["Close"])
    if df.empty:
        return None
    df.index = df.index.tz_convert("UTC")
    after = df[df.index >= pd.Timestamp(since, unit="s", tz="UTC")]
    last = df.index[-1]
    return {"price": float(df["Close"].iloc[-1]) + shift, "t": int(last.timestamp()) + 300,
            "hi": float(after["High"].max()) + shift if len(after) else None, "lo": float(after["Low"].min()) + shift if len(after) else None}


def live_check(c: dict, now: float | None = None, quote=None) -> tuple:
    """(ok, why, plan) at sending time. Dropped if the stop or Target 1 was already touched since the signal bar, if price has
    moved MOVE_AGAINST_R of the risk against the trade, or if there is no recent price. A 'buy/sell now' entry is re-priced at
    the live price and dropped if less than MIN_LIVE_RR is left to Target 1."""
    now = now if now is not None else time.time()
    p = dict(c["plan"])
    since = c["bars"][-1]["t"] + 3600 if c.get("bars") else int(now) - 3600
    q = (quote or live_quote)(c, since)
    if not q:
        return False, "no live price could be read, so the levels couldn't be checked", p
    if now - q["t"] > LIVE_MAX_AGE_S:
        return False, "no price in the last 20 minutes (market closed or the feed is delayed)", p
    long_ = p["side"] == "long"
    sgn = 1 if long_ else -1
    px, risk = q["price"], abs(p["entry"] - p["stop"])
    lo, hi = q.get("lo"), q.get("hi")
    if (long_ and lo is not None and lo <= p["stop"]) or (not long_ and hi is not None and hi >= p["stop"]):
        return False, f"the stop {p['stop']:,.2f} was already hit after the signal", p
    if p.get("tp1") and ((long_ and hi is not None and hi >= p["tp1"]) or (not long_ and lo is not None and lo <= p["tp1"])):
        return False, f"Target 1 {p['tp1']:,.2f} was already reached after the signal: the move has gone", p
    against = sgn * (p["entry"] - px) / risk if risk else 0
    if against >= MOVE_AGAINST_R:
        return False, f"price {px:,.2f} has moved {against:.1f}R against the trade since the signal", p
    when = datetime.fromtimestamp(q["t"], timezone.utc).astimezone(UK)
    if (p.get("entry_note") or "").startswith("Now"):
        new_risk = sgn * (px - p["stop"])
        rr1 = sgn * (p["tp1"] - px) / new_risk if new_risk > 0 and p.get("tp1") else None
        if rr1 is None or rr1 < MIN_LIVE_RR:
            return False, f"at the live price {px:,.2f} only {rr1 or 0:.1f}R is left to Target 1", p
        rr = lambda q_: round(sgn * (q_ - px) / new_risk, 2) if q_ is not None else None
        p.update(entry=px, risk_points=new_risk, rr_tp1=rr(p["tp1"]), rr_tp2=rr(p.get("tp2")),
                 entry_note=f"Now, at the live price ({when:%H:%M} UK); risk re-measured from here")
    return True, f"live price {px:,.2f} at {when:%H:%M} UK", {**p, "live": px, "live_at": f"{when:%H:%M} UK"}


def with_emas(bars: list) -> list:
    """Copies of the bars with EMA 8 / 21 / 50 for the chart (each value uses closes up to that bar only)."""
    if not bars:
        return bars
    s = pd.Series([b["c"] for b in bars], dtype=float)
    e = {k: s.ewm(span=n, adjust=False).mean().tolist() for k, n in (("e8", 8), ("e21", 21), ("e50", 50))}
    return [{**b, "e8": e["e8"][i], "e21": e["e21"][i], "e50": e["e50"][i]} for i, b in enumerate(bars)]


def fallback_plan(bars: list, res: dict) -> dict | None:
    """Levels for a POTENTIAL v3 setup whose only gap is the same-day target (user's call, 13 Nov 2026): the same entry zone,
    a stop past the swept level and the zone, and targets at 4H equilibrium or resting liquidity at least 1.5R away, without the
    'reachable before 21:00 UK' limit. If no level is that far, Target 1 is a fixed 1.5R. Uses the bars it is given only."""
    ov = res.get("overlay") or {}
    zone, sweep = ov.get("zone"), ov.get("sweep")
    if not (zone and sweep and res.get("side") and res.get("z")):
        return None
    long_ = res["side"] == "long"
    A = res["z"]["atr"]
    px = bars[-1]["c"]
    entry = min(px, zone["top"]) if long_ else max(px, zone["bot"])
    stop = min(sweep["p"], zone["bot"]) - confluence_v3.STOP_PAD_ATR * A if long_ else max(sweep["p"], zone["top"]) + confluence_v3.STOP_PAD_ATR * A
    risk = abs(entry - stop)
    if risk <= 0:
        return None
    side_pool = "buy" if long_ else "sell"
    z4 = smc.detect(confluence_v2.to_4h(bars))
    pools = [l["p"] for l in z4["liq"] + res["z"]["liq"] if l["side"] == side_pool]
    t1, draw = confluence_v3._targets(entry, risk, long_, pools, ov.get("eq", entry))
    sgn = 1 if long_ else -1
    fixed = t1 is None
    if fixed:
        t1, draw = entry + sgn * confluence_v3.MIN_DRAW_R * risk, None
    rr = lambda q: round(sgn * (q - entry) / risk, 2) if q is not None else None
    return {"side": res["side"], "entry": entry, "stop": stop, "tp1": t1, "tp2": draw, "rr_tp1": rr(t1), "rr_tp2": rr(draw), "risk_points": risk, "atr": A,
            "entry_note": ("Now: price is inside the zone" if entry == px else f"Limit order at the {zone['kind']} edge")
                          + (" (Target 1 is a fixed 1.5R: no liquidity level that far)" if fixed else "")}


MIN_SCAN_SCORE = 30  # the Edge Analyst scan's confidence must be Medium or High


def scan_step(c: dict, side: str | None) -> tuple:
    """Step 6: the Edge Analyst scan (the website's Scan section) points the same way with Medium or High confidence."""
    s_side = (c.get("plan") or {}).get("side") or c.get("side")
    score = c.get("score") or 0
    ok = side is not None and s_side == side and score >= MIN_SCAN_SCORE
    return ("6. Edge Analyst scan agrees", ok, f"scan says {s_side or 'no side'} ({c.get('trend_label') or 'trend unavailable'}), confidence {score}/100 ({tier(score)}); "
            f"needs {side or 'the same direction'} and {MIN_SCAN_SCORE}+")


def qualify(c: dict, by_symbol: dict, h1: list | None = None, hist: dict | None = None) -> dict:
    """The card checked in the user's order (confluence_v3) plus the scan, with the plan it builds and costs restated for that plan's risk.
    h1: 60 days of 1H bars; without them the card's own shorter series is used. hist: other markets' 1H bars, for SMT."""
    bars = h1 if h1 else completed(c.get("series") or [], c.get("tf", "1H"))
    pname = confluence.partner_of(c["symbol"], is_stock(c["symbol"]))
    partner = (hist or {}).get(pname)
    def with_scan(r: dict, rules: str) -> dict:
        r = dict(r, rules=rules)
        step = scan_step(c, r.get("side"))
        r["required"] = r["required"] + [step]
        r["ok"] = bool(r["ok"]) and step[1]
        r["top"] = bool(r.get("top")) and step[1]
        return r
    r3 = with_scan(confluence_v3.evaluate(bars, partner, pname if partner else None), "v3")
    r2 = with_scan(confluence_v2.evaluate(bars), "v2")
    res = r3 if full(r3) or not full(r2) else r2  # v3 first; v2 when only v2 passes
    res["also"] = [x["rules"] for x in (r3, r2) if full(x) and x is not res]
    if potential(res) and not res.get("plan"):
        plan = fallback_plan(bars, res)
        if plan:
            left = confluence_v3.hours_left(bars[-1]["t"])[0]
            res = dict(res, plan=plan, levels_from="fallback",
                       hold=("may run overnight", "until a target or the stop: this target may not be reached before 21:00 UK, so close it then or pay "
                             "Trading 212's overnight funding to keep it", max(1, int(left))))
    out = {**c, "check": res, "bars": with_emas(bars), "tf": "1H"}
    if sendable(res) and res.get("plan"):
        old = c["plan"]  # near (5 of 6) setups get the same plan treatment as full ones
        cost_r = (c.get("odds") or {}).get("cost_r")
        restated = cost_r * (old.get("risk_points") or 0) / res["plan"]["risk_points"] if cost_r and old.get("risk_points") else None
        out.update(plan=res["plan"], odds={"cost_r": restated}, scan_odds=c.get("odds") or {}, scan_side=(c.get("plan") or {}).get("side"),
                   hold="Same day: close by 21:00 UK" if res["rules"] == "v3" and res.get("levels_from") != "fallback" else res["hold"][1][:1].upper() + res["hold"][1][1:])  # the scan's odds were for a different plan
    return out


WATCH_N = 5


def watchlist(checked: list, n: int = WATCH_N) -> list:
    """When nothing passes: the n markets with the most of the 6 steps met (then most direction signals, then the user's
    favourites), one per market. Shown as watch-only, never as trades."""
    rows = [c for c in checked if not tradeable(c) and confluence.passed(c["check"]) > 0
            and not c["check"].get("stale") and not c["check"].get("dropped")]
    rows.sort(key=lambda c: (not c["check"].get("held"), -confluence.passed(c["check"]), -sum(1 for r in c["check"]["preferred"][:3] if r[1]), c["symbol"] not in FAVOURITES))
    out, seen = [], set()
    for c in rows:
        if c["symbol"] not in seen:
            seen.add(c["symbol"])
            out.append(c)
    return out[:n]


def build_watch_card(i: int, c: dict, badge: str = "WATCH ONLY") -> tuple:
    """A watch-only card: the checks with what each failure means, what's still needed, and the 4H and 1H charts.
    Levels are shown only when the rules could already build them, and labelled as not a trade."""
    res = c["check"]
    name = t212_label(c)
    side = (res.get("side") or "no direction yet").upper()
    bars = c["bars"]
    draw_card = {**c, "plan": res.get("plan") or {}}
    charts = []
    h4 = with_emas(confluence_v2.to_4h(bars))
    if len(h4) >= 30:
        charts.append(("4H: sweep, liquidity and structure", chart_png(draw_card, h4, smc.detect(h4), f"{name} 4H   {badge}, not a trade yet")))
    if len(bars) >= 30:
        charts.append(("1H: the checks", chart_png(draw_card, bars, res.get("z") or smc.detect(bars), f"{name} 1H {side}   {confluence.passed(res)}/6 steps   {badge}", res.get("overlay"))))
    imgs = [(f"watch{i}_{k}", png) for k, (_, png) in enumerate(charts)]
    missing = [r for r in res["required"] if not r[1]]
    needs = "".join(f"<li>{E(r[0])}: {E(MEANING.get(r[0], ('', ''))[1])}</li>" for r in missing)
    if res.get("held"):
        needs += f"<li>Evidence: {E(res['held'])}, so it isn't sent as a trade.</li>"
    needs = needs or "<li>Nothing</li>"
    p = res.get("plan")
    levels = (f'<div style="font-size:13px;margin:6px 0">If it completes: {E(p["side"].upper())} at {p["entry"]:,.2f}, stop {p["stop"]:,.2f}, '
              f'Target 1 {p["tp1"]:,.2f}' + (f', Target 2 {p["tp2"]:,.2f}' if p.get("tp2") else "") + (f". Not a trade: {res['held']}." if res.get("held") else ". Not a trade until every missing step passes.") + "</div>") if p else (
        '<div style="font-size:13px;margin:6px 0"><b>Levels not set yet:</b> there is no target that can be reached before 21:00 UK, so the rules '
        'have no entry, stop or targets. Wait for one to form, or treat it as a next-session idea.</div>' if badge == "POTENTIAL" else "")
    pics = "".join(f'<div style="font-size:12px;color:#6b7280;margin:8px 0 2px">{E(lab)}</div><img src="cid:{cid}" alt="{E(lab)}" style="width:100%;max-width:760px;border-radius:6px">'
                   for (cid, _), (lab, _) in zip(imgs, charts))
    html = f"""<div style="border:1px dashed #9ca3af;border-radius:10px;padding:14px;margin:14px 0;font-family:Arial,sans-serif;color:#111">
<div style="font-size:16px;font-weight:700"><span style="background:{'#d97706' if badge == 'POTENTIAL' else '#6b7280'};color:#fff;border-radius:12px;padding:2px 10px;font-size:12px;margin-right:6px">{E(badge)}</span>
{i}. {E(c.get('name') or c['symbol'])} &middot; Trading 212: <b>{E(name)}</b> &middot; {E(side)} &middot; {confluence.passed(res)} of 6 steps</div>
<div style="font-size:13px;margin:6px 0"><b>Still needed before it's a trade:</b><ul style="margin:2px 0;padding-left:18px">{needs}</ul></div>
{levels}{pics}{_checks_html(res)}</div>"""
    return html, imgs


def near_misses(checked: list, n: int = 3) -> str:
    rows = sorted([c for c in checked if not sendable(c["check"]) and not c["check"].get("stale") and not c["check"].get("dropped")],
                  key=lambda c: -confluence.passed(c["check"]))[:n]
    if not rows:
        return ""
    f = lambda c: f"{E(t212_label(c))} ({confluence.passed(c['check'])} of {len(c['check']['required'])} steps, stopped at: " + E(", ".join(r[0] for r in c["check"]["required"] if not r[1]) or "direction signals") + ")"
    return "<br><br><b>Closest, not sent:</b> " + "; ".join(f(c) for c in rows) + "."


PAGE_TERMS = ["R", "after_costs", "win_rate", "avg_r", "targets", "watch_only", "checks", "score", "events", "filings"]


def _page(title: str, intro: str, cards: str, foot: str) -> str:
    from .layout import key_html
    return f"""<div style="max-width:800px;margin:auto;font-family:Arial,sans-serif;color:#111">
<h2 style="margin:0 0 6px">{E(title)}</h2>
<div style="font-weight:700;margin-top:4px">In short</div>
<ul style="margin:4px 0 8px 18px;padding:0;font-size:14px"><li>{intro}</li><li>{E(WARNING)}</li></ul>
{key_html(PAGE_TERMS)}{cards}
<div style="font-size:12px;color:#6b7280;margin-top:14px">{foot}<br>{E(RULES_NOTE)}<br>{E(CONF_NOTE)}<br>Prices come from Yahoo and may be delayed. US100 is charted from Nasdaq futures shifted to the index level, so your broker's prices may differ by a few points. Costs are unconfirmed estimates. Not financial advice; paper trading only.</div></div>"""


def _names(rows: list, n: int = 8) -> str:
    names = [t212_label(c) for c in sorted(rows, key=lambda c: c["symbol"] not in FAVOURITES)]
    return ", ".join(names[:n]) + (f" and {len(names) - n} more" if len(names) > n else "")


def book_section(max_watch: int = 5) -> tuple:
    """Strategy-book signals (backtests/book/signals.json, built nightly): proven strategies as trade cards, the rest as WATCH ONLY.
    Every card names its strategy and its out-of-sample win rate with trades and dates. -> (html, proven cards)."""
    try:
        from ..book.live import cached_signals
        d = cached_signals()
    except Exception:
        return "", []
    cards = d.get("cards") or []
    calls = [c for c in cards if c.get("action") in ("LONG", "SHORT")]
    show = calls + [c for c in cards if c.get("action") == "WATCH"][:max_watch]
    rows = []
    for c in show:
        r = c.get("record") or {}
        acc = (f"won {r['won_pct']:.0f}% of {r['trades']} past out-of-sample trades ({r['from']} to {r['to']}), {r['net_r']:+.2f}R a trade"
               if r.get("trades") else "historical accuracy untested")
        ev = ", ".join((e.get("name") or e.get("kind") or "") for e in (c.get("event_risk") or [])[:3]) or "none listed"
        rows.append(f"""<div style="border:1px solid #d1d5db;border-radius:8px;padding:10px;margin:8px 0">
<b>{E(c['action'])}</b> {E(c['market'])} · <b>Strategy {E(c['setup_id'])} {E(c['strategy'])}</b> ({E(c['side'])}, {E(c['timeframe'])})<br>
Entry about {c['entry']:.2f} ({E(c['entry_trigger'])}) · stop {c['stop']:.2f} · {"T1 %.2f · T2 %.2f · R:R after costs %.2f" % (c['t1'], c['t2'], c['rr_cost_adjusted']) if c.get('t2') is not None else "no fixed target: sold at the close"} · {E(c.get('holding', ''))}{(' · ' + E(c['instrument'])) if c.get('instrument') else ''}<br>
Strategy {E(c['setup_id'])}: {E(acc)}. Invalidated if {E(c['invalidation'])}. Event risk: {E(ev)}.<br><span style="color:#6b7280">{E(c['why'])}</span></div>""")
    et = d.get("etf_trend") or {}
    if et.get("rows"):
        lk = (et.get("record") or {}).get("locked_years") or {}
        buys = [r["market"] for r in et["rows"] if r["action"] == "BUY"]
        sells = [r["market"] for r in et["rows"] if r["action"] == "SELL"]
        rows.append(f"""<div style="border:1px solid #d1d5db;border-radius:8px;padding:10px;margin:8px 0">
<b>{E(et['label'])}</b> · <b>{E(et['name'])}</b>, month-end {E(str(et.get('month_end')))}<br>
Buy: {E(', '.join(buys) or 'none')} · Sell: {E(', '.join(sells) or 'none')} · Hold: {et['counts'].get('HOLD', 0)}<br>
{E(et['instrument'])}. Locked 2024-2026 test: {lk.get('trades', 0)} trades, won {lk.get('won_pct', 0):.0f}%, {lk.get('net_r', 0):+.2f}R a trade.
<span style="color:#6b7280">{E(et['why_label'])}.</span></div>""")
    if not show and not et.get("rows"):
        return "", []
    head = (f"<h3>Strategy book ({len(calls)} trade call{'s' if len(calls) != 1 else ''} from proven strategies"
            f"{'' if calls else '; watch only'})</h3><p style='color:#6b7280'>Signals built {E(str(d.get('built')))} UTC"
            f"{' (stale)' if d.get('stale') else ''}. A win rate is a past out-of-sample rate, not a promise.</p>")
    return head + "".join(rows), calls


def build_setups(cards: list, failed: list, session: str, fetch=None, live=None, now: float | None = None) -> dict:
    """fetch(card) -> 1H bars; run_setups passes fetch_1h. Without it (tests) each card's own series is used.
    live(card) -> (ok, why, plan): the price check just before sending (run_setups passes live_check)."""
    now = now if now is not None else time.time()
    by_symbol = {c["symbol"]: c for c in cards}
    use = [c for c in cards if c["symbol"] not in SKIP and tradable(c)]
    hist = {}
    if fetch:
        with ThreadPoolExecutor(4) as ex:
            hist = dict(zip([c["symbol"] for c in use], ex.map(fetch, use)))
    checked = [qualify(c, by_symbol, hist.get(c["symbol"]), hist) for c in use]
    old_data = []
    if fetch:
        for c in checked:
            why = stale(hist.get(c["symbol"]), now)
            if why:
                c["check"]["stale"] = why
                old_data.append(c)
    held = [c for c in checked if sendable(c["check"]) and not tradeable(c)]
    for c in held:
        c["check"]["held"] = evidence(c)[1]
    dropped = []
    if live:
        cand = [c for c in checked if tradeable(c) and c["check"].get("plan")]
        with ThreadPoolExecutor(4) as ex:
            got = list(ex.map(live, cand))
        for c, (ok, why, plan) in zip(cand, got):
            if ok:
                c["plan"] = plan
            else:
                c["check"]["dropped"] = why
                dropped.append(c)
    picks = rank_picks([c for c in checked if tradeable(c)])
    parts, images = [], []
    for i, c in enumerate(picks, 1):
        h, imgs = build_card(i, c) if c["check"].get("plan") else build_watch_card(i, c, badge="POTENTIAL")
        parts.append(h)
        images += imgs
    ntop = sum(1 for c in picks if top_pick(c["check"]))
    n3 = sum(1 for c in picks if c["check"].get("rules") == "v3")
    nnear = sum(1 for c in picks if near(c["check"]) or potential(c["check"]))
    npot = sum(1 for c in picks if potential(c["check"]))
    note = (f"{len(picks)} setup(s) from {len(checked)} markets ({nnear} with 5 of 6 v3 steps, listed after full setups; {npot} marked POTENTIAL "
            f"because 2 or more direction signals agree): {n3} passed v3 (liquidity, bias, structure, confluence, same-day target) and "
            f"{len(picks) - n3} passed v2 (4H sweep first, may hold overnight). Both need the Edge Analyst scan to agree. {ntop} top pick(s). "
            f"Top picks first, then {', '.join(T212_NAME.get(s, s) for s in FAVOURITES)}.")
    watch = watchlist(checked) if not picks else [c for c in rank_picks(held, WATCH_N)]
    for i, c in enumerate(watch, 1):
        h, imgs = build_watch_card(i, c)
        parts.append(h)
        images += imgs
    if not picks:  # the per-rule-set counts are all zero: say plainly that there is no trade
        note = (f"No trade this time. Below are the {len(watch)} closest (held-back setups first, then most of the 6 steps): WATCH ONLY, not trades."
                if watch else "No trade this time.")
    from ..proof import PROVEN_ONLY, RULE
    if PROVEN_ONLY:
        note = (f"Proven only: {RULE}. No email rule set has that yet, so every setup below is WATCH ONLY. " + note)
        if held:
            note += f" Passed the checks but held back ({len(held)}): {_names(held)}."
    elif EVIDENCE_ONLY:
        note = ("Evidence only: a setup is sent as a trade only when its rules made money on average after costs in past data on that kind "
                f"of market ({MIN_EVIDENCE_N}+ trades). That allows: {'; '.join(evidence_groups()) or 'nothing'}. These are in-sample results "
                "within their error margins, not proof. " + note)
        if held:
            note += f" Passed the checks but held back, because their rules have no positive past results ({len(held)}): {_names(held)}; shown below as WATCH ONLY."
    if old_data:
        note += (f" Not checked because their data isn't current ({len(old_data)}): {_names(old_data)}. US stocks get their first "
                 f"completed 1H bar of the day at 15:30 UK; a signal from yesterday's bars would ignore today's open.")
    if dropped:
        note += " Dropped at the live price check just before sending: " + "; ".join(f"{t212_label(c)} {c['plan']['side']} ({c['check']['dropped']})" for c in dropped) + "."
    note = E(note) + ("" if watch else near_misses(checked))
    if failed:
        note += E(f" Couldn't load: {', '.join(f['symbol'] for f in failed)}.")
    top = picks[0] if picks else None
    tag = lambda c: (" TOP PICK" if top_pick(c["check"]) else " POTENTIAL" if potential(c["check"]) else " (5/6)" if near(c["check"]) else "") + f" [{c['check'].get('rules', 'v3')}]"
    closest = lambda: ", ".join(f"{t212_label(c)} {confluence.passed(c['check'])}/6" for c in watch[:3])
    subject = f"Edge {session}: " + (f"{t212_label(top)} {(top['plan'] or {}).get('side') or top['check'].get('side')}{tag(top)} + {len(picks) - 1} more" if top else
                                     f"no trade; closest to watch: {closest()}" if watch else "no trade, nothing passed v2 or v3")
    if not cards:
        subject, note = f"Edge {session}: no data, markets could not be checked", E(f"None of the {len(failed)} markets could be loaded, so nothing was checked. This is a data failure, not a no-trade result.")
    book_html, book_calls = book_section()
    if book_html:
        parts.append(book_html)
        if book_calls and not top:
            c0 = book_calls[0]
            subject = f"Edge {session}: {c0['market']} {c0['action']} [{c0['setup_id']} {c0['strategy']}]" + (f" + {len(book_calls) - 1} more" if len(book_calls) > 1 else "")
    sent = [c for c in picks if c["check"].get("plan")]
    return {"subject": subject, "html": _page(f"Trades that passed: {session}", note, "".join(parts), E(journal_record() + " " + track.record_line())),
            "images": images, "sent": [track.row(c, now) for c in sent],
            "has_trade": bool(sent) or bool(book_calls)}  # 1 Dec 2026 (user's call): only e-mailed when it holds a trade worth taking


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
    if store is None and not alt_local():
        raise RuntimeError("the filings database isn't on this machine")  # shown as unavailable, never as zero filings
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
    if not alt_local():
        return "unknown"
    try:
        from ..altdata.store import AltStore
        a = AltStore().load("insider", "filing_date>=?", ("2020-01-01",))
        return str(a["filing_date"].max())[:10]
    except Exception:
        return "unknown"


def build_movers(movers: list, cards: dict, scanned: int) -> dict:
    parts, images, checked = [], [], []
    for m in movers:
        c = cards.get(m["symbol"])
        if not c or not (c.get("plan") or {}).get("entry"):
            continue
        want = "long" if m["dir"] == "rise" else "short"
        clash = "" if c["plan"].get("side") == want else f'<div style="color:#dc2626;font-size:13px;font-weight:700">The higher-timeframe scan leans {E(c["plan"].get("side", ""))}, against this surge: extra caution.</div>'
        q = qualify({**c, "score": m["score"]}, cards, fetch_1h(c))
        checked.append(q)
        if not tradeable(q) or q["check"]["side"] != want:
            continue
        why = "".join(f'<div style="font-size:13px">&bull; {E(x)}</div>' for x in m["why"])
        extra = f"""<div style="background:#f3f4f6;border-radius:8px;padding:8px;margin:6px 0"><b>Big-mover watch {m['score']}/100: possible {m['dir']}</b> &middot; {m['move']:+.1f}% today {why}
<div style="font-size:13px;margin-top:4px">When to sell: at target 1 or 2, or 15 minutes before the New York close at the latest.</div></div>{clash}"""
        h, imgs = build_card(len(parts) + 1, q, extra)
        parts.append(h)
        images += imgs
    intro = (f"Scanned {scanned} stocks in the New York session. {len(movers)} had unusual volume and {len(parts)} of those passed every step in the same direction as the surge. "
             "A volume surge means the big money is already arriving, so this finds moves in progress. The watch score is untested. "
             f"<br><br><b>What past filings data showed.</b> {E(_events_evidence())} Insider data is public filings through {E(filings_through())}.")
    if not parts:
        intro += "<br><br><b>No trade: nothing passed every step in the surge's direction.</b>" + near_misses(checked)
    subject = f"Edge big-mover watch: {parts and movers[0]['symbol']} + {len(parts) - 1} more" if parts else "Edge big-mover watch: no trade, nothing passed every step"
    return {"subject": subject, "html": _page("Big-mover watch: New York session", intro, "".join(parts), ""), "images": images,
            "has_trade": bool(parts)}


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
    for name, data, maintype, subtype in mail.get("attachments") or []:  # e.g. the trade reminders' calendar file (3 Dec 2026)
        msg.add_attachment(data, maintype=maintype, subtype=subtype, filename=name)
    for attempt in range(4):  # the Mac's network drops now and then (DNS failures in data/email.log): retry for ~3 minutes
        try:
            with smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=60) as s:
                s.login(sender, pw)
                s.send_message(msg)
            break
        except smtplib.SMTPAuthenticationError:
            raise  # a wrong app password won't fix itself
        except (OSError, smtplib.SMTPException):
            if attempt == 3:
                raise
            time.sleep(60)
    try:  # the same alert as a push notification on the installed app (iPhone + Mac, 4 Dec 2026); never breaks the email
        from .push import for_mail
        for_mail(mail)
    except Exception:
        pass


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
    cards, failed = run_scan("trade", "hours", scan_universe(), None, max_age_s=60)
    return build_setups(cards, failed, session_label(datetime.now()), fetch_1h, live_check)


def run_movers() -> dict:
    from app.pack import run_scan
    from ..data.universe import NASDAQ100_LIQUID
    from ..scan import INVEST_UNIVERSE
    movers, scanned = rank_movers(list(dict.fromkeys(NASDAQ100_LIQUID + INVEST_UNIVERSE)))
    cards = {}
    if movers:
        got, _ = run_scan("trade", "1h", list(dict.fromkeys([m["symbol"] for m in movers] + ["QQQ"])), None, max_age_s=60)
        cards = {c["symbol"]: c for c in got}
    return build_movers(movers, cards, scanned)

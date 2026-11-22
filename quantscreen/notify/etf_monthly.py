"""Monthly email for the ETF trend rule (Invest, TRIAL; user's request 22 Nov 2026): what to buy, sell and hold after each month-end.

Sent once per month-end by the hourly email job (`notify due`), as soon as the nightly signals carry a new month-end (normally the
first weekday morning after it). Only month-ends from the last 10 days are sent, so a late start never mails a stale list.
What was sent is remembered in table sent_monthly of the online journal (GitHub Actions keeps no files), else data/etf_email_state.json."""
from __future__ import annotations

import html
import json
import time
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
STATE = ROOT / "data" / "etf_email_state.json"
MAX_AGE_DAYS = 10


def _db():
    from ..journal.db import _PgConn, database_url
    url = database_url()
    if not url:
        return None
    c = _PgConn(url)
    c.execute("CREATE TABLE IF NOT EXISTS sent_monthly (id TEXT PRIMARY KEY, sent_utc BIGINT)")
    return c


def was_sent(key: str) -> bool:
    c = _db()
    if c is not None:
        with c:
            return bool(c.execute("SELECT id FROM sent_monthly WHERE id = ?", (key,)).fetchall())
    try:
        return key in json.loads(STATE.read_text()).get("sent", [])
    except (OSError, ValueError):
        return False


def mark(key: str) -> None:
    c = _db()
    if c is not None:
        with c:
            c.execute("INSERT INTO sent_monthly (id, sent_utc) VALUES (?, ?) ON CONFLICT (id) DO NOTHING", (key, int(time.time())))
        return
    try:
        d = json.loads(STATE.read_text())
    except (OSError, ValueError):
        d = {"sent": []}
    d["sent"] = sorted(set(d["sent"]) | {key})
    STATE.parent.mkdir(parents=True, exist_ok=True)
    STATE.write_text(json.dumps(d))


TOP = 10


def top(et: dict, n: int = TOP) -> list:
    """The qualifying ETFs (BUY or HOLD) with the strongest trend: the biggest gain over the last year. A ranking by trend strength,
    not a probability: whether the strongest trends do better than the rest is untested."""
    q = [r for r in et["rows"] if r["action"] in ("BUY", "HOLD") and r.get("year_ago")]
    for r in q:
        r["gain_12m_pct"] = round((r["last_close"] / r["year_ago"] - 1) * 100, 1)
    return sorted(q, key=lambda r: -r["gain_12m_pct"])[:n]


def _daily(sym: str) -> pd.DataFrame:
    """Daily bars: the Mac's bar store, else Yahoo (GitHub Actions has no store)."""
    try:
        from ..data.store import BarStore
        df = BarStore().load(sym, "1d")
        if len(df) > 260:
            return df
    except Exception:
        pass
    from ..providers import YahooProvider
    return YahooProvider(sym).prices("2y")[["Open", "High", "Low", "Close", "Volume"]].dropna(subset=["Close"])


def chart(r: dict, df: pd.DataFrame) -> bytes:
    """One year of daily closes with the 210-day average (the rule's line) and the stop if bought now."""
    import io
    from .draw import BG, FG, GRID, UP, plt
    c = df["Close"].astype(float)
    avg = c.rolling(210).mean()
    view = slice(max(0, len(c) - 260), len(c))
    x = c.index[view]
    fig, ax = plt.subplots(figsize=(7.2, 3.0), dpi=110)
    fig.patch.set_facecolor(BG)
    ax.set_facecolor(BG)
    ax.plot(x, c.iloc[view], color=UP, lw=1.6, label="close")
    ax.plot(x, avg.iloc[view], color="#f59e0b", lw=1.2, label="210-day average (the rule's line)")
    ax.axhline(r["stop_if_bought_now"], color="#ef5350", lw=1, ls="--", label=f"stop {r['stop_if_bought_now']:.2f}")
    ax.axhline(r["year_ago"], color="#9ca3af", lw=0.8, ls=":", label=f"a year ago {r['year_ago']:.2f}")
    ax.set_title(f"{r['market']} · {r['action']} · {r['gain_12m_pct']:+.1f}% over 12 months · last close {r['last_close']:.2f}",
                 color=FG, fontsize=10, loc="left", fontweight="bold")
    ax.tick_params(colors=FG, labelsize=7)
    for s in ax.spines.values():
        s.set_color(GRID)
    ax.grid(color=GRID, lw=0.5)
    ax.legend(loc="upper left", fontsize=7, facecolor=BG, edgecolor=GRID, labelcolor=FG)
    fig.tight_layout()
    buf = io.BytesIO()
    fig.savefig(buf, format="png", facecolor=BG)
    plt.close(fig)
    return buf.getvalue()


MAX_BUY_CHARTS = 30


def charts(et: dict, log=print, rows: list | None = None) -> list:
    out = []
    for r in (top(et) if rows is None else rows):
        try:
            out.append((r, chart(r, _daily(r["market"]))))
        except Exception as e:
            log(f"  chart {r['market']}: {type(e).__name__}")
    return out


def build(et: dict, with_charts: bool = True) -> dict:
    E = html.escape
    rows = et["rows"]
    buy = [r for r in rows if r["action"] == "BUY"]
    sell = [r for r in rows if r["action"] == "SELL"]
    hold = [r for r in rows if r["action"] == "HOLD"]
    lk = (et.get("record") or {}).get("locked_years") or {}
    dv = (et.get("record") or {}).get("development") or {}
    td = "style='padding:4px 8px;border-bottom:1px solid #e5e7eb'"
    table = "".join(f"<tr><td {td}><b>{E(r['market'])}</b></td><td {td}>{r['last_close']:.2f}</td><td {td}>{r['stop_if_bought_now']:.2f}</td>"
                    f"<td {td}>{(1 - r['stop_if_bought_now'] / r['last_close']) * 100:.1f}%</td></tr>" for r in buy)
    me = et.get("month_end")
    pics = charts(et) if with_charts else []
    images = [(f"etf{i}", png) for i, (_, png) in enumerate(pics)]
    # a chart for every Buy too (strongest 12-month trend first), reusing a top-10 chart when the ETF is in both
    have = {r["market"]: f"etf{i}" for i, (r, _) in enumerate(pics)}
    for r in buy:
        if r.get("year_ago"):
            r["gain_12m_pct"] = round((r["last_close"] / r["year_ago"] - 1) * 100, 1)
    buys_sorted = sorted([r for r in buy if r.get("year_ago")], key=lambda r: -r["gain_12m_pct"])[:MAX_BUY_CHARTS]
    new = charts(et, rows=[r for r in buys_sorted if r["market"] not in have]) if with_charts else []
    for j, (r, png) in enumerate(new):
        have[r["market"]] = f"buy{j}"
        images.append((f"buy{j}", png))
    buy_html = ("<h3>Charts of this month's buys</h3><p style='color:#6b7280'>Every ETF that turned to Buy at the month-end, strongest "
                "12-month trend first. The order is not a probability.</p>" +
                "".join(f"<p><img src='cid:{have[r['market']]}' alt='{E(r['market'])} chart' style='max-width:100%'></p>"
                        for r in buys_sorted if r["market"] in have)) if with_charts and buys_sorted else ""
    top_html = ("<h3>Top 10 strongest trends you could own now (charts)</h3><p style='color:#6b7280'>Ranked by the gain over the last 12 "
                "months among the ETFs that qualify (Buy or Keep holding). This is a ranking by trend strength, not a probability of "
                "winning: whether the strongest trends do better than the rest is untested.</p>" +
                "".join(f"<p><img src='cid:etf{i}' alt='{E(r['market'])} chart' style='max-width:100%'></p>" for i, (r, _) in enumerate(pics))) if pics else ""
    body = f"""<h2>Monthly ETF trend (Invest) · <span style="background:#fef3c7;padding:2px 6px;border-radius:4px">{E(et['label'])}</span></h2>
<p>Month-end <b>{E(str(me))}</b>. {len(buy)} to buy, {len(sell)} to sell, {len(hold)} to keep.</p>
<h3>Buy ({len(buy)})</h3>
{"<table style='border-collapse:collapse;font-size:14px'><tr><th align=left>ETF</th><th align=left>Last close</th><th align=left>Stop</th><th align=left>Stop distance</th></tr>" + table + "</table>" if buy else "<p>None this month.</p>"}
{buy_html}
{top_html}
<h3>Sell ({len(sell)})</h3><p>{E(', '.join(r['market'] for r in sell)) or 'None this month.'}</p>
<h3>Keep holding ({len(hold)})</h3><p style="color:#374151">{E(', '.join(r['market'] for r in hold)) or 'None.'}</p>
<h3>What to do (Trading 212 Invest, real shares)</h3>
<ol><li>Sell the ETFs in <b>Sell</b> that you own.</li>
<li>Buy the ETFs in <b>Buy</b> that you don't own, at the open, and set the stop shown (5 times the ETF's average daily range below).</li>
<li>Keep everything in <b>Keep holding</b>. Spread your money evenly and keep each position small: this rule is on TRIAL.</li></ol>
<h3>Its record</h3>
<p>Locked 2024-2026 test: {lk.get('trades', 0)} trades, won {lk.get('won_pct', 0):.0f}%, {lk.get('net_r', 0):+.2f}R a trade after costs
(95% range {lk.get('ci95', [0, 0])[0]:+.2f} to {lk.get('ci95', [0, 0])[1]:+.2f}). Development {E(str(dv.get('from', '')))} to {E(str(dv.get('to', '')))}:
{dv.get('trades', 0)} walk-forward trades, {dv.get('net_r', 0):+.2f}R a trade. Most trades are small; the money comes from a few long trends.</p>
<p style="color:#6b7280">{E(et['how'])} {E(et['why_label'])}. {E(et['note'])} Prices are the last close before this email; you will
fill at a different price. Not financial advice.</p>"""
    return {"subject": f"ETF trend (Invest, {et['label']}): {len(buy)} to buy, {len(sell)} to sell · month-end {me}", "html": body, "images": images}


def maybe_send(force: bool = False, preview: str | None = None, log=print) -> bool:
    from ..book.live import cached_signals
    from . import emails
    d = cached_signals()
    et = d.get("etf_trend") or {}
    if not et.get("rows") or not et.get("month_end"):
        log("etf trend: no signals")
        return False
    age = (pd.Timestamp.now().normalize() - pd.Timestamp(et["month_end"])).days
    key = f"etf_trend:{et['month_end']}"
    mail = build(et, with_charts=not preview)
    if preview:
        Path(preview).write_text(mail["html"])
        log(f"etf trend: preview written to {preview}")
        return False
    if not force and (d.get("stale") or age > MAX_AGE_DAYS or was_sent(key)):
        log(f"etf trend: nothing due (month-end {et['month_end']}, {age} days ago{', stale signals' if d.get('stale') else ''}"
            f"{', already sent' if was_sent(key) else ''})")
        return False
    emails.send(mail)
    mark(key)
    log(f"etf trend: sent for month-end {et['month_end']}")
    return True

"""Emails for the strategies that held up on unseen data (research/results/2026-11-29/REPLICATION.md) and the weekly virtual-trade report.

- Turn of the month (E24): the trading day before each entry, which index CFDs to buy at the next open and when to exit.
- Monthly index trend: in the first week of each month, which indices are IN / OUT after the month-end close.
- Weekly report (Saturday, after Friday night's run): every virtual strategy's week and total, status, vs its backtest.
All read the nightly committed files in backtests/research/ (the email job has no bar store). TRIAL, virtual: never an order.
Sent once each (table sent_monthly, shared with the ETF trend email).
"""
from __future__ import annotations

import html
import json
from pathlib import Path

import pandas as pd

from .etf_monthly import mark, was_sent

ROOT = Path(__file__).resolve().parents[2]
RES = ROOT / "backtests" / "research"
US = ("US500", "US100", "US30", "US2000")


def _load(name: str) -> dict:
    f = RES / name
    return json.loads(f.read_text()) if f.exists() else {}


def _r(x) -> str:
    return "–" if x is None else f"{x:+.3f}R"


def _wrap(title: str, body: str) -> str:
    return (f"<div style='font-family:-apple-system,Segoe UI,Arial,sans-serif;max-width:680px'><h2 style='margin:0 0 8px'>{html.escape(title)}</h2>"
            f"{body}<p style='color:#777;font-size:12px'>Virtual / paper only (TRIAL). Evidence about strategies from Edge Analyst's backtests and "
            "replication, not personal financial advice. You place any real trade yourself.</p></div>")


def _third_day(entry: pd.Timestamp) -> pd.Timestamp:
    from research.forward import trading_days
    days = trading_days(entry, entry + pd.Timedelta(days=20))
    nxt = [d for d in days if d.month != entry.month]
    return nxt[2] if len(nxt) >= 3 else entry


def turn_of_month(now: pd.Timestamp | None = None, force: bool = False, preview: str | None = None, log=print) -> bool:
    cal = _load("calendar_forward.json")
    mk = cal.get("markets") or {}
    entries = sorted({v.get("next_turn_of_month_entry") for v in mk.values() if v.get("next_turn_of_month_entry")})
    if not entries:
        return False
    entry = pd.Timestamp(entries[0])
    now = now or pd.Timestamp.now(tz="Europe/London")
    from research.forward import trading_days
    prev = [d for d in trading_days(entry - pd.Timedelta(days=7), entry - pd.Timedelta(days=1))]
    key = f"tom:{entry.date()}"
    due = bool(prev) and now.date() == prev[-1].date() and now.hour >= 12
    if not (force or preview or due) or (was_sent(key) and not force and not preview):
        return False
    rep = (_load("replication.json").get("results") or {}).get("E24", {})
    ev = "; ".join(f"{k}: {v['trades']} trades, {v['avg_r']:+.3f}R ({v['verdict']})" for k, v in rep.items())
    exit_day = _third_day(entry)
    rows = "".join(f"<tr><td>{html.escape(m)}</td><td>buy at the open of {entry:%a %d %b}</td><td>out at the close of {exit_day:%a %d %b}</td>"
                   f"<td>3 × ATR(14) below the fill</td></tr>" for m in mk)
    body = (f"<p><b>Turn of the month (E24, TRIAL):</b> long the index from the open of the second-last trading day of the month to the close of "
            f"trading day 3 of the new month. Tomorrow ({entry:%a %d %b}) is the entry day.</p>"
            f"<table border='1' cellpadding='4' style='border-collapse:collapse;font-size:13px'><tr><th>Market</th><th>Entry</th><th>Exit</th><th>Stop</th></tr>{rows}</table>"
            f"<p style='font-size:13px'>Evidence (frozen rule, unseen data, after Trading 212 costs): {html.escape(ev)}. Holds about 4 days: "
            "overnight CFD financing applies. Non-US markets use approximate trading calendars: check the market's own holiday dates.</p>")
    mail = {"subject": f"Turn of the month: buy at the open {entry:%a %d %b}, out {exit_day:%a %d %b} (virtual)", "html": _wrap("Turn of the month", body), "images": []}
    return _deliver(mail, key, preview, log)


def trend(now: pd.Timestamp | None = None, force: bool = False, preview: str | None = None, log=print) -> bool:
    cal = _load("calendar_forward.json")
    mk = cal.get("markets") or {}
    if not mk:
        return False
    data_to = pd.Timestamp(next(iter(mk.values())).get("data_to"))
    now = now or pd.Timestamp.now(tz="Europe/London")
    key = f"trend:{data_to:%Y-%m}"
    from research.forward import trading_days
    nxt = trading_days(data_to + pd.Timedelta(days=1), data_to + pd.Timedelta(days=10))
    month_end = len(nxt) > 0 and nxt[0].month != data_to.month  # the data reaches the month's last trading day
    due = month_end and data_to.month != now.month and now.day <= 7
    if not (force or preview or due) or (was_sent(key) and not force and not preview):
        return False
    rep = (_load("replication.json").get("results") or {}).get("TREND", {})
    ev = "; ".join(f"{k}: {v['trades']} trades, {v['avg_r']:+.3f}R ({v['verdict']})" for k, v in rep.items())
    ins = [m for m, v in mk.items() if v.get("trend_condition_now") == "above"]
    outs = [m for m, v in mk.items() if v.get("trend_condition_now") != "above"]
    body = (f"<p><b>Monthly index trend (TRIAL, long hold):</b> after the {data_to:%d %b} close.</p>"
            f"<p><b>IN</b> (close above its 210-day average and above its level a year ago: hold, or enter at the next open): {html.escape(', '.join(ins) or 'none')}<br>"
            f"<b>OUT</b> (exit at the next open if held): {html.escape(', '.join(outs) or 'none')}</p>"
            f"<p style='font-size:13px'>Stop 5 × ATR(14) below the entry. Wins rarely (35-40%) but big; months-long holds pay CFD financing every night "
            f"(or hold the index ETF as shares). Evidence: {html.escape(ev)}.</p>")
    rot = (_load("best_forward.json") or {}).get("rotation") or {}
    if rot.get("hold_cfd"):
        body += (f"<p><b>Index momentum rotation (B3, TRIAL, the steadiest since 2010):</b> hold the 3 strongest indices by 1-year return among those "
                 f"above their 210-day average: <b>{html.escape(', '.join(rot['hold_cfd']))}</b> (after the {html.escape(rot.get('month_end', ''))} month-end). "
                 "Sell any you hold that dropped out at the next open; 5 ATR stop.</p>")
    mail = {"subject": f"Index trend after {data_to:%b %Y}: {len(ins)} in, {len(outs)} out (virtual)", "html": _wrap("Monthly index trend", body), "images": []}
    return _deliver(mail, key, preview, log)


US_IDX = {"^GSPC": "US500", "^NDX": "US100", "^DJI": "US30", "^RUT": "US2000"}


def _monday_moves() -> dict:
    """Today's move so far vs Friday's close for the US indices (Yahoo, delayed): {CFD: % change}."""
    import yfinance as yf
    out = {}
    for sym, cfd in US_IDX.items():
        h = yf.Ticker(sym).history(period="5d", interval="1d", auto_adjust=False)
        if len(h) >= 2:
            out[cfd] = round((float(h["Close"].iloc[-1]) / float(h["Close"].iloc[-2]) - 1) * 100, 2)
    return out


def turnaround_tuesday(now: pd.Timestamp | None = None, force: bool = False, preview: str | None = None, log=print, moves: dict | None = None) -> bool:
    """Monday ~20:05 UTC (about an hour before the US close): if a US index is down 1%+ on the day, a heads-up to buy it AT THE CLOSE and sell
    at Tuesday's close (N3, frozen rule; research/forward_best.json). The rule needs the CLOSE to be 1%+ below Friday's: check it then."""
    now = now or pd.Timestamp.now(tz="UTC")
    key = f"tt:{now.date()}"
    ny = now.tz_convert("America/New_York")
    due = ny.weekday() == 0 and ny.hour == 15  # the 15:05 New York run: an hour before the close, summer or winter
    if not (force or preview or due) or (was_sent(key) and not force and not preview):
        return False
    mv = moves if moves is not None else _monday_moves()
    down = {k: v for k, v in mv.items() if v <= -1.0}
    if not down and not (force or preview):
        return False
    rep = (_load("replication_new.json").get("results") or {}).get("N3", {})
    ev = "; ".join(f"{k}: {v['trades']} trades, {v['avg_r']:+.3f}R ({v['verdict']})" for k, v in rep.items())
    rows = "".join(f"<li><b>{html.escape(k)}</b> {v:+.2f}% on the day so far</li>" for k, v in (down or mv).items())
    body = (f"<p><b>Turnaround Tuesday (N3, TRIAL):</b> after a Monday that closes 1%+ below Friday's close, buy at Monday's close and sell at "
            f"Tuesday's close (3 ATR disaster stop). With about an hour to go:</p><ul>{rows}</ul>"
            "<p style='font-size:13px'>Only if the index is still 1%+ down at the close (16:00 New York, 21:00 UK in winter). US indices only: "
            f"Europe and Japan have already closed. Evidence (frozen rule, unseen data): {html.escape(ev)}. Small edge, about 1 day held.</p>")
    mail = {"subject": f"Turnaround Tuesday watch: {', '.join(down) or 'no index down 1%'} (virtual)", "html": _wrap("Turnaround Tuesday", body), "images": []}
    return _deliver(mail, key, preview, log)


def weekly(now: pd.Timestamp | None = None, force: bool = False, preview: str | None = None, log=print) -> bool:
    now = now or pd.Timestamp.now(tz="Europe/London")
    key = f"weekly:{now:%G-W%V}"
    if was_sent(key) and not force and not preview:
        return False
    week_start = (now.normalize() - pd.Timedelta(days=now.weekday())).tz_convert("UTC")  # this week's Monday (on Saturday: the week just ended)
    sections = []
    tr = _load("live_tracker.json")
    if tr.get("rows"):
        trows = "".join(f"<tr><td>T{x['tier']} {html.escape(x['id'])} {html.escape(x['name'])}</td><td>{x['closed']}</td><td>{'' if x.get('win_pct') is None else str(x['win_pct']) + '%'}</td>"
                        f"<td>{_r(x.get('avg_r'))}</td><td>{_r(x.get('total_r'))}</td><td>{'' if x.get('eur') is None else '€' + format(x['eur'], ',.0f')}</td>"
                        f"<td>{html.escape(str(x.get('vs_backtest') or '–'))}</td><td><b>{html.escape(x['status'])}</b></td></tr>" for x in tr["rows"])
        sections.append("<h3 style='margin:14px 0 4px'>Profitability tracker: every promising strategy</h3><table border='1' cellpadding='4' "
                        "style='border-collapse:collapse;font-size:13px'><tr><th>Strategy</th><th>Closed</th><th>Won</th><th>Avg</th><th>Total</th>"
                        f"<th>€ at 0.5%</th><th>vs backtest</th><th>Status</th></tr>{trows}</table>")
    for title, name in (("Research strategies", "forward.json"), ("Your rulebook (U17, H1)", "my_forward.json"),
                        ("Held up on unseen data (turn of month, index trend)", "calendar_forward.json"),
                        ("New strategies (Turnaround Tuesday, Halloween, rotation)", "best_forward.json"),
                        ("More strategies (52-week high, sectors, opex week, pre-holiday)", "more_forward.json")):
        d = _load(name)
        if not d:
            continue
        vt = pd.DataFrame(d.get("virtual_trades") or [])
        rows = []
        for c in d.get("cells") or []:
            g = vt[vt["strategy"] == c["id"]] if len(vt) else vt
            wk = g[pd.to_datetime(g["exit_time"], utc=True) >= week_start] if len(g) else g
            rows.append(f"<tr><td>{html.escape(c['id'])} {html.escape(c.get('name', ''))}</td><td>{len(wk)}</td><td>{_r(wk['net_r'].mean() if len(wk) else None)}</td>"
                        f"<td>{c.get('closed', 0)}</td><td>{_r(c.get('avg_r'))}</td><td>{html.escape(str(c.get('vs_backtest') or '–'))}</td>"
                        f"<td><b>{html.escape(str(c.get('status', '')))}</b></td></tr>")
        sections.append(f"<h3 style='margin:14px 0 4px'>{html.escape(title)}</h3><table border='1' cellpadding='4' style='border-collapse:collapse;font-size:13px'>"
                        "<tr><th>Strategy</th><th>Closed this week</th><th>Avg this week</th><th>Closed in all</th><th>Avg in all</th><th>vs backtest</th><th>Status</th></tr>"
                        + "".join(rows) + "</table>")
    try:  # the news drift test lives in the online journal (table news_drift)
        from ..news.drift import summary
        from ..news.pipeline import _db
        dr = summary(_db())
        cell = lambda x: f"{x['trades']} trades, won {x['won_pct']}%, {_r(x['avg_r'])}" if x else "no trades yet"
        sections.append(f"<h3 style='margin:14px 0 4px'>News drift test (from {dr['start']})</h3><p style='font-size:13px'>Drift: "
                        f"{html.escape(cell(dr.get('H1_drift')))} · Fade: {html.escape(cell(dr.get('H2_fade')))} · {dr['skipped']} items skipped. "
                        f"{html.escape(dr['note'])}</p>")
    except Exception:  # noqa: BLE001
        pass
    flags = []
    for name in ("forward.json", "my_forward.json"):
        for c in _load(name).get("cells") or []:
            if c.get("status") in ("VALIDATED", "AVOID") or c.get("vs_backtest") == "worse":
                flags.append(f"{c['id']}: {c.get('status')}{' (worse than its backtest)' if c.get('vs_backtest') == 'worse' else ''}")
    body = ("<p>Every virtual strategy's week and total, from the nightly runs. Under 30 closed trades a figure is too few to judge; "
            "VALIDATED is a flag for you, never an automatic switch.</p>"
            + (f"<p><b>Promotions / downgrades / drifting:</b> {html.escape('; '.join(flags))}</p>" if flags else "<p>No promotions, downgrades or drift this week.</p>")
            + "".join(sections))
    mail = {"subject": f"Weekly virtual-trade report, week of {week_start:%d %b}", "html": _wrap("Weekly virtual-trade report", body), "images": []}
    return _deliver(mail, key, preview, log)


def _deliver(mail: dict, key: str, preview: str | None, log) -> bool:
    if preview:
        Path(preview).write_text(mail["html"])
        log(f"preview written to {preview}: {mail['subject']}")
        return True
    from . import emails
    emails.send(mail)
    mark(key)
    log(f"sent: {mail['subject']}")
    return True


def due(log=print) -> None:
    """Called by the hourly email job: each sends at most once, when due."""
    for fn in (turn_of_month, trend, turnaround_tuesday):
        try:
            fn(log=log)
        except Exception as e:  # noqa: BLE001
            log(f"{fn.__name__} email failed: {type(e).__name__}")

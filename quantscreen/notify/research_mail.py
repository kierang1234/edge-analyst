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
from .layout import E, page, sample_name, section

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
    evb = [f"<b>{E(sample_name(k))}</b>: {v['trades']:,} trades, {v['avg_r']:+.3f}R a trade after costs ({E(v['verdict'])})" for k, v in rep.items()]
    trade = [f"<b>Markets</b>: {E(', '.join(mk))}",
             f"<b>Buy</b>: at the open of <b>{entry:%A %d %b}</b>",
             f"<b>Sell</b>: at the close of <b>{exit_day:%A %d %b}</b> (trading day 3 of the new month)",
             "<b>Stop</b>: 3 × ATR(14) below your fill (a wide stop for a 4-day hold)",
             "<b>Hold</b>: about 4 days, so overnight CFD financing applies",
             "<b>Note</b>: non-US markets use approximate holiday calendars: check the market's own holidays"]
    html_ = page("Turn of the month: entry tomorrow",
                 [f"Buy the index CFDs at the open of {entry:%a %d %b}, sell at the close of {exit_day:%a %d %b}.",
                  "Virtual (paper) trade in the forward test: not proven."],
                 [section("The trade", trade), section("Its track record (frozen rule, after costs)", evb + [
                     "Most of this edge is from before 2010: since 2010 it has been about break-even internationally."])],
                 ["turn_of_month", "R", "after_costs", "atr_stop", "financing", "unseen", "virtual"])
    mail = {"subject": f"Turn of the month: buy at the open {entry:%a %d %b}, out {exit_day:%a %d %b} (virtual)", "html": html_, "images": []}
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
    # what the tested rule itself holds (forward_calendar.trend_position), not just "above the line today": after a stop it stays out
    pos = {m: (v.get("trend") or {}) for m, v in mk.items()}
    if not all(p.get("position") for p in pos.values()):
        log("index trend: the rule's positions are missing from calendar_forward.json; nothing sent")
        return False
    by = {k: [m for m, p in pos.items() if p["position"] == k] for k in ("buy", "hold", "stopped", "out")}
    ins, outs = by["buy"] + by["hold"], by["stopped"] + by["out"]
    lst = lambda k: E(", ".join(by[k]) or "none")  # noqa: E731
    stopped = ", ".join(f"{m} (stopped {pd.Timestamp(pos[m]['stopped_on']):%d %b %Y})" for m in by["stopped"]) or "none"
    evb = [f"<b>{E(sample_name(k))}</b>: {v['trades']:,} trades, {v['avg_r']:+.3f}R a trade ({E(v['verdict'])})" for k, v in rep.items()]
    rot = (_load("best_forward.json") or {}).get("rotation") or {}
    summ = [f"<b>IN</b>: {E(', '.join(ins) or 'none')}", f"<b>OUT</b> (don't hold): {E(', '.join(outs) or 'none')}"]
    if rot.get("hold_cfd"):
        summ.append(f"<b>Rotation picks</b> (the steadiest strategy since 2010): {E(', '.join(rot['hold_cfd']))}")
    secs = [section(f"Monthly index trend, after the {data_to:%d %b} close", [
                f"<b>New signal</b>: {lst('buy')}: the rule buys at the next open",
                f"<b>Already in</b>: {lst('hold')}: the rule keeps holding (it doesn't buy late)",
                f"<b>Stopped out</b>: {E(stopped)}: above its trend, but the rule waits for a month-end that fails and then a new signal",
                f"<b>Out</b>: {lst('out')}: the trend test failed; the rule sells at the next open if it holds one",
                "<b>Stop</b>: 5 × ATR(14) below the entry",
                "<b>How it behaves</b>: wins rarely (35-40% of trades) but the wins are big; holds last months",
                "<b>Cost</b>: CFD financing every night; holding the index ETF as shares avoids it"]),
            section("Its track record", evb + ["Most of this edge is from before 2010 (2010-19 international: -0.20R a trade)."])]
    if rot.get("hold_cfd"):
        rk = rot.get("ranking") or {}
        above = rot.get("above_210d") or {}
        names = {"^GSPC": "US500", "^NDX": "US100", "^DJI": "US30", "^RUT": "US2000", "^GDAXI": "DE40", "^FTSE": "UK100", "^N225": "JP225",
                 "^STOXX50E": "EU50"}
        secs.append(section("Index momentum rotation (B3)", [
            f"<b>Hold</b>: {E(', '.join(rot['hold_cfd']))} (after the {E(rot.get('month_end', ''))} month-end)",
            "<b>Swap</b>: sell any you hold that dropped out, at the next open; 5 × ATR stop",
            "<b>1-year returns</b>: " + E(", ".join(f"{names.get(k, k)} {v:+.1f}%{'' if above.get(k) else ' (below its 210-day line: excluded)'}"
                                                    for k, v in rk.items())),
            "<b>Track record</b>: +0.36R a trade on unseen data (286 trades, 95% range +0.14 to +0.62), positive in every decade. Not proven live."]))
    html_ = page("Monthly index trend and rotation", summ + ["Virtual (paper) positions in the forward test: not proven."], secs,
                 ["trend_in_out", "rotation", "R", "atr_stop", "financing", "unseen", "interval", "virtual"])
    mail = {"subject": f"Index trend after {data_to:%b %Y}: {len(ins)} in, {len(outs)} out (virtual)", "html": html_, "images": []}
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
    evb = [f"<b>{E(sample_name(k))}</b>: {v['trades']:,} trades, {v['avg_r']:+.3f}R a trade ({E(v['verdict'])})" for k, v in rep.items()]
    moves = [f"<b>{E(k)}</b>: {v:+.2f}% on the day so far" for k, v in (down or mv).items()]
    html_ = page("Turnaround Tuesday watch",
                 [f"Down 1%+ with about an hour to go: {E(', '.join(down) or 'none')}.",
                  "Only a trade if the index is still 1%+ down at the close (16:00 New York)."],
                 [section("Today so far", moves),
                  section("The trade", ["<b>Buy</b>: at Monday's close, only if the index closes 1%+ below Friday's close",
                                        "<b>Sell</b>: at Tuesday's close", "<b>Stop</b>: 3 × ATR(14) below (a disaster stop)",
                                        "<b>Markets</b>: US indices only (Europe and Japan have already closed)"]),
                  section("Its track record (frozen rule, unseen data)", evb + ["A small edge: about +0.025R a trade, won 58%."])],
                 ["turnaround_tuesday", "R", "atr_stop", "unseen", "virtual"])
    mail = {"subject": f"Turnaround Tuesday watch: {', '.join(down) or 'no index down 1%'} (virtual)", "html": html_, "images": []}
    return _deliver(mail, key, preview, log)


def weekly(now: pd.Timestamp | None = None, force: bool = False, preview: str | None = None, log=print) -> bool:
    now = now or pd.Timestamp.now(tz="Europe/London")
    key = f"weekly:{now:%G-W%V}"
    if was_sent(key) and not force and not preview:
        return False
    week_start = (now.normalize() - pd.Timedelta(days=now.weekday())).tz_convert("UTC")  # this week's Monday (on Saturday: the week just ended)
    sections, summ = [], []

    def stat_line(x: dict) -> str:
        n = x.get("closed") or 0
        if not n:
            return "no closed trades yet"
        bits = [f"{n} closed", f"won {x['win_pct']}%" if x.get("win_pct") is not None else "",
                f"average {_r(x.get('avg_r'))} a trade", f"total {_r(x.get('total_r'))}",
                f"€{x['eur']:,.0f} at 0.5% risk" if x.get("eur") is not None else "",
                f"{x['vs_backtest']} vs its backtest" if x.get("vs_backtest") else "",
                "too few to judge" if n < 30 else ""]
        return ", ".join(b for b in bits if b)
    try:  # 11 Dec 2026: how full the online journal is (quantscreen/journal/storage.py)
        from ..journal.storage import line as storage_line, size as storage_size
        if (sl := storage_line(storage_size())):
            summ.append(sl)
    except Exception:
        pass
    try:  # 22 Dec 2026 (user's request): the e-mailed cards taken virtually (quantscreen/journal/picks.py)
        from ..journal.picks import summary as picks_summary
        pk = picks_summary()
        if pk.get("picks"):
            res = f"{pk['filled']} traded, {pk['won']} won, total {_r(pk['total_r'])}" if pk["filled"] else "none traded yet"
            summ.append(f"E-mailed daily cards taken virtually: {pk['picks']} ({res}; {pk['expired']} not triggered, {pk['pending']} waiting; {pk['note']}).")
    except Exception:
        pass
    try:  # 10 Dec 2026 (user's request): what's working, every settled virtual trade by strategy and type (quantscreen/book/working.py)
        from ..book.working import load as working_load
        wk_ = working_load()
        t = wk_.get("total") or {}
        if t.get("n"):
            fl = wk_.get("working") or []
            summ.insert(0, f"What's working: {t['n']} settled virtual trades, {_r(t.get('avg_r'))} a trade after costs ({t.get('label', '')}); "
                           + (("flagged WORKING: " + ", ".join(f"{x['dimension']} {x['group']}" for x in fl)) if fl else "nothing flagged WORKING") + ".")
            hist = wk_.get("history") or []
            prev = next((h for h in reversed(hist) if pd.Timestamp(h["date"]).tz_localize("Europe/London") <= now - pd.Timedelta(days=7)), None)
            items = []
            for dim, label in (("family", "Source"), ("side", "Side"), ("entry", "Entry type"), ("time", "Time of the fill")):
                for x in (wk_.get("groups") or {}).get(dim, []):
                    if x["n"] >= 30:
                        items.append(f"<b>{E(label)}: {E(x['group'])}</b>: {x['n']} trades, won {x.get('won_pct')}%, {_r(x.get('avg_r'))} a trade, "
                                     f"95% range {_r((x.get('ci95') or [None])[0])} to {_r((x.get('ci95') or [None, None])[1])}: <b>{E(x.get('label', ''))}</b>")
            for x in (wk_.get("groups") or {}).get("strategy", []):
                if x["n"] >= 30 and (x.get("avg_r") or 0) > 0:
                    items.append(f"<b>Strategy {E(x['group'])}</b> (positive so far): {x['n']} trades, {_r(x.get('avg_r'))} a trade: <b>{E(x.get('label', ''))}</b>")
            if prev and prev.get("total"):
                items.append(f"A week ago: {prev['total'].get('n')} trades, {_r(prev['total'].get('avg_r'))} a trade.")
            sections.append(section("What's working (every virtual trade, by type)", items,
                                     "Groups under 30 trades are left out (too few). WORKING allows for how many groups are checked; "
                                     "it is a flag to watch, never a proof or a trade call."))
    except Exception:  # noqa: BLE001
        pass
    tr = _load("live_tracker.json")
    if tr.get("rows"):
        sm = tr.get("summary") or {}
        summ.append(f"{sm.get('closed_trades', 0)} virtual trades closed so far across {len(tr['rows'])} strategies.")
        summ.append(f"The steady three (tier 1) together: {_r(sm.get('tier1_total_r'))} (€{sm.get('tier1_eur', 0):,.0f} at 0.5% risk).")
        sections.append(section("Profitability tracker: every promising strategy", [
            f"<b>{E(x['id'])} {E(x['name'])}</b> (tier {x['tier']}, holds {E(str(x.get('hold')))}): {E(stat_line(x))}. "
            f"Status <b>{E(x['status'])}</b>" for x in tr["rows"]], "Tier 1 = the steadiest since 2010; tier 3 = watch only."))
    for title, name in (("Research strategies", "forward.json"), ("Your rulebook (U17, H1)", "my_forward.json"),
                        ("Held up on unseen data (turn of month, index trend)", "calendar_forward.json"),
                        ("New strategies (Turnaround Tuesday, Halloween, rotation)", "best_forward.json"),
                        ("More strategies (52-week high, sectors, opex week, pre-holiday)", "more_forward.json")):
        d = _load(name)
        if not d:
            continue
        vt = pd.DataFrame(d.get("virtual_trades") or [])
        items = []
        for c in d.get("cells") or []:
            g = vt[vt["strategy"] == c["id"]] if len(vt) else vt
            wk = g[pd.to_datetime(g["exit_time"], utc=True) >= week_start] if len(g) else g
            week = f"{len(wk)} closed this week ({_r(wk['net_r'].mean())} average)" if len(wk) else "none closed this week"
            items.append(f"<b>{E(c['id'])} {E(c.get('name', ''))}</b>: {E(week)}; {c.get('closed', 0)} closed in all"
                         + (f" ({_r(c.get('avg_r'))} average)" if c.get("avg_r") is not None else "")
                         + f". Status <b>{E(str(c.get('status', '')))}</b>")
        sections.append(section(title, items))
    try:  # the news drift test lives in the online journal (table news_drift)
        from ..news.drift import summary
        from ..news.pipeline import _db
        dr = summary(_db())
        cell = lambda x: f"{x['trades']} trades, won {x['won_pct']}%, {_r(x['avg_r'])} a trade" if x else "no trades yet"  # noqa: E731
        sections.append(section(f"News drift test (from {dr['start']})", [f"<b>Drift</b> (with the first 15 minutes): {E(cell(dr.get('H1_drift')))}",
                                                                          f"<b>Fade</b> (against it): {E(cell(dr.get('H2_fade')))}",
                                                                          f"{dr['skipped']} items skipped (too small a move, or outside hours)"]))
    except Exception:  # noqa: BLE001
        pass
    try:  # 24 Dec 2026 (user's brief): the live scanner's alerts, taken or not (quantscreen/scanner/report.py)
        from ..scanner.choices import everything
        from ..scanner.report import build, sections as scanner_sections
        rows, choices = everything()
        if rows:
            s_, x_ = scanner_sections(build(rows, choices, now.tz_convert("UTC")), section)
            summ += s_
            sections += x_
    except Exception as e:  # noqa: BLE001
        log(f"live scanner section left out: {type(e).__name__}")
    flags = []
    for name in ("forward.json", "my_forward.json"):
        for c in _load(name).get("cells") or []:
            if c.get("status") in ("VALIDATED", "AVOID") or c.get("vs_backtest") == "worse":
                shown = "on track, not proven" if c.get("status") == "VALIDATED" else c.get("status")  # the registration's word, which says too much
                flags.append(f"{c['id']}: {shown}{' (worse than its backtest)' if c.get('vs_backtest') == 'worse' else ''}")
    summ.append(("Flags this week: " + "; ".join(flags)) if flags else "No promotions, downgrades or drift this week.")
    html_ = page("Weekly virtual-trade report", [E(x) for x in summ], sections,
                 ["virtual", "closed", "R", "after_costs", "win_rate", "avg_r", "eur", "too_few", "testing", "vs_backtest", "drift"])
    mail = {"subject": f"Weekly virtual-trade report, week of {week_start:%d %b}", "html": html_, "images": []}
    return _deliver(mail, key, preview, log)


def _deliver(mail: dict, key: str, preview: str | None, log) -> bool:
    if preview:
        Path(preview).write_text("<!doctype html><meta charset=\"utf-8\">" + mail["html"])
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

"""Trade reminders for the e-mailed setups the user is in (user's requests, 3 Dec 2026: "set reminders of when to close, T1 etc";
"send me info on the trade while I tell you I'm in it"; "I'll tell you when I close or hit take profit and we can review").

The user tells Claude in chat which e-mailed trade they took; Claude runs `python -m quantscreen.notify.reminders take MARKET [--fill X]`,
which marks that card's journal plan taken = 1 and e-mails TRACKING now (the ticket, where price is against the plan, a calendar alarm for
the close-out). From then on the 5-minute news job (news.yml, `reminders tick`; the 15-minute job too) e-mails each event below for that
trade only, a status line once an hour, and a heads-up before a high-impact release. When the user says they closed, the trade is
logged from their screenshot as usual (journal, source manual) and reviewed; `python -m quantscreen.notify.reminders done MARKET` stops
the follow-ups.

Each setup the setup list e-mails is also a virtual trade in the journal (source 'alert', alerts_book.log_alert) with the card's own
entry, stop, T1, T2 and close-out time. run() reads completed 5-minute bars of each of today's
alert plans and e-mails what the plan says to do, once per event:

- FILLED: the entry was reached (limit / stop orders), with the ticket again.
- T1 REACHED: half should now be closed (position 1's take-profit); keep position 2 with its stop and T2.
- T2 REACHED: everything should be closed.
- STOP HIT: the trade is over; don't re-enter.
- CLOSING TIME: 30 minutes before the same-day close-out, if the plan is still open: close what's left.
- NOT FILLED: a limit / stop order whose window has passed: cancel it.

Levels are the card's (completed bars, stop first on a bar touching both), so a reminder can arrive up to ~10 minutes after the event;
the take-profit and stop orders on Trading 212 do the real work. Also: calendar_ics() builds a reminder file (.ics) attached to each setup
email, so the phone itself alarms before the close-out.
"""
from __future__ import annotations

import pandas as pd

CLOSE_WARN_S = 30 * 60
LOOKBACK_S = 20 * 3600
BAR_S = 15 * 60
STALE_S = 45 * 60  # an event whose bar closed longer ago than this isn't e-mailed (it's past acting on)


def events(plan: dict, df: pd.DataFrame, bar_s: int = BAR_S) -> dict:
    """{'filled': ts, 't1': ts, 't2': ts, 'stop': ts, 'done': bool} from completed 15m bars (UTC bar-open index). Bars after the
    signal only; market orders fill on the first one; limit / stop orders within trigger_window_bars; stop first."""
    out: dict = {}
    t0 = pd.Timestamp(int(plan["created_utc"]), unit="s", tz="UTC")
    cap = pd.Timestamp(int(plan["exit_by_utc"]), unit="s", tz="UTC") if plan.get("exit_by_utc") else None
    fl = t0.floor(f"{bar_s}s")
    d = df[df.index >= fl + pd.Timedelta(seconds=bar_s) * (0 if t0 == fl else 1)]
    if cap is not None:
        d = d[d.index < cap]
    if d.empty:
        return out
    sgn = 1 if plan["direction"] == "long" else -1
    e, st, t1 = float(plan["entry"]), float(plan["stop"]), float(plan["tp1"])
    t2 = float(plan["tp2"]) if plan.get("tp2") is not None else None
    typ = plan.get("entry_type") or "market"
    win = int(plan.get("trigger_window_bars") or 1) * max(1, BAR_S // bar_s)  # the window is in 15m bars
    start = None
    for k, (ts, b) in enumerate(d.iterrows()):
        if typ == "market":
            start = k
        elif typ == "limit" and ((b["Low"] <= e) if sgn > 0 else (b["High"] >= e)):
            start = k
        elif typ == "stop" and ((b["High"] >= e) if sgn > 0 else (b["Low"] <= e)):
            start = k
        if start is not None or k + 1 >= win:
            break
    if start is None:
        if len(d) >= win:
            out["expired"] = d.index[win - 1]
        return out
    out["filled"] = d.index[start]
    for ts, b in d.iloc[start:].iterrows():
        fav, adv = (b["High"], b["Low"]) if sgn > 0 else (-b["Low"], -b["High"])
        if adv <= sgn * st:  # stop first
            out["stop"] = ts
            out["done"] = True
            break
        if "t1" not in out and fav >= sgn * t1:
            out["t1"] = ts
            if t2 is None:
                out["done"] = True
                break
        if t2 is not None and fav >= sgn * t2:
            out.setdefault("t1", ts)
            out["t2"] = ts
            out["done"] = True
            break
    return out


def _uk(ts) -> str:
    return pd.Timestamp(ts).tz_convert("Europe/London").strftime("%H:%M")


def due(plans: list, bars_for, now: pd.Timestamp, was_sent, bar_s: int = BAR_S, events_for=None) -> list:
    """[(sent key, plan, kind, text)] for every event not e-mailed before. bars_for(plan) -> completed 15m bars on the plan's levels."""
    rows = []
    for p in plans:
        try:
            df = bars_for(p)
            ev = events(p, df, bar_s)
        except Exception:
            continue
        m, side = p["market"], ("BUY" if p["direction"] == "long" else "SELL")
        name = f"[{code_of(p)}] {side} {m}"
        f = lambda v: f"{float(v):,.2f}"  # noqa: E731
        two = p.get("tp2") is not None
        items = []
        if ev.get("expired") and (p.get("entry_type") or "market") != "market":
            items.append(("expired", f"{name}: NOT FILLED. The entry {f(p['entry'])} wasn't reached in time: CANCEL the pending order."))
        if ev.get("filled") and (p.get("entry_type") or "market") != "market":
            items.append(("filled", f"{name}: FILLED at {f(p['entry'])} ({_uk(ev['filled'])} UK bar). Check both stops ({f(p['stop'])}) and "
                          f"take-profits are set."))
        if ev.get("stop"):
            after = " on the second half (half was already closed at T1)" if ev.get("t1") else ""
            items.append(("stop", f"{name}: STOP {f(p['stop'])} HIT{after} ({_uk(ev['stop'])} UK bar). The trade is over: if anything is still "
                          "open, close it. Don't re-enter."))
        if ev.get("t1") and not (ev.get("stop") and ev["stop"] <= ev["t1"]):
            items.append(("t1", (f"{name}: T1 {f(p['tp1'])} REACHED ({_uk(ev['t1'])} UK bar). Position 1 (half) should be closed now. Keep "
                                 f"position 2 open with its stop {f(p['stop'])} and T2 {f(p['tp2'])}.") if two else
                          f"{name}: T1 {f(p['tp1'])} REACHED ({_uk(ev['t1'])} UK bar). Everything should be closed."))
        if ev.get("t2"):
            items.append(("t2", f"{name}: T2 {f(p['tp2'])} REACHED ({_uk(ev['t2'])} UK bar). Both positions should be closed. Trade done."))
        cap = p.get("exit_by_utc")
        if (cap and ev.get("filled") and not ev.get("done") and int(cap) - CLOSE_WARN_S <= now.timestamp() < int(cap) + BAR_S):
            items.append(("close", f"{name}: CLOSING TIME. Close anything still open by {_uk(pd.Timestamp(int(cap), unit='s', tz='UTC'))} UK "
                          "(same-day trade: no overnight hold)."))
        live = ev.get("filled") and not ev.get("done") and (not cap or now.timestamp() < int(cap))
        if live and now.minute < 5 and len(df):  # once an hour while in the trade: where it stands
            last = float(df["Close"].iloc[-1])
            risk = abs(float(p["entry"]) - float(p["stop"]))
            sg = 1 if p["direction"] == "long" else -1
            items.append((f"status{now.hour}", f"{name}: STILL OPEN, {sg * (last - float(p['entry'])) / risk:+.2f}R on the card's entry "
                          f"(last 5-minute close {f(last)}): {abs(last - float(p['stop'])):,.2f} points from the stop, "
                          + (f"{abs(float(p['tp1']) - last):,.2f} from T1." if not ev.get("t1") else f"{abs(float(p['tp2']) - last):,.2f} from T2.")
                          + " The plan says: hold until a stop, target or the close-out."))
        if live and events_for is not None:
            for e in events_for(p["market"], now):
                if "SOON" in e:
                    items.append(("news" + str(abs(hash(e)) % 10 ** 6), f"{name}: HEADS UP, high-impact release within 30 minutes: {e}. Price can jump "
                                  "through the stop or a target. The plan has no news exit (none was tested): keep the stop in place."))
        at = {"t1": ev.get("t1"), "t2": ev.get("t2"), "stop": ev.get("stop"), "filled": ev.get("filled"), "expired": ev.get("expired")}
        for kind, text in sorted(items, key=lambda it: at.get(it[0]) or now):  # in the order they happened
            key = f"rem:{kind}:{p['id']}"
            if was_sent(key):
                continue
            t = at.get(kind)
            if t is not None and t + pd.Timedelta(seconds=bar_s) < now - pd.Timedelta(seconds=STALE_S):
                rows.append((key, p, "stale", text))  # too old to act on (e.g. the first run): recorded as sent, not e-mailed
                continue
            rows.append((key, p, kind, text))
    return rows


def email(rows: list) -> dict:
    import html
    E = html.escape
    kind_of = lambda k: "status" if k.startswith("status") else "news" if k.startswith("news") else k  # noqa: E731
    colour = {"status": "#1d4ed8", "news": "#b45309", "t1": "#16a34a", "t2": "#16a34a", "stop": "#dc2626", "close": "#b45309", "expired": "#6b7280", "filled": "#1d4ed8"}
    word = {"t1": "T1 reached: close half", "t2": "T2 reached: all out", "stop": "stop hit", "close": "close by the close-out",
            "expired": "not filled: cancel", "filled": "filled", "status": "still open", "news": "news risk"}
    body = "".join(f"<div style='border-left:6px solid {colour[kind_of(k)]};padding:6px 10px;margin:8px 0;font-size:15px'>{E(t)}</div>"
                   for _, _, k, t in rows)
    subj = "TRADE UPDATE: " + "; ".join(f"{('BUY' if p['direction'] == 'long' else 'SELL')} {p['market']} {word[kind_of(k)]}" for _, p, k, _ in rows)
    from .layout import page
    first = rows[0]
    push = {"title": f"{'BUY' if first[1]['direction'] == 'long' else 'SELL'} {first[1]['market']}: {word[kind_of(first[2])]}",
            "body": first[3] + (f" (+{len(rows) - 1} more)" if len(rows) > 1 else ""), "tag": "rem:" + ",".join(k for k, *_ in rows)[:60]}
    return {"subject": subj[:180], "images": [], "push": push,
            "html": page("Trade update", ["What the plan says to do now, for setups you were e-mailed today (card levels, completed 5-minute "
                                          "bars). Your take-profit and stop orders on Trading 212 normally did this already: this is a check."],
                         [body], ["R"])}


def bars5(feed: str, shift: float, now: pd.Timestamp | None = None) -> pd.DataFrame:
    """Completed 5-minute bars (last 5 days) on the plan's levels: the 5-minute news job checks the trades the user is in."""
    from ..providers import YahooProvider
    now = now or pd.Timestamp.now(tz="UTC")
    df = YahooProvider(feed).prices("5d", "5m")[["Open", "High", "Low", "Close"]].dropna()
    df.index = df.index.tz_convert("UTC")
    return df[df.index + pd.Timedelta(minutes=5) <= now] + shift


def run(log=print, now: pd.Timestamp | None = None) -> int:
    from ..journal import Journal
    from . import emails
    from .etf_monthly import mark, was_sent
    now = now or pd.Timestamp.now(tz="UTC")
    if now.dayofweek >= 5:
        return 0
    j = Journal()
    # only the trades the user said they're in (user's call, 3 Dec 2026: "send me info on the trade while I tell you I'm in it")
    plans = j.plans("source = ? AND created_utc > ? AND taken = 1", ("alert", int(now.timestamp()) - LOOKBACK_S), limit=200)
    if not plans:
        return 0
    cache: dict = {}

    def bars_for(p):
        k = (p["price_feed"], float(p.get("price_shift") or 0.0))
        if k not in cache:
            cache[k] = bars5(k[0], k[1], now)
        return cache[k]
    from ..setuplist import events_for
    rows = due(plans, bars_for, now, was_sent, bar_s=300, events_for=events_for)
    for key, _, kind, _ in rows:
        if kind == "stale":
            mark(key)
    rows = [r for r in rows if r[2] != "stale"]
    if not rows:
        return 0
    emails.send(email(rows))
    for key, *_ in rows:
        mark(key)
    log(f"trade reminders: {len(rows)} ({', '.join(k for _, _, k, _ in rows)})")
    return len(rows)


def calendar_ics(setups: list, now: pd.Timestamp | None = None) -> bytes | None:
    """One calendar event per same-day setup: 'Close <market> by <time> UK', 15 minutes before the close-out, with an alarm, so the
    phone reminds you even without the follow-up email. Opening the attachment adds it to the calendar."""
    now = now or pd.Timestamp.now(tz="UTC")
    cap = now.tz_convert("America/New_York").normalize() + pd.Timedelta(hours=16)
    at = (cap - pd.Timedelta(minutes=15)).tz_convert("UTC")
    ev = []
    for i, s in enumerate(setups):
        pl = s.get("plan") or {}
        if not pl.get("close_uk"):
            continue
        st = at.strftime("%Y%m%dT%H%M%SZ")
        en = (at + pd.Timedelta(minutes=15)).strftime("%Y%m%dT%H%M%SZ")
        what = f"Close {pl.get('side', '')} {s.get('market')} by {pl['close_uk']} UK"
        desc = (pl.get("headline") or "").replace(",", "\\,").replace(";", "\\;")
        ev.append("\r\n".join([
            "BEGIN:VEVENT", f"UID:edge-{s.get('key', i)}-{st}@edge-analyst".replace(" ", "_")[:200], f"DTSTAMP:{now.strftime('%Y%m%dT%H%M%SZ')}",
            f"DTSTART:{st}", f"DTEND:{en}", f"SUMMARY:{what}", f"DESCRIPTION:{desc}",
            "BEGIN:VALARM", "ACTION:DISPLAY", f"DESCRIPTION:{what}", "TRIGGER:PT0M", "END:VALARM", "END:VEVENT"]))
    if not ev:
        return None
    return ("\r\n".join(["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Edge Analyst//reminders//EN", "METHOD:PUBLISH"] + ev + ["END:VCALENDAR"])
            + "\r\n").encode()


def code_of(p: dict) -> str:
    from ..setuplist import track_code
    return track_code({"key": str(p.get("card_id") or "")[len("alert:"):], "market": p.get("market")})


def _find(j, market: str, now: pd.Timestamp) -> dict | None:
    """The e-mailed card with this tracking code (e.g. US500-K7QM, last 3 days), else today's most recent card for a market name
    ('US500', 'oil', 'Oil (WTI)')."""
    c = market.strip().upper()
    if "-" in c and len(c.rsplit("-", 1)[1]) == 4:
        rows = [p for p in j.plans("source = ? AND created_utc > ?", ("alert", int(now.timestamp()) - 3 * 86400), limit=1000)
                if code_of(p) == c]
        return max(rows, key=lambda p: p["created_utc"]) if rows else None
    m = market.lower().replace(" ", "")
    rows = [p for p in j.plans("source = ? AND created_utc > ?", ("alert", int(now.timestamp()) - LOOKBACK_S), limit=200)
            if m in str(p["market"]).lower().replace(" ", "") or str(p["market"]).lower().replace(" ", "").startswith(m)]
    return max(rows, key=lambda p: p["created_utc"]) if rows else None


def status_text(p: dict, ev: dict, last: float | None) -> list:
    sgn = 1 if p["direction"] == "long" else -1
    e, st, t1 = float(p["entry"]), float(p["stop"]), float(p["tp1"])
    risk = abs(e - st)
    f = lambda v: f"{float(v):,.2f}"  # noqa: E731
    out = []
    if last is not None and risk:
        r = sgn * (last - e) / risk
        out.append(f"Last completed 5-minute close {f(last)}: {r:+.2f}R on the card's entry {f(e)}; "
                   f"{abs(last - st):,.2f} points from the stop {f(st)}, {abs(t1 - last):,.2f} from T1 {f(t1)}.")
    for k, w in (("t1", f"T1 {f(t1)} already reached ({{}} UK bar): position 1 should be closed."),
                 ("t2", "T2 already reached ({} UK bar): the plan is finished."), ("stop", "The stop was already hit ({} UK bar): the plan is finished.")):
        if ev.get(k):
            out.append(w.format(_uk(ev[k])))
    if p.get("exit_by_utc"):
        out.append(f"Close anything still open by {_uk(pd.Timestamp(int(p['exit_by_utc']), unit='s', tz='UTC'))} UK (calendar alarm attached).")
    return out


def take(market: str, fill: float | None = None, log=print, now: pd.Timestamp | None = None, send: bool = True) -> dict | None:
    """The user is in the trade from today's e-mailed card for `market`: follow it, and e-mail TRACKING now."""
    import html
    import json
    from ..journal import Journal
    from . import emails
    from .etf_monthly import mark
    from .layout import page
    now = now or pd.Timestamp.now(tz="UTC")
    j = Journal()
    p = _find(j, market, now)
    if not p:
        log(f"no e-mailed card for {market} (codes: last 3 days; market names: last 20 hours)")
        return None
    if send:
        j.update_plan(p["id"], taken=1)
    df = bars5(p["price_feed"], float(p.get("price_shift") or 0.0), now)
    ev = events(p, df, 300)
    for k in ("t1", "t2", "stop", "filled", "expired"):  # already happened: in this email, not again as a follow-up
        if ev.get(k) and send:
            mark(f"rem:{k}:{p['id']}")
    snap = p.get("snapshot")
    try:
        snap = json.loads(snap) if isinstance(snap, str) else (snap or {})
    except ValueError:
        snap = {}
    pl = snap.get("plan") or {}
    E = html.escape
    side = "BUY" if p["direction"] == "long" else "SELL"
    lines = status_text(p, ev, float(df["Close"].iloc[-1]) if len(df) else None)
    if fill is not None:
        risk = abs(float(p["entry"]) - float(p["stop"]))
        sd, td = (-1, 1) if p["direction"] == "long" else (1, -1)
        lines.insert(0, f"Your fill {fill:,.2f}. Same distances from it: stop {fill + sd * risk:,.2f}, T1 {fill + td * abs(float(p['tp1']) - float(p['entry'])):,.2f}"
                     + (f", T2 {fill + td * abs(float(p['tp2']) - float(p['entry'])):,.2f}" if p.get("tp2") is not None else "") + ".")
    try:  # other trades the user is in that move with or against this one (riskboard, ported TradingAgents maths)
        from ..riskboard import tracked_trades, warning_lines
        others = [t for t in tracked_trades(now) if not (t["market"] == p["market"] and t["side"] == (1 if p["direction"] == "long" else -1))]
        lines += warning_lines(p["market"], 1 if p["direction"] == "long" else -1, others)
    except Exception:
        pass
    from ..setuplist import ticket_html
    body = ("<div style='font-size:15px'><ul>" + "".join(f"<li>{E(x)}</li>" for x in lines) + "</ul></div>"
            + (ticket_html(pl) if pl.get("steps") else "")
            + "<div style='font-size:13px;color:#6b7280'>From now on you'll get an email when T1, T2 or the stop is reached and 30 minutes "
              "before the close-out. Tell Claude when you close it (a screenshot) to log and review it.</div>")
    mail = {"subject": f"TRACKING {code_of(p)}: {side} {p['market']} (you're in)", "images": [],
            "push": {"title": f"Tracking {side} {p['market']}", "body": " ".join(lines)[:180], "tag": f"track:{p['id']}"},
            "html": page(f"Tracking your {side} {p['market']}", [], [body], ["R"])}
    ics = calendar_ics([{"key": p["id"], "market": p["market"], "plan": {**pl, "side": side, "close_uk": _uk(pd.Timestamp(int(p["exit_by_utc"]), unit="s", tz="UTC"))
                                                                                          if p.get("exit_by_utc") else None}}], now)
    if ics:
        mail["attachments"] = [("close-reminder.ics", ics, "text", "calendar")]
    if send:
        emails.send(mail)
    log(f"tracking {side} {p['market']} (plan {p['id']})")
    return {"plan": p, "events": ev, "lines": lines, "mail": mail}


def done(market: str, log=print, now: pd.Timestamp | None = None) -> bool:
    """The user closed it: stop the follow-ups for that card."""
    from ..journal import Journal
    now = now or pd.Timestamp.now(tz="UTC")
    j = Journal()
    p = _find(j, market, now)
    if not p:
        return False
    j.update_plan(p["id"], taken=0)
    log(f"stopped following {p['market']} (plan {p['id']})")
    return True


if __name__ == "__main__":
    import sys
    a = sys.argv[1:]
    if a[:1] == ["take"] and len(a) >= 2:
        take(a[1], float(a[a.index("--fill") + 1]) if "--fill" in a else None, send="--dry-run" not in a)
    elif a[:1] == ["tick"]:
        run()
    elif a[:1] == ["done"] and len(a) >= 2:
        done(a[1])
    else:
        print("usage: python -m quantscreen.notify.reminders take CODE|MARKET [--fill X] [--dry-run] | done CODE|MARKET | tick")

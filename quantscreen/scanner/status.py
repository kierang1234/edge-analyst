"""What the website shows about the live scanner. The scanner (on the Mac) publishes a short status to the online journal about once a minute; the site reads it.
No status for 3 minutes while New York is open = offline: the page says so instead of showing old data as live."""
from __future__ import annotations

import json
import time

import pandas as pd

from ..data.sessions import ET, ny_close, ny_close_min
from .names import NAMES, STRATEGY

TABLE = "CREATE TABLE IF NOT EXISTS scanner_status (id TEXT PRIMARY KEY, body TEXT, updated_utc TEXT)"
QUIET = 180
RECENT = 25


def snapshot(svc, scanned: dict, markets, emails: bool, errors: dict, stopped: bool = False) -> dict:
    now, rows = svc.clock(), []
    for m in markets:
        k = svc.markets[m]
        ok, why = svc.health(m)
        q = k.quote
        rows.append({"market": m, "ok": ok, "why": why, "price": q and round((q.bid + q.ask) / 2, 2), "price_utc": q and q.ts.isoformat(),
                     "candle_utc": k.last["15m"].isoformat() if k.last.get("15m") is not None else None, "scanned_utc": scanned[m].isoformat() if scanned.get(m) is not None else None})
    return {"provider": svc.feed.label, "connected": svc.connected, "drops": svc.drops, "emails": emails, "errors": len(errors), "stopped": stopped, "markets": rows, "at_utc": now.isoformat()}


def publish(body: dict, journal=None) -> None:
    from ..journal import Journal
    with (journal or Journal()).conn() as c:
        c.execute(TABLE)
        c.execute("INSERT INTO scanner_status (id, body, updated_utc) VALUES ('now', ?, ?) ON CONFLICT (id) DO UPDATE SET body = excluded.body, updated_utc = excluded.updated_utc",
                  (json.dumps(body), body["at_utc"]))


def _read(journal) -> dict | None:
    with journal.conn() as c:
        c.execute(TABLE)
        r = c.execute("SELECT body FROM scanner_status WHERE id = 'now'").fetchall()
    return json.loads(dict(r[0])["body"]) if r else None


def next_open(now: pd.Timestamp) -> pd.Timestamp:
    for k in range(12):
        d = (now.tz_convert(ET).normalize() + pd.Timedelta(days=k, hours=2)).normalize()
        t = pd.Timestamp(f"{d.date()} 09:30", tz=ET)
        if d.weekday() < 5 and ny_close_min(d.date()) is not None and t > now:
            return t.tz_convert("UTC")
    return now


def state(s: dict | None, now: pd.Timestamp) -> tuple:
    """(key, sentence): live, warning, offline, closed or never."""
    day = now.tz_convert(ET).date()
    open_ = now.tz_convert(ET).weekday() < 5 and ny_close_min(day) is not None and pd.Timestamp(f"{day} 09:30", tz=ET) <= now < ny_close(day)
    if not open_:
        return "closed", "The US market is closed, so the scanner is resting."
    if s is None:
        return "never", "The scanner hasn't reported yet."
    if s["stopped"] or (now - pd.Timestamp(s["at_utc"])).total_seconds() > QUIET:
        return "offline", "The scanner is offline. It runs on the Mac, which must be on, awake and online."
    bad = [m for m in s["markets"] if not m["ok"]]
    if not s["connected"] or len(bad) == len(s["markets"]):
        return "warning", "The scanner is on, but its live prices are paused. No new alerts until they're back."
    if bad:
        return "warning", "Live, but alerts are paused for " + ", ".join(NAMES[m["market"]][0] for m in bad) + "."
    return "live", "Live. All markets have fresh prices."


def _alert(a: dict, choices: dict | None) -> dict:
    p = a["payload"]
    out = {k: a[k] for k in ("market", "side", "tf", "rule", "state", "reason", "known_utc", "entry_utc", "outcome", "r")}
    out.update(name=NAMES.get(a["market"], (a["market"], ""))[0], fund=NAMES.get(a["market"], ("", ""))[1], strategy=STRATEGY.get(a["strategy"], a["strategy"]), sent=bool(a["sent"]), entry=p.get("entry"),
               stop=p.get("stop"), target=p.get("target"), plan_r=p.get("r_after_cost"), expires_utc=p.get("expires_utc"), cats=len(p.get("categories") or []), why=(a["result"] or {}).get("why", ""))
    if choices is not None:                                  # the owner's own answers and links, never on the public page
        from .choices import links
        x = choices.get(a["code"])
        out["choice"] = x and {"choice": x["choice"], "reason": x["reason"]}
        l = links(a["id"]) if a["sent"] and not a["outcome"] and a["state"] != "CANCELLED" else None
        out["link"] = l and l["take"].split("?")[0].split(".com", 1)[1]
    return out


def view(rows: list, choices: dict, status: dict | None, cfg: dict, tested: dict, now: pd.Timestamp, owner: bool = False) -> dict:
    from . import report
    rep = report.build(rows, choices, now)
    key, text = state(status, now)
    active = [a for a in rows if a["state"] == "WATCH" and pd.Timestamp(a["payload"]["expires_utc"]) > now or a["state"] == "ENTRY" and not a["outcome"]]
    ch = choices if owner else None
    strat = rep["groups"]["strategy"]
    names = [f"{STRATEGY[s]} ({tf})" for s in cfg["strategies"] for tf in cfg["timeframes"]]
    return {"now_utc": now.isoformat(), "state": key, "text": text, "next_open_utc": next_open(now).isoformat() if key == "closed" else None, "owner": owner,
            "status": status and {**status, "markets": [{**m, "name": NAMES[m["market"]][0], "fund": NAMES[m["market"]][1]} for m in status["markets"]]},
            "active": [_alert(a, ch) for a in reversed(active)], "recent": [_alert(a, ch) for a in rows[::-1] if a["sent"]][:RECENT],
            "held": [_alert(a, None) for a in rows[::-1] if not a["sent"]][:RECENT], "total": rep["total"], "week": rep["week"], "waiting": rep["waiting"],
            "strategies": [{"name": n, **strat.get(n, {"n": 0}), "status": rep["status"].get(n, "Experimental")} for n in names],
            "groups": {k: rep["groups"][k] for k in ("market", "type") + (("choice",) if owner else ())}, "ideas": rep["ideas"], "tested": tested}


_cache: dict = {}


def load(cfg: dict, tested: dict, owner: bool = False, journal=None, now: pd.Timestamp | None = None) -> dict:
    """The page's data; the journal is read at most every 20 seconds."""
    from .choices import everything
    if journal is not None or time.time() - _cache.get("t", 0) > 20:
        from ..journal import Journal
        j = journal or Journal()
        rows, ch = everything(j)
        _cache.update(t=time.time(), d=(rows, ch, _read(j)))
    return view(*_cache["d"], cfg, tested, now or pd.Timestamp.now(tz="UTC"), owner)

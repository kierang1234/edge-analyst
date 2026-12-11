"""Shadow log of the rulebook checklists (11 Dec 2026, user's go-ahead: the last TODO, "shadow-logging FAIL Us live").

Every 15 minutes in the New York session (book.live_scan.every_15) the checklist (checklist.check) runs for U1-U4, U17 and U19 on
US100, US500, GOLD and OIL, on live completed candles. Whenever it gets far enough to draw a plan (entry / stop / targets) the plan is
recorded once per day, market, strategy and side, PASS (every required rule met) or FAIL (which required rules failed), and later settled
as a would-be trade on the same feed's completed 5m bars: limit at the entry from the next bar on, stop first, all out at T2 (the rule's
2R check is to T2) or at 15:55 New York, cost from data/costs.csv. A daily funnel row per market and strategy keeps the first required
rule that failed when no plan appeared. The question it answers: do the rules the user skips cost or save R? Descriptive only: it never
changes a checklist, card or alert, and under 30 settled trades a group is far too few to judge.
"""
from __future__ import annotations

import json
import time

import pandas as pd

MARKETS = ("US100", "US500", "GOLD", "OIL")
STRATEGIES = ("U1", "U2", "U3", "U4", "U17", "U19")
CLOSE_TOD = 15 * 60 + 55          # flat by 15:55 New York
TABLE = ("CREATE TABLE IF NOT EXISTS rulebook_shadow (key TEXT PRIMARY KEY, day TEXT, market TEXT, strategy TEXT, kind TEXT, "
         "verdict TEXT, failed TEXT, steps TEXT, plan TEXT, created_utc BIGINT, status TEXT, filled INTEGER, gross_r REAL, net_r REAL, "
         "exit_reason TEXT, settled_utc BIGINT)")


def _journal(journal=None):
    from ...journal import Journal
    return journal or Journal()


def _ensure(c) -> None:
    c.execute(TABLE)


def ny_day(ts: pd.Timestamp) -> str:
    return ts.tz_convert("America/New_York").strftime("%Y-%m-%d")


def record(res: dict, now: pd.Timestamp, journal=None) -> str | None:
    """Store one checklist result. Returns 'plan', 'funnel' or None (not live / unsupported)."""
    if not res.get("supported") or res.get("replay") or not res.get("steps"):
        return None
    day = ny_day(now)
    req = [s for s in res["steps"] if s.get("required")]
    ok = lambda v: None if v is None else bool(v)  # checklist values can be numpy booleans
    failed = [s["key"] for s in req if ok(s.get("ok")) is not True]
    steps = json.dumps({s["key"]: ok(s.get("ok")) for s in res["steps"]})
    plan = {k: (v if v is None or isinstance(v, str) else float(v)) for k, v in (res.get("plan") or {}).items()}
    j = _journal(journal)
    with j.conn() as c:
        _ensure(c)
        if plan.get("entry") is None or plan.get("stop") is None or plan.get("t2") is None:
            key = f"{day}|{res['market']}|{res['strategy']}|funnel"
            c.execute("DELETE FROM rulebook_shadow WHERE key = ?", (key,))
            c.execute("INSERT INTO rulebook_shadow (key, day, market, strategy, kind, verdict, failed, steps, created_utc, status) "
                      "VALUES (?, ?, ?, ?, 'funnel', 'FAIL', ?, ?, ?, 'none')",
                      (key, day, res["market"], res["strategy"], ",".join(failed) or "no plan", steps, int(now.timestamp())))
            return "funnel"
        verdict = "FAIL" if failed else "PASS"
        key = f"{day}|{res['market']}|{res['strategy']}|{plan['side']}"
        row = c.execute("SELECT verdict, status FROM rulebook_shadow WHERE key = ?", (key,)).fetchone()
        if row is None:
            c.execute("INSERT INTO rulebook_shadow (key, day, market, strategy, kind, verdict, failed, steps, plan, created_utc, status) "
                      "VALUES (?, ?, ?, ?, 'plan', ?, ?, ?, ?, ?, 'open')",
                      (key, day, res["market"], res["strategy"], verdict, ",".join(failed), steps, json.dumps(plan), int(now.timestamp())))
        elif dict(row)["verdict"] == "FAIL" and verdict == "PASS" and dict(row)["status"] == "open":
            # the same plan later met every rule: that's when the user would take it
            c.execute("UPDATE rulebook_shadow SET verdict = 'PASS', failed = '', steps = ?, plan = ?, created_utc = ? WHERE key = ?",
                      (steps, json.dumps(plan), int(now.timestamp()), key))
        return "plan"


def run(now: pd.Timestamp | None = None, journal=None, check=None, log=print) -> dict:
    """One pass in the New York session (09:35-15:45 ET, weekdays). Never raises."""
    now = now or pd.Timestamp.now(tz="UTC")
    ny = now.tz_convert("America/New_York")
    tod = ny.hour * 60 + ny.minute
    if ny.weekday() >= 5 or not (9 * 60 + 35 <= tod <= 15 * 60 + 45):
        return {"skipped": "outside the New York session"}
    if check is None:
        from .checklist import check
    out = {"plan": 0, "funnel": 0, "failed": 0}
    for m in MARKETS:
        for s in STRATEGIES:
            try:
                k = record(check(m, s), now, journal)
                if k:
                    out[k] += 1
            except Exception as e:  # noqa: BLE001
                out["failed"] += 1
                log(f"rulebook shadow {m} {s}: {type(e).__name__}: {str(e)[:60]}")
    log(f"rulebook shadow: {out}")
    return out


def simulate(plan: dict, bars: pd.DataFrame, created_utc: int) -> dict | None:
    """Would-be trade on completed 5m bars after the plan was recorded. None while the day isn't over."""
    side = 1 if plan["side"] == "long" else -1
    entry, stop, t2 = float(plan["entry"]), float(plan["stop"]), float(plan["t2"])
    risk = side * (entry - stop)
    if risk <= 0:
        return {"filled": 0, "gross_r": None, "exit_reason": "bad levels"}
    start = pd.Timestamp(created_utc, unit="s", tz="UTC")
    after = bars[bars.index >= start]
    day = ny_day(start)
    ny = after.index.tz_convert("America/New_York")
    after = after[(ny.strftime("%Y-%m-%d") == day)]
    ny = after.index.tz_convert("America/New_York")
    tod = ny.hour * 60 + ny.minute
    if not len(after) or tod[-1] + 5 < CLOSE_TOD + 5:
        return None  # the session hasn't finished on this feed yet
    filled = False
    for (ts, b), t in zip(after.iterrows(), tod):
        if t >= CLOSE_TOD:
            if filled:
                return {"filled": 1, "gross_r": round(side * (float(b.Open) - entry) / risk, 3), "exit_reason": "session_close", "risk": risk}
            return {"filled": 0, "gross_r": None, "exit_reason": "not filled"}
        if not filled:
            if (b.Low <= entry) if side > 0 else (b.High >= entry):
                filled = True
            else:
                continue
        if (b.Low <= stop) if side > 0 else (b.High >= stop):        # stop first on a bar touching both
            return {"filled": 1, "gross_r": -1.0, "exit_reason": "stop", "risk": risk}
        if (b.High >= t2) if side > 0 else (b.Low <= t2):
            return {"filled": 1, "gross_r": round(side * (t2 - entry) / risk, 3), "exit_reason": "t2", "risk": risk}
    return None


def settle(journal=None, fetch=None, now: pd.Timestamp | None = None, log=print) -> int:
    """Settle open plans whose New York session has ended. Never raises."""
    from ...data.costs import round_trip
    from .checklist import FUT, _fetch
    fetch = fetch or (lambda m: _fetch(FUT[m], "5m", "5d"))
    j = _journal(journal)
    with j.conn() as c:
        _ensure(c)
        rows = [dict(r) for r in c.execute("SELECT key, market, plan, created_utc FROM rulebook_shadow WHERE status = 'open'").fetchall()]
    done = 0
    bars: dict = {}
    for r in rows:
        try:
            if r["market"] not in bars:
                bars[r["market"]] = fetch(r["market"])
            plan = json.loads(r["plan"])
            res = simulate(plan, bars[r["market"]], int(r["created_utc"]))
            if res is None:
                if time.time() - int(r["created_utc"]) > 4 * 86400:  # the feed no longer has the day: give up honestly
                    res = {"filled": 0, "gross_r": None, "exit_reason": "no bars"}
                else:
                    continue
            net = None
            if res.get("gross_r") is not None:
                net = round(res["gross_r"] - round_trip(r["market"], float(plan["entry"])) / res["risk"], 3)
            with j.conn() as c:
                c.execute("UPDATE rulebook_shadow SET status = 'settled', filled = ?, gross_r = ?, net_r = ?, exit_reason = ?, settled_utc = ? "
                          "WHERE key = ?", (res["filled"], res.get("gross_r"), net, res["exit_reason"], int(time.time()), r["key"]))
            done += 1
        except Exception as e:  # noqa: BLE001
            log(f"rulebook shadow settle {r['key']}: {type(e).__name__}")
    if done:
        log(f"rulebook shadow: settled {done}")
    return done


def _group(rows: list) -> dict:
    f = [r for r in rows if r.get("filled") and r.get("net_r") is not None]
    n = len(f)
    avg = round(sum(r["net_r"] for r in f) / n, 3) if n else None
    return {"plans": len(rows), "filled": n, "won_pct": round(100 * sum(r["net_r"] > 0 for r in f) / n) if n else None,
            "avg_net_r": avg, "avg_gross_r": round(sum(r["gross_r"] for r in f) / n, 3) if n else None,
            "label": "none filled yet" if not n else ("far too few to judge" if n < 30 else "progress, not proof")}


def summary(journal=None, days: int = 120) -> dict:
    """PASS vs FAIL per strategy, which required rule failed, and the daily funnel."""
    j = _journal(journal)
    cut = int(time.time() - days * 86400)
    with j.conn() as c:
        _ensure(c)
        rows = [dict(r) for r in c.execute("SELECT * FROM rulebook_shadow WHERE created_utc >= ? ORDER BY created_utc DESC", (cut,)).fetchall()]
    plans = [r for r in rows if r["kind"] == "plan"]
    settled = [r for r in plans if r["status"] == "settled"]
    by = []
    for s in STRATEGIES:
        for v in ("PASS", "FAIL"):
            g = [r for r in settled if r["strategy"] == s and r["verdict"] == v]
            if g:
                by.append({"strategy": s, "verdict": v, **_group(g)})
    rules: dict = {}
    for r in settled:
        for k in filter(None, (r["failed"] or "").split(",")):
            rules.setdefault(k, []).append(r)
    by_rule = [{"rule": k, **_group(v)} for k, v in sorted(rules.items(), key=lambda kv: -len(kv[1]))]
    funnel: dict = {}
    with_plan = {(r["day"], r["market"], r["strategy"]) for r in plans}
    for r in rows:
        if r["kind"] == "funnel" and (r["day"], r["market"], r["strategy"]) not in with_plan:
            first = (r["failed"] or "no plan").split(",")[0]
            funnel.setdefault(r["strategy"], {}).setdefault(first, 0)
            funnel[r["strategy"]][first] += 1
    recent = [{k: r[k] for k in ("day", "market", "strategy", "verdict", "failed", "status", "filled", "net_r", "exit_reason")}
              | {"plan": json.loads(r["plan"] or "{}")} for r in plans[:25]]
    return {"total": {"plans": len(plans), "open": sum(r["status"] == "open" for r in plans), **_group(settled)},
            "pass": _group([r for r in settled if r["verdict"] == "PASS"]), "fail": _group([r for r in settled if r["verdict"] == "FAIL"]),
            "by_strategy": by, "by_failed_rule": by_rule, "funnel": funnel, "recent": recent,
            "since": min((r["day"] for r in rows), default=None),
            "note": ("Every plan your rulebook checklists (U1-U4, U17, U19 on US100, US500, GOLD, OIL) drew in the live New York session, "
                     "whether it met every required rule (PASS) or not (FAIL), settled as a would-be trade: limit at the entry, stop first, "
                     "all out at T2 or 15:55 New York, cost from data/costs.csv. Yahoo futures 5m, about 10 minutes delayed. A failed rule "
                     "whose trades did better than the passes is a question for a new pre-registered test, never a reason to drop the rule. "
                     "Under 30 filled trades: far too few to judge.")}

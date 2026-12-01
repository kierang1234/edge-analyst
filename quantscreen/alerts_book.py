"""Virtual trades of every quality alert, reviews of every closed trade, and per-strategy findings (user's request, 1 Dec 2026:
"every green recommended trade, take it virtually and report findings: should profit have been taken earlier or later, the stop lower or
higher; record everything with the trades I take on my demo account; know which strategies we use, create strategies, apply them again").

- log_alert(setup): the alert's own plan as a journal plan (source 'alert', setup_id 'alert.<strategy>'): same entry type and price, stop,
  half at T1 / rest at T2, cancel window, flat by the New York close; settled by journal/settle.py like every plan (completed bars, stop
  first, costs). Prices on the market the setup was computed on (ETF or futures), so settlement and the plan agree.
- review(plan): for a settled alert or a trade the user logged: how far price went for / against before and after the exit, whether the stop
  was hit and price then reached the target (too tight), whether the trade could have used a tighter stop, how much was left after the exit,
  the best exit in hindsight. Hindsight is a description, not a rule.
- findings(): per strategy (5+ reviewed trades): win rate, average R, how often stops were hit and price then reached T1, the stop that
  would have held most winners, how far winners ran. Each finding is a HYPOTHESIS for a new pre-registered variant, never applied directly.
- playbook(): every strategy in use (alerts and the user's trades) with its rules, records and findings; saved for the site and e-mailed
  daily after the close.
"""
from __future__ import annotations

import json
import time

import numpy as np
import pandas as pd

SOURCE = "alert"


def _exit_by_utc(now: pd.Timestamp) -> int:
    ny = now.tz_convert("America/New_York")
    return int((ny.normalize() + pd.Timedelta(hours=16)).tz_convert("UTC").timestamp())


def _feed(s: dict) -> tuple:
    """(price feed, shift) the setup's levels are on."""
    if s.get("source") == "engine":
        from .engine.snapshot import _basis
        from .instruments import resolve
        spec = resolve(s["market"])
        feed = spec.get("fut") or spec["cash"]
        try:
            b = float(_basis(spec)) if spec.get("fut") and feed != spec["cash"] else 0.0
        except Exception:
            b = 0.0
        return feed, b
    return s.get("symbol") or s["market"], 0.0


def plan_from(s: dict, now: pd.Timestamp | None = None) -> dict | None:
    if s.get("entry") is None or s.get("stop") is None or s.get("t1") is None:
        return None
    now = now or pd.Timestamp.now(tz="UTC")
    pl = s.get("plan") or {}
    typ = {"Limit": "limit", "Stop": "stop", "Market": "market"}.get(pl.get("type"), "market")
    feed, shift = _feed(s)
    risk = abs(s["entry"] - s["stop"])
    cost = (s.get("cost_r") or 0.0) * risk
    return dict(created_utc=int(now.timestamp()), source=SOURCE, setup_id=f"alert.{s['strategy']}", market=s["market"], price_feed=feed,
                price_shift=round(shift, 6), timeframe="15m", horizon="day", settle_tf="15m",
                direction="long" if s["side"] == "LONG" else "short", entry_type=typ, entry=s["entry"], stop=s["stop"], tp1=s["t1"],
                tp2=s.get("t2"), cost_points=round(cost, 6), cost_confirmed=0, planned_r=s.get("r_t2") or s.get("r_t1"),
                trigger_window_bars=1 if typ == "market" else 4, max_hold_bars=40, verdict="ALERT", taken=0, off_system=0,
                card_id="alert:" + s["key"], exit_by_utc=_exit_by_utc(now), scale_half=1 if s.get("t2") is not None else 0,
                planned_entry=s["entry"], planned_stop=s["stop"], planned_tp1=s["t1"],
                snapshot={"name": s.get("name"), "plan": pl, "quality": s.get("quality"), "alert_why": s.get("alert_why"),
                          "history": s.get("history"), "live": s.get("live"), "yours": s.get("yours_text"), "platform": s.get("platform")},
                notes=(f"Virtual trade of a quality alert ({s.get('alert_why')}): {s['side']} {s['market']}, {s.get('name')}. The plan as sent; "
                       f"settled automatically from later bars on {feed}."))


def log_alert(s: dict, journal=None) -> int | None:
    from .journal import Journal
    j = journal or Journal()
    f = plan_from(s)
    if not f or j.plans("card_id = ?", (f["card_id"],), limit=1, light=True):
        return None
    return j.insert_plan(**f)


def settle(journal=None, log=print) -> dict:
    from .journal import Journal
    from .journal.settle import settle_open
    r = settle_open(journal or Journal(), source=SOURCE)
    if r.get("settled"):
        log(f"alert trades: {r}")
    return r


# ---------------------------------------------------------------- reviews
def _bars(feed: str, shift: float) -> pd.DataFrame:
    from .journal.settle import _bars as jb
    return jb(feed, "15m", shift)


def review(p: dict, bars: pd.DataFrame | None = None) -> dict | None:
    """Findings for one settled plan (alert or the user's own trade). Uses 15m bars from the fill to the New York close."""
    if p.get("status") != "settled":
        return None
    try:
        df = bars if bars is not None else _bars(p["price_feed"], float(p.get("price_shift") or 0.0))
    except Exception:
        return None
    sgn = 1 if p["direction"] == "long" else -1
    entry, stop, t1 = float(p.get("fill_price") or p["entry"]), float(p["stop"]), float(p["tp1"])
    t2 = float(p["tp2"]) if p.get("tp2") is not None else None
    risk = abs(float(p["entry"]) - stop)
    if not risk:
        return None
    out = {"id": p["id"], "market": p["market"], "setup": p["setup_id"], "side": p["direction"], "source": p["source"],
           "result_r": p.get("realised_r"), "exit_reason": p.get("exit_reason"), "findings": []}
    if not p.get("triggered"):
        after = df[df.index >= pd.Timestamp(int(p["created_utc"]), unit="s", tz="UTC")].iloc[: int(p.get("trigger_window_bars") or 4)]
        if len(after):
            best = (after["Low"].min() if sgn > 0 else after["High"].max())
            gap = sgn * (best - float(p["entry"])) / risk
            out["findings"].append(f"Never filled: price came within {max(gap, 0):.2f}R of the entry in the fill window. "
                                   "No trade was the plan working as written.")
        return out
    t_in = pd.Timestamp(int(p["trigger_utc"]), unit="s", tz="UTC")
    t_out = pd.Timestamp(int(p["exit_utc"]), unit="s", tz="UTC")
    close = t_in.tz_convert("America/New_York").normalize() + pd.Timedelta(hours=16)
    day = df[(df.index >= t_in) & (df.index < close.tz_convert("UTC"))]
    held = day[day.index <= t_out]
    later = day[day.index > t_out]
    if day.empty:
        return out
    fav = lambda x: (x["High"].max() - entry) * sgn / risk if sgn > 0 else (entry - x["Low"].min()) / risk  # noqa: E731
    adv = lambda x: (entry - x["Low"].min()) / risk if sgn > 0 else (x["High"].max() - entry) / risk  # noqa: E731
    mfe_held, mae_held = fav(held) if len(held) else 0.0, adv(held) if len(held) else 0.0
    mfe_day, mae_day = fav(day), adv(day)
    r_t1 = abs(t1 - float(p["entry"])) / risk
    r_t2 = abs(t2 - float(p["entry"])) / risk if t2 is not None else None
    res = float(p.get("realised_r") or p.get("gross_r") or 0.0)
    out.update(mfe_held_r=round(mfe_held, 2), mae_held_r=round(mae_held, 2), mfe_day_r=round(mfe_day, 2), mae_day_r=round(mae_day, 2),
               best_exit_r=round(mfe_day, 2))
    reason = str(p.get("exit_reason") or "")
    F = out["findings"]
    if "stop" in reason or res <= -0.9:
        after_mfe = fav(later) if len(later) else 0.0
        if after_mfe >= r_t1:
            F.append(f"STOP TOO TIGHT (this time): stopped out, then price ran {after_mfe:.2f}R in the trade's direction and reached T1 "
                     f"({r_t1:.2f}R). The worst move against before that was {mae_day:.2f}R: a stop about {mae_day + 0.1:.2f}R away would have held.")
        else:
            F.append(f"Stop did its job: after the stop price only went {after_mfe:.2f}R the trade's way; the idea was wrong, not the stop.")
    else:
        if mae_held < 0.35 and res > 0:
            F.append(f"The stop could have been tighter: price only went {mae_held:.2f}R against before the exit (a {mae_held + 0.1:.2f}R stop "
                     f"would have made this about {res / max(mae_held + 0.1, 0.2):.1f}R).")
    if res < 0 and "stop" not in reason and len(later):  # closed by hand at a loss before the stop: was the cut right?
        after_fav, after_adv = fav(later), adv(later)
        if after_adv >= 1.0:
            F.append(f"GOOD CUT: closed at {res:+.2f}R; price later went on to the stop ({after_adv:.2f}R against), so cutting early saved "
                     f"about {1 + res:.2f}R.")
        elif after_fav >= r_t1:
            F.append(f"CUT TOO SOON (this time): closed at {res:+.2f}R, then price reached T1 ({r_t1:.2f}R) without hitting the stop.")
        else:
            F.append(f"Closed at {res:+.2f}R; afterwards price neither hit the stop nor reached T1 (best {after_fav:.2f}R): no clear signal.")
    left = mfe_day - max(res, 0)
    if res > 0 and left >= 0.5:
        F.append(f"EXITED EARLY (this time): price kept going to {mfe_day:.2f}R; {left:.2f}R was left after the exit"
                 + (f" (T2 is {r_t2:.2f}R)" if r_t2 else "") + ".")
    elif res > 0 and mfe_day - res < 0.25:
        F.append("Exit was close to the best price of the session.")
    if res <= 0 and mfe_held >= r_t1 * 0.8 and "stop" in reason:
        F.append(f"GAVE BACK A WINNER: price reached {mfe_held:.2f}R (T1 is {r_t1:.2f}R) before turning to the stop: moving the stop to "
                 "entry, or taking part at that point, would have saved it.")
    if res > 0 and mfe_held >= r_t1 and r_t2 and mfe_day < r_t2 and "tp1" in reason:
        F.append(f"T2 ({r_t2:.2f}R) was not reached (best {mfe_day:.2f}R): taking everything at T1 would have paid more this time.")
    if "time" in reason and mfe_held >= r_t1 * 0.9 and res < r_t1 * 0.5:
        F.append(f"Price got to {mfe_held:.2f}R during the trade but it ended at {res:+.2f}R at the time exit: a target nearer the peak "
                 "would have banked it.")
    return out


def _db():
    from .book.live_scan import _db as d
    c = d()
    if c is not None:
        with c:
            c.execute("CREATE TABLE IF NOT EXISTS trade_review (plan_id BIGINT PRIMARY KEY, built_utc BIGINT, body TEXT)")
        c = d()
    return c


def review_all(journal=None, log=print) -> list:
    """Review every settled alert trade and every trade the user logged that has no review yet. Returns all reviews."""
    from .journal import Journal
    from .journal.explain import is_mine
    j = journal or Journal()
    c = _db()
    have = {}
    if c is not None:
        with c:
            for r in c.execute("SELECT plan_id, body FROM trade_review").fetchall():
                pid, body = (r["plan_id"], r["body"]) if isinstance(r, dict) else (r[0], r[1])
                have[int(pid)] = json.loads(body)
    plans = [p for p in j.plans("status = 'settled' AND (source = ? OR source IN ('manual', 'import'))", (SOURCE,), limit=5000, light=True)
             if p["source"] == SOURCE or is_mine(p)]
    cache = {}
    new = 0
    for p in plans:
        if p["id"] in have:
            continue
        key = (p["price_feed"], float(p.get("price_shift") or 0.0))
        if key not in cache:
            try:
                cache[key] = _bars(*key)
            except Exception:
                cache[key] = None
        if cache[key] is None:
            continue
        rv = review(p, cache[key])
        if rv is None:
            continue
        have[p["id"]] = rv
        new += 1
        w = _db()  # a fresh connection per write: the journal's connection closes when its block ends
        if w is not None:
            with w:
                w.execute("INSERT INTO trade_review (plan_id, built_utc, body) VALUES (?, ?, ?) ON CONFLICT (plan_id) DO NOTHING",
                          (p["id"], int(time.time()), json.dumps(rv, default=str)))
    if new:
        log(f"trade reviews: {new} new")
    return list(have.values())


# ---------------------------------------------------------------- findings and the playbook
def _strategy(setup: str) -> str:
    return str(setup).replace("alert.", "").replace("engine.", "").replace("live.", "")


def findings(reviews: list) -> dict:
    """Per strategy (alerts and the user's trades pooled, also split): the pattern in the reviews. A finding is a hypothesis to test."""
    by: dict = {}
    for rv in reviews:
        by.setdefault(_strategy(rv["setup"]), []).append(rv)
    out = {}
    for k, rs in by.items():
        filled = [r for r in rs if r.get("mfe_day_r") is not None]
        res = [float(r["result_r"]) for r in filled if r.get("result_r") is not None]
        d = {"reviewed": len(rs), "filled": len(filled), "won": sum(x > 0 for x in res), "avg_r": round(float(np.mean(res)), 3) if res else None,
             "alerts": sum(r["source"] == SOURCE for r in rs), "yours": sum(r["source"] != SOURCE for r in rs), "suggestions": []}
        if len(filled) >= 5:
            tight = [r for r in filled if any(f.startswith("STOP TOO TIGHT") for f in r["findings"])]
            early = [r for r in filled if any(f.startswith("EXITED EARLY") for f in r["findings"])]
            gave = [r for r in filled if any(f.startswith("GAVE BACK") for f in r["findings"])]
            win_mae = [r["mae_held_r"] for r in filled if (r.get("result_r") or 0) > 0]
            run = [r["mfe_day_r"] for r in filled]
            if len(tight) / len(filled) >= 0.3:
                d["suggestions"].append(f"{len(tight)} of {len(filled)} were stopped out and then reached T1: test a wider stop "
                                        f"(winners went at most {np.percentile(win_mae, 80) if win_mae else 0:.2f}R against, 80th percentile).")
            if len(early) / len(filled) >= 0.3:
                d["suggestions"].append(f"{len(early)} of {len(filled)} left 0.5R+ after the exit: test a later target or a trailing stop "
                                        f"(median best move {np.median(run):.2f}R).")
            if len(gave) / len(filled) >= 0.2:
                d["suggestions"].append(f"{len(gave)} of {len(filled)} reached near T1 then hit the stop: test moving the stop to entry at 0.8R.")
            if win_mae and np.percentile(win_mae, 80) < 0.5:
                d["suggestions"].append(f"Winners rarely went far against (80% within {np.percentile(win_mae, 80):.2f}R): test a tighter stop.")
        d["note"] = ("Under 5 reviewed trades: no pattern yet." if len(filled) < 5 else
                     "Each suggestion is a hypothesis: it becomes a new strategy version only after it is registered and tested.")
        out[k] = d
    return out


def playbook(reviews: list, yours: dict | None = None) -> dict:
    fd = findings(reviews)
    rules = {
        "level_break_retest_reentry": "A 15m close beyond the prior-day high/low, then the first retest that holds: enter in the break's direction.",
        "X1501": "Key level (prior-day or first 30 minutes' high/low) breaks on a 15m close, price retests it and closes back on the break side: "
                 "enter next bar, stop beyond the retest, half at 1R, rest at 2R.",
        "range_reversion_reentry": "In a range, fade the edge again after a first reversion.",
        "vwap_reclaim": "A 15m close back through VWAP on above-average volume: enter in that direction.",
        "S43": "ICT optimal trade entry: after a sweep and a break of structure, a limit at the 70.5% retracement.",
        "S25": "ICT sweep + break of structure + inverse FVG: a limit at the IFVG.",
        "S26": "ICT sweep + break of structure + order block: a limit at the order block.",
    }
    strategies = []
    for k, d in sorted(fd.items(), key=lambda kv: -(kv[1]["reviewed"])):
        strategies.append({"strategy": k, "rule": rules.get(k, "see docs/STRATEGIES.md / docs/SETUPS.md"), **d})
    lessons = []
    if yours:
        from .setuplist import lessons as L
        lessons = L(yours)
    return {"built": str(pd.Timestamp.now(tz="Europe/London"))[:16], "strategies": strategies, "lessons": lessons,
            "reviews": sorted(reviews, key=lambda r: -int(r["id"]))[:40],
            "note": "Virtual alert trades and your own trades, reviewed after they close. Hindsight shows what would have worked on one trade; "
                    "only a pattern over many trades, registered and tested, becomes a rule."}


def save_playbook(pb: dict) -> None:
    from .book.live_scan import _db as d
    c = d()
    if c is None:
        return
    with c:
        c.execute("INSERT INTO live_scan (id, built_utc, body) VALUES (?, ?, ?) ON CONFLICT (id) DO UPDATE SET built_utc = EXCLUDED.built_utc, "
                  "body = EXCLUDED.body", ("playbook", int(time.time()), json.dumps(pb, default=str)))


def load_playbook() -> dict | None:
    from .book.live_scan import _db as d
    try:
        c = d()
        if c is None:
            return None
        with c:
            rows = c.execute("SELECT body FROM live_scan WHERE id = ?", ("playbook",)).fetchall()
        if not rows:
            return None
        r = rows[0]
        return json.loads(r["body"] if isinstance(r, dict) else r[0])
    except Exception:
        return None


def email(pb: dict, today_only: bool = True) -> dict | None:
    from .notify.layout import E, page, section
    day = pd.Timestamp.now(tz="UTC").normalize()
    revs = [r for r in pb["reviews"] if True]
    if today_only:
        revs = revs[:15]
    if not revs and not pb["strategies"]:
        return None
    secs = []
    for r in revs:
        head = f"{r['side'].upper()} {r['market']} · {_strategy(r['setup'])} · {'virtual alert' if r['source'] == SOURCE else 'your trade'}"
        res = f"{r['result_r']:+.2f}R" if r.get("result_r") is not None else "not filled"
        secs.append(section(head, [f"<b>Result</b>: {E(res)} ({E(str(r.get('exit_reason')))})"]
                            + ([f"<b>Best move in the trade's direction that session</b>: {r['mfe_day_r']:+.2f}R; worst against: {r['mae_day_r']:.2f}R"]
                               if r.get("mfe_day_r") is not None else [])
                            + [E(f) for f in r["findings"]]))
    strat = [f"<b>{E(s['strategy'])}</b>: {s['reviewed']} reviewed ({s['alerts']} virtual, {s['yours']} yours), won {s['won']}, "
             f"average {s['avg_r'] if s['avg_r'] is not None else '–'}R. " + (E(" ".join(s["suggestions"])) if s["suggestions"] else E(s["note"]))
             for s in pb["strategies"]]
    html_ = page("Trade review", [f"{len(revs)} closed trade{'s' if len(revs) != 1 else ''} reviewed (virtual alerts and yours).",
                                  "What to change is decided by patterns over many trades, not one."] + [E(x) for x in pb.get("lessons") or []],
                 [section("Strategies we're using: findings so far", strat)] + secs,
                 ["R", "after_costs", "virtual", "closed", "too_few"])
    return {"subject": f"Trade review: {len(revs)} trades, findings per strategy", "html": html_, "images": []}


def daily(log=print) -> None:
    """Called by the 15-minute job: settle alert trades, review new closes, rebuild the playbook; after 21:15 UTC e-mail the day's review once."""
    from .setuplist import your_record
    settle(log=log)
    revs = review_all(log=log)
    pb = playbook(revs, your_record())
    save_playbook(pb)
    now = pd.Timestamp.now(tz="UTC")
    if now.dayofweek < 5 and (now.hour, now.minute) >= (21, 15):
        from .notify.etf_monthly import mark, was_sent
        key = f"review:{now.date()}"
        if not was_sent(key):
            m = email(pb)
            if m:
                from .notify import emails
                emails.send(m)
                mark(key)
                log("trade review e-mailed")

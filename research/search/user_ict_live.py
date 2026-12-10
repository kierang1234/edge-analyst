"""Live alerts for the user's ICT model (user's call, 10 Dec 2026: "Yes, add the live ICT alerts").

Every 15 minutes in the New York session (quantscreen.book.live_scan.every_15): the cells of the live virtual test
(research/forward_user_ict*.json) on QQQ SPY GLD USO, with the same orders() on Yahoo's completed 5m / 1h / daily bars as the nightly
test (user_ict_forward.fill_ctx). Today's setups go to the online journal (live_scan id 'ict_live') for the Scan page, and a NEW one
(signal bar closed within the last 25 minutes) is pushed once (tag dedupe). The same signal in several cells (limit / market entry)
is one alert listing each version. Not proven: every alert says so. Paper only; the nightly test keeps the record.

python -m research.search.user_ict_live [--dry-run]"""
from __future__ import annotations

import argparse
import json
import time

import pandas as pd

from research.search import user_ict_forward as F

FRESH_MIN = 25
NAMES = {"QQQ": ("US100", "^NDX"), "SPY": ("US500", "^GSPC"), "GLD": ("Gold", "GC=F"), "USO": ("Oil (WTI)", "CL=F")}
NOTE = ("Your ICT model, coded from your written rules. NOT proven: in 2016-2023 it set up about 1-3 times a year a market; the market-entry "
        "version's +0.22R over 62 trades failed on unseen markets (-0.30R over 66). Paper / demo only. Levels are the ETF's; CFD levels are "
        "scaled by today's ratio (approximate). Yahoo bars, completed 5m bars only.")


def market_setups(sym: str, frames: tuple, day) -> list:
    """Today's orders for every live-test cell on one market, with their state so far."""
    from research.harness import sim as SIM
    from research.rulebook.ctx import Ctx
    from research.search import user_ict as U
    m5, h1, daily = frames
    ctx = Ctx(sym, "5m", df=m5)
    F.fill_ctx(ctx, h1, daily)
    ctx.df["atr_bar"] = ctx.a
    fomc = {pd.Timestamp(x) for x in pd.read_csv(F.ROOT / "research" / "lab" / "fomc_dates.csv")["decision_date"]}
    aux = U.aux_readings(ctx.df, F.pad_daily(daily, ctx.date), fomc, U._skip_days(sym, ctx.date))
    out = []
    for cell in F.PRE["cells"]:
        for od in U.orders(ctx, aux, F.variant(cell), start=pd.Timestamp(day), end=pd.Timestamp(day) + pd.Timedelta(days=1)):
            rows = SIM.run(ctx.df, [od], sym, delay=0, atr_col="atr_bar")
            px = float(ctx.c[od["i"]]) if od["type"] == "market" else od["entry"]
            risk = abs(px - od["stop"])
            st = ("waiting for the limit" if od["valid_until"] >= len(ctx.df) - 1 else "not filled (cancelled)") if not rows else (
                "open" if rows[0]["exit_reason"] == "end_of_data" else f"closed: {rows[0]['exit_reason']}")
            if od["type"] == "market" and not rows:
                st = "enter at the next 5m open"
            t0 = ctx.df.index[od["i"]]
            out.append({"cell": cell["id"], "name": cell["name"], "market": sym, "side": "LONG" if od["side"] > 0 else "SHORT",
                        "entry_type": "market on the break" if od["type"] == "market" else "limit at the FVG",
                        "entry": round(float(rows[0]["fill"]) if rows else px, 4), "stop": round(od["stop"], 4),
                        "t1": round(od["target_prices"][0][0], 4), "t2": round(od["target_prices"][1][0], 4),
                        "risk": round(risk, 4), "signal_utc": int((t0 + pd.Timedelta(minutes=5)).timestamp()),
                        "signal_uk": str((t0 + pd.Timedelta(minutes=5)).tz_convert("Europe/London"))[11:16],
                        "sweep": od["meta"]["sweep"], "zone": od["meta"]["zone"], "status": st})
    return out


def scan(frames: dict | None = None, now: pd.Timestamp | None = None, log=print) -> dict:
    now = now or pd.Timestamp.now(tz="UTC")
    day = now.tz_convert("America/New_York").normalize().tz_localize(None)
    rows, errors = [], []
    for sym in F.PRE["markets"]:
        try:
            fr = (frames or {}).get(sym) or F.yahoo(sym)
            found = market_setups(sym, fr, day)
            if found and (frames is None):
                from quantscreen.book.live_scan import MARKETS, _ratio
                MARKETS.setdefault(sym, NAMES[sym])
                r = _ratio(sym, float(fr[0]["Close"].iloc[-1]))
                for f in found:
                    f["cfd_levels"] = {k: round(f[k] * r, 2) for k in ("entry", "stop", "t1", "t2")} if r else None
            rows += [{**f, "cfd": NAMES[sym][0]} for f in found]
        except Exception as e:
            errors.append(f"{sym}: {type(e).__name__}: {str(e)[:60]}")
    log(f"ICT live: {len(rows)} setups today" + (f"; errors {errors}" if errors else ""))
    return {"built": str(now.tz_convert("Europe/London"))[:16], "setups": rows, "errors": errors, "note": NOTE,
            "markets": {s: NAMES[s][0] for s in F.PRE["markets"]}, "cells": [c["id"] for c in F.PRE["cells"]]}


def alerts(out: dict, now: pd.Timestamp | None = None) -> list:
    """New setups grouped by (market, side, signal bar): one alert each, every version listed."""
    now = now or pd.Timestamp.now(tz="UTC")
    fresh = [s for s in out["setups"] if now.timestamp() - s["signal_utc"] <= FRESH_MIN * 60]
    groups: dict = {}
    for s in fresh:
        groups.setdefault((s["market"], s["side"], s["signal_utc"]), []).append(s)
    msgs = []
    for (sym, side, t), ss in sorted(groups.items(), key=lambda x: x[0][2]):
        a = ss[0]
        c = a.get("cfd_levels")
        lv = (f"{a['cfd']} CFD approx: stop {c['stop']:,.2f} · T1 {c['t1']:,.2f} · T2 {c['t2']:,.2f}. " if c else "") + \
             f"{sym}: stop {a['stop']:.2f} · T1 (2R) {a['t1']:.2f} · T2 {a['t2']:.2f}."
        ver = "; ".join(f"{s['cell']} ({s['entry_type']} {s['entry']:.2f}: {s['status']})" for s in ss)
        msgs.append({"tag": f"uict:{sym}:{side}:{t}", "title": f"{a['cfd']} {side} · your ICT model (not proven)",
                     "body": f"Swept {a['sweep']}, MSS + {a['zone'].upper()} at {a['signal_uk']} UK. {lv} Versions: {ver}. Paper only."})
    return msgs


def save(out: dict, log=print) -> bool:
    from quantscreen.book.live_scan import _db
    try:
        c = _db()
        if c is None:
            return False
        with c:
            c.execute("INSERT INTO live_scan (id, built_utc, body) VALUES (?, ?, ?) ON CONFLICT (id) DO UPDATE SET built_utc = EXCLUDED.built_utc, "
                      "body = EXCLUDED.body", ("ict_live", int(time.time()), json.dumps(out, default=str)))
        return True
    except Exception as e:
        log(f"ICT live not saved: {type(e).__name__}")
        return False


def load() -> dict:
    from quantscreen.book.live_scan import _db
    try:
        c = _db()
        if c is not None:
            with c:
                rows = c.execute("SELECT built_utc, body FROM live_scan WHERE id = ?", ("ict_live",)).fetchall()
            if rows:
                r = rows[0]
                built, body = (r["built_utc"], r["body"]) if isinstance(r, dict) else (r[0], r[1])
                return {**json.loads(body), "saved_age_min": round((time.time() - int(built)) / 60)}
    except Exception:
        pass
    return {"setups": [], "note": NOTE, "built": None, "unavailable": True}


def in_session(now: pd.Timestamp) -> bool:
    ny = now.tz_convert("America/New_York")
    return ny.dayofweek < 5 and 9 * 60 + 35 <= ny.hour * 60 + ny.minute <= 15 * 60 + 45


def run(now: pd.Timestamp | None = None, push: bool = True, log=print) -> dict:
    now = now or pd.Timestamp.now(tz="UTC")
    if not in_session(now):
        return {"skipped": "outside the New York session"}
    out = scan(now=now, log=log)
    save(out, log=log)
    sent = 0
    if push:
        from quantscreen.notify.push import send_push
        for m in alerts(out, now):
            r = send_push(m["title"], m["body"], url="/?m=trade#scan", tag=m["tag"], log=log)
            sent += int(bool(r.get("sent")))
    return {"setups": len(out["setups"]), "pushed": sent}


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true", help="scan and print; no save, no push, any time of day")
    a = ap.parse_args()
    if a.dry_run:
        o = scan()
        print(json.dumps(o["setups"], indent=1, default=str)[:3000])
        for m in alerts(o, pd.Timestamp.now(tz="UTC") + pd.Timedelta(days=0)):
            print(m)
    else:
        print(run())

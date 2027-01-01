"""Live profitability tracker (user's request, 30 Nov 2026): every promising strategy's virtual record in one table, next to its backtest.

python -m research.tracker -> backtests/research/live_tracker.json. Reads the nightly virtual-trade files; nothing is re-simulated here.
For each strategy: closed trades, win rate, average and total R, € result at 0.5% risk on a €10,000 account, max drawdown, current losing
run, last 20, a day-blocked 95% interval (10+ trades), and how it compares with its backtest. Under 30 closed trades: too few to judge.
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RES = ROOT / "backtests" / "research"
OUT = RES / "live_tracker.json"
ACCOUNT, RISK = 10_000.0, 0.5

# (id, name, tier, hold, source file, strategy key(s) in it, backtest avg R, backtest trades, evidence)
TRACKED = [
    ("B3", "Index momentum rotation", 1, "months", "best_forward.json", ["B3"], 0.356, 286, "unseen-data +0.36R; steady since 2010"),
    ("E20", "Index dip-buy", 1, "1-5 days", "forward.json", ["E20"], 0.068, 548, "walk-forward +0.068R; international +0.030R"),
    ("N3", "Turnaround Tuesday", 1, "1 day", "best_forward.json", ["N3"], 0.064, 502, "walk-forward +0.064R; international +0.025R"),
    ("E24", "Turn of the month", 2, "~4 days", "calendar_forward.json", ["E24"], 0.078, 6012, "international +0.078R; faded since 2010"),
    ("TREND", "Monthly index trend", 2, "months", "calendar_forward.json", ["TREND"], 0.928, 407, "international +0.93R; faded since 2010"),
    ("N4", "Halloween (Nov-Apr)", 2, "6 months", "best_forward.json", ["N4"], 0.658, 493, "international +0.66R; faded since 2010"),
    ("C2", "52-week-high momentum", 2, "weeks", "more_forward.json", ["C2"], 0.063, 2202, "international +0.063R; faded since 2010"),
    ("E22", "Weekly trend, daily pullback", 3, "≤5 days", "forward.json", ["E22"], 0.089, 558, "walk-forward +0.089R (interval touches 0)"),
    ("E21a", "Daily trend, ≤5 days", 3, "≤5 days", "forward.json", ["E21a"], 0.006, 1224, "walk-forward +0.006R"),
    ("E48", "Month-end rebalancing", 3, "3 days", "forward.json", ["E48"], 0.051, 152, "walk-forward +0.051R"),
    ("C3", "Sector rotation (Invest shares)", 3, "months", "more_forward.json", ["C3"], 0.200, 273, "+0.20R as shares"),
    ("NBM", "Noise-boundary momentum (US100)", 3, "intraday", None, [], 0.204, 648, "QQQ only +0.20R"),
    ("B2", "Options-expiry week", 3, "1 week", "more_forward.json", ["B2"], 0.022, 6007, "+0.02 to +0.05R"),
    ("B1", "Pre-holiday (2 days)", 3, "2 days", "more_forward.json", ["B1"], 0.016, 1066, "+0.016R since 1993"),
    ("H1", "U17 + SMT confirmation (your rulebook)", 3, "intraday", "my_forward.json", ["H1"], 0.005, 3405, "+0.005R (break-even)"),
    ("S1-S4", "Stock strategies S1-S4 (book)", 3, "days", "signals.json", ["S1", "S2", "S3", "S4"], 0.03, 146462,
     "walk-forward on stocks: S1 117,513 trades +0.028R, S2 25,574 +0.032R, S3 1,102 +0.056R, S4 2,273 +0.091R (today's members: survivorship)"),
]


def _trades(source: str, keys: list) -> pd.DataFrame:
    if source == "signals.json":
        f = ROOT / "backtests" / "book" / "signals.json"
        rows = (json.loads(f.read_text()).get("scoreboard") or {}).get("virtual_trades") or [] if f.exists() else []
    else:
        f = RES / source
        rows = json.loads(f.read_text()).get("virtual_trades") or [] if f.exists() else []
    t = pd.DataFrame(rows)
    if t.empty:
        return t
    t = t[t["strategy"].isin(keys)]
    if source == "forward.json":  # research forward cells on the index proxies only (E-cells there are frozen variants)
        t = t[t.get("prefix", "res") == "res"] if "prefix" in t else t
    return t.sort_values("exit_time")


def lo_ok(out: dict) -> bool:
    return bool(out.get("ci95")) and out["ci95"][0] is not None and out["ci95"][0] > 0


def stats(t: pd.DataFrame, bt_avg: float) -> dict:
    if t.empty:
        return {"closed": 0, "status": "TESTING", "note": "no closed virtual trades yet"}
    r = t["net_r"].to_numpy(float)
    n = len(r)
    eq = np.cumsum(r)
    run = 0
    for x in r[::-1]:
        if x > 0:
            break
        run += 1
    out = {"closed": n, "win_pct": round(float((r > 0).mean() * 100), 1), "avg_r": round(float(r.mean()), 4), "total_r": round(float(r.sum()), 3),
           "eur": round(float(r.sum() * ACCOUNT * RISK / 100), 2), "max_dd_r": round(float((np.maximum.accumulate(np.r_[0, eq]) - np.r_[0, eq]).max()), 3),
           "losing_run_now": run, "last20_avg_r": round(float(r[-20:].mean()), 4), "first": str(t["exit_time"].iloc[0])[:10], "last": str(t["exit_time"].iloc[-1])[:10]}
    if n >= 10:
        from research.harness.protocol import day_ci
        days = pd.to_datetime(t["signal_time"], utc=True).dt.date.to_numpy()
        lo, hi = day_ci(r, days)
        out["ci95"] = [round(lo, 4), round(hi, 4)]
    sd = float(r.std(ddof=1)) if n > 1 else 1.0
    band = 1.645 * max(sd, 0.5) / np.sqrt(n)
    out["vs_backtest"] = "better" if r.mean() > bt_avg + band else "worse" if r.mean() < bt_avg - band else "in line"
    if n < 30:
        out["status"], out["note"] = "TESTING", f"{n} closed: too few to judge (30 needed)"
    elif r[-30:].mean() < 0 and out["vs_backtest"] == "worse":
        out["status"], out["note"] = "AVOID", "the last 30 are below 0 and worse than the backtest"
    elif r.mean() > 0 and out["vs_backtest"] in ("in line", "better"):
        out["status"], out["note"] = "ON TRACK, NOT PROVEN", ("30+ trades, positive and in line with the backtest" + ("" if lo_ok(out) else "; its 95% range still includes 0, so it could be luck"))
    else:
        out["status"], out["note"] = "TESTING", "30+ closed, not yet conclusive"
    if n >= 100:
        out["note"] += "; 100 reached: judge once"
    return out


def run(log=print) -> dict:
    rows = []
    for sid, name, tier, hold, src, keys, bt_avg, bt_n, ev in TRACKED:
        if src is None:  # noise-boundary: counted in backtests/edge/papers.json by the weekly engine run
            f = ROOT / "backtests" / "edge" / "papers.json"
            fw = (json.loads(f.read_text()).get("forward") or {}) if f.exists() else {}
            s = {"closed": int(fw.get("n") or 0), "status": "TESTING", "note": f"forward test since {fw.get('start')} (weekly engine run); trade list in FORWARD.md"}
        else:
            s = stats(_trades(src, keys), bt_avg)
        rows.append({"id": sid, "name": name, "tier": tier, "hold": hold, "backtest_avg_r": bt_avg, "backtest_trades": bt_n, "evidence": ev, **s})
    all_closed = sum(r["closed"] for r in rows)
    tot = sum((r.get("total_r") or 0) for r in rows if r["tier"] == 1)
    out = {"built": str(pd.Timestamp.now(tz="UTC"))[:16], "account_eur": ACCOUNT, "risk_pct": RISK, "rows": rows,
           "summary": {"closed_trades": all_closed, "tier1_total_r": round(tot, 3), "tier1_eur": round(tot * ACCOUNT * RISK / 100, 2)},
           "note": "Virtual trades only, from 30 Nov / 1 Dec 2026. € figures at 0.5% risk a trade on a €10,000 account. Under 30 closed trades a "
                   "strategy is too few to judge; each is judged once at 100. Evidence, not advice."}
    OUT.write_text(json.dumps(out, indent=1, default=str))
    log(f"tracker: {all_closed} closed virtual trades across {len(rows)} strategies")
    return out


if __name__ == "__main__":
    run()

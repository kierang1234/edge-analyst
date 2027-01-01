"""The one judgement of a forward hypothesis, at its pre-registered trigger (validation/criteria.json). Made once, then frozen in
backtests/forward_judged.json: later runs show it and never work it out again.

Counted: the first 100 trades to close, plus any others that closed at the same time as the 100th. The cheap rules come first:
average net R above 0, its day-blocked 95% interval above 0, and still above 0 with every cost doubled. Failing one of the last two means
Approved is out of reach ("Watch" at best); an average at or below 0 is "Rejected". Passing all three is NOT an approval: the
deflated Sharpe, overfitting and drawdown checks still have to be done, and the status stays the user's decision."""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

from .stats import cluster_bootstrap_ci

JUDGED = Path(__file__).resolve().parents[2] / "backtests" / "forward_judged.json"


def judge(t: pd.DataFrame, trigger: int) -> dict | None:
    """t: closed trades with signal_time, exit_time, net_r, gross_r. None before the trigger."""
    if len(t) < trigger:
        return None
    t = t.assign(signal_time=pd.to_datetime(t["signal_time"], utc=True), exit_time=pd.to_datetime(t["exit_time"], utc=True)).sort_values("exit_time", kind="stable")
    last = t["exit_time"].iloc[trigger - 1]
    t = t[t["exit_time"] <= last]
    r, gross = t["net_r"].to_numpy(float), t["gross_r"].to_numpy(float)
    days = t["signal_time"].dt.strftime("%Y-%m-%d").to_numpy()
    lo, hi = cluster_bootstrap_ci(r, days)
    avg, doubled = float(r.mean()), float((2 * r - gross).mean())
    verdict = "Rejected" if avg <= 0 else "Passed the first checks" if lo > 0 and doubled > 0 else "Watch"
    num = lambda x: None if not np.isfinite(x) else round(float(x), 4)
    return {"verdict": verdict, "trades": len(r), "signal_days": int(len(set(days))), "from": str(t["signal_time"].min().date()), "to": str(last.date()),
            "won_pct": round(float((r > 0).mean()) * 100, 1), "avg_r": num(avg), "gross_avg_r": num(gross.mean()), "ci95": [num(lo), num(hi)],
            "avg_r_costs_doubled": num(doubled), "judged": str(pd.Timestamp.now(tz="UTC"))[:16],
            "note": "out-of-sample (forward), virtual trades, estimated costs; stops close sooner than winners, so the first 100 to close lean towards losers"}


def apply(rows: list, path: Path = JUDGED) -> list:
    """Attach each row's judgement: the frozen one if it was ever made, else made now if it has reached its trigger."""
    done = json.loads(path.read_text()) if path.exists() else {}
    before = len(done)
    for r in rows:
        t = r.pop("trades", None)
        if r["id"] not in done and t is not None and r["unit"] == "trades":
            j = judge(t, r["progress"]["trigger"])
            if j:
                done[r["id"]] = j
        r["judged"] = done.get(r["id"])
    if len(done) > before:
        path.write_text(json.dumps(done, indent=1) + "\n")
    return rows

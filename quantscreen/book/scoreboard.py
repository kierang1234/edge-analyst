"""Scoreboard (user's request, 23 Nov 2026): every strategy is virtually traded from its start date and kept or dropped by the rules
fixed in validation/forward_all.json before any forward data:

  TESTING   under 30 closed trades (too few to judge)
  DROPPED   from the 30th closed trade on, checked after each one: the average net R of all its forward trades so far is below 0
            (sticky: once dropped it stays dropped), or it failed its one judgement at 100 trades
  STILL IN  30-99 trades and never dropped
  KEPT      passed its one judgement at 100 trades (forward.judge)

Numbers before 100 trades are progress, not evidence: the page says so. The live scanner stops showing a strategy once it is DROPPED."""
from __future__ import annotations

import numpy as np
import pandas as pd

MIN_JUDGE, TRIGGER = 30, 100
ORDER = {"KEPT": 0, "STILL IN": 1, "TESTING": 2, "DROPPED": 3}


def score(t: pd.DataFrame, verdict: dict | None = None) -> dict:
    """t: a cell's closed forward trades (net_r, exit_time). The status under the fixed rules."""
    if t is None or not len(t):
        return {"status": "TESTING", "trades": 0, "total_r": 0.0, "avg_r_so_far": None, "dropped_at": None}
    t = t.assign(_x=pd.to_datetime(t["exit_time"], utc=True)).sort_values("_x")
    r = t["net_r"].to_numpy(float)
    mean = np.cumsum(r) / np.arange(1, len(r) + 1)
    bad = np.where((np.arange(1, len(r) + 1) >= MIN_JUDGE) & (mean < 0))[0]
    dropped = None
    if len(bad):
        k = int(bad[0])
        dropped = {"trade": k + 1, "date": str(t["_x"].iloc[k])[:10], "avg_r": round(float(mean[k]), 3), "why": "average below 0 after 30+ trades"}
    n = len(r)
    if dropped:
        st = "DROPPED"
    elif verdict is not None:
        st = "KEPT" if verdict.get("pass") else "DROPPED"
        if st == "DROPPED":
            dropped = {"trade": TRIGGER, "date": str(t["_x"].iloc[min(TRIGGER, n) - 1])[:10], "avg_r": verdict.get("net_r"),
                       "why": "failed its one judgement at 100 trades"}
    else:
        st = "STILL IN" if n >= MIN_JUDGE else "TESTING"
    return {"status": st, "trades": n, "total_r": round(float(r.sum()), 2), "avg_r_so_far": round(float(r.mean()), 3),
            "won": int((r > 0).sum()), "dropped_at": dropped}


def build(fwd_all: dict | None, fwd_book: dict | None) -> dict:
    """One row per strategy x market group: every book cell, plus the forward_book cells that aren't book cells (X702, the ETF trend)."""
    rows = []
    for src, d in (("forward_all", fwd_all), ("forward_book", fwd_book)):
        for c in (d or {}).get("cells") or []:
            if src == "forward_book" and any(r["strategy"] == c["strategy"] and r["group"] == c["group"] for r in rows):
                continue
            sc = c.get("score") or ({"status": "ERROR"} if c.get("error") else score(None))
            rows.append({"strategy": c["strategy"], "name": c.get("name"), "group": c["group"], "timeframe": c.get("timeframe"),
                         "variant": c.get("variant"), "source": src, "error": c.get("error"), "signal_days": c.get("signal_days"),
                         "waiting": c.get("waiting"), "fair": c.get("fair"), **sc})
    rows.sort(key=lambda r: (ORDER.get(r["status"], 9), -(r.get("trades") or 0), r["strategy"]))
    counts = {k: sum(r["status"] == k for r in rows) for k in ORDER}
    return {"built": (fwd_all or fwd_book or {}).get("built"), "start": {"forward_all": (fwd_all or {}).get("forward_start"),
            "forward_book": (fwd_book or {}).get("forward_start")}, "counts": counts, "rows": rows,
            "rules": "Under 30 trades: TESTING. From 30 on, checked after every trade: average below 0R = DROPPED (stays dropped). "
                     "At 100 trades and 20 different signal days (amendment 2, 25 Nov 2026): judged once; pass = KEPT, fail = DROPPED. "
                     "Fixed in validation/forward_all.json before any forward data.",
            "fair_note": "Fair score: only signals old enough that all their trades have had time to finish. Stops close first and winners later, so "
                         "for strategies that hold for weeks the main score looks too bad early on. Information only: it changes no status.",
            "note": "Virtual trades only, simulated on Yahoo bars with Trading 212 costs. Before 100 trades the R figures are progress, "
                    "not evidence; under 30 they are too few to judge. A refined strategy is a new cell with its own count."}


def dropped_ids(sb: dict | None, group: str) -> set:
    return {r["strategy"] for r in (sb or {}).get("rows") or [] if r["group"] == group and r["status"] == "DROPPED"}

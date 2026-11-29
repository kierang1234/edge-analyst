"""E21a Daily trend / time-series momentum as a <=5-day trade (brief S21). Rules: research/registry.md."""
from __future__ import annotations

from itertools import product

import numpy as np

from ._daily import direction, last_of_week

META = {"id": "E21a", "name": "Daily trend, <=5-day trade", "brief": "S21", "tier": 1, "tf": "1d",
        "groups": ["indices", "commod_fut", "fx"], "max_days": 5}


def grid():
    return [{"id": f"{r}_{h}", "rule": r, "hold": h} for r, h in product(("sma200", "sma100", "mom252", "mom126"), ("week5", "daily1"))]


def signals(df, v, symbol):
    d = direction(df, v["rule"])
    when = last_of_week(df) if v["hold"] == "week5" else np.ones(len(df), bool)
    return [{"i": int(i), "side": int(d[i])} for i in np.flatnonzero(when & (d != 0))]


def stops_targets(df, sg, v):
    a = df["atr"].to_numpy(float)[sg["i"]]
    return None if not np.isfinite(a) else {"stop_dist": 2 * a, "targets": []}


def exits(df, sg, v):
    return {"exit_close_at": sg["i"] + (5 if v["hold"] == "week5" else 1)}

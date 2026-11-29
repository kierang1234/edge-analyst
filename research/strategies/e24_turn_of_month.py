"""E24 Turn of the month (brief S24). Rules: research/registry.md. Entry days are known from the calendar in advance."""
from __future__ import annotations

from itertools import product

import numpy as np

from research.harness.helpers import month_positions

from ._daily import complete_months

META = {"id": "E24", "name": "Turn of the month", "brief": "S24", "tier": 1, "tf": "1d", "groups": ["indices"], "max_days": 5}


def grid():
    return [{"id": f"{e}_{x}", "entry": e, "exit": x} for e, x in product(("last", "second_last"), ("day3", "day1", "same_day"))]


def signals(df, v, symbol):
    first, left = month_positions(df.index)
    ok = complete_months(df)
    want = 1 if v["entry"] == "last" else 2
    out = []
    for j in np.flatnonzero((left == want) & ok):
        if j < 1:
            continue
        if v["exit"] == "same_day":
            x = j
        else:
            k = want + (3 if v["exit"] == "day3" else 1) - 1
            x = j + k
            if x >= len(df) or first[x] != (3 if v["exit"] == "day3" else 1):
                continue
        out.append({"i": int(j - 1), "side": 1, "type": "at", "at": int(j), "_x": int(x)})
    return out


def stops_targets(df, sg, v):
    a = df["atr"].to_numpy(float)[sg["i"]]
    return None if not np.isfinite(a) else {"stop_dist": 3 * a, "targets": []}


def exits(df, sg, v):
    return {"exit_close_at": sg.pop("_x")}

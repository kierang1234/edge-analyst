"""E25L Post-gap drift, 10-day hold (brief S25's long-hold variant: must clear the stricter bar)."""
from __future__ import annotations

from itertools import product

import numpy as np

from ._gap import events

META = {"id": "E25L", "name": "Post-gap drift, 10-day hold", "brief": "S25", "tier": 1, "tf": "1d", "groups": ["stocks"], "max_days": 10,
        "caveat": "Stocks are today's Nasdaq-100 liquid members (survivorship bias). Costs: Trading 212 stock CFD with the nightly fee."}


def grid():
    return [{"id": f"g{int(g * 100)}_h10_{d}", "g": g, "dirs": d} for g, d in product((0.03, 0.05), ("both", "long"))]


def signals(df, v, symbol):
    return events(df, v["g"], v["dirs"])


def stops_targets(df, sg, v):
    a = df["atr"].to_numpy(float)[sg["i"]]
    return None if not np.isfinite(a) else {"stop_dist": 2 * a, "targets": []}


def exits(df, sg, v):
    return {"exit_close_at": sg["i"] + 10}

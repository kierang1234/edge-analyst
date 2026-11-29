"""E25 Post-gap drift on high volume, 2- and 5-day holds (brief S25; post-earnings-drift proxy, cause unlabelled)."""
from __future__ import annotations

from itertools import product

import numpy as np

from ._gap import events

META = {"id": "E25", "name": "Post-gap drift (high volume)", "brief": "S25", "tier": 1, "tf": "1d", "groups": ["stocks"], "max_days": 5,
        "caveat": "Stocks are today's Nasdaq-100 liquid members (survivorship bias: biased upward). Costs: Trading 212 stock CFD."}


def grid():
    return [{"id": f"g{int(g * 100)}_h{h}_{d}", "g": g, "hold": h, "dirs": d} for g, h, d in product((0.03, 0.05), (2, 5), ("both", "long"))]


def signals(df, v, symbol):
    return events(df, v["g"], v["dirs"])


def stops_targets(df, sg, v):
    a = df["atr"].to_numpy(float)[sg["i"]]
    return None if not np.isfinite(a) else {"stop_dist": 2 * a, "targets": []}


def exits(df, sg, v):
    return {"exit_close_at": sg["i"] + v["hold"]}

"""E29d Volatility squeeze on daily bars (brief S29): 3R target, max 5 days."""
from __future__ import annotations

from itertools import product

import numpy as np

from ._squeeze import releases

META = {"id": "E29d", "name": "Volatility squeeze (daily)", "brief": "S29", "tier": 2, "tf": "1d", "groups": ["indices", "commod_fut"],
        "max_days": 5}


def grid():
    return [{"id": f"s{s}_{t}", "stop": s, "trend": t} for s, t in product((2, 3), ("off", "on"))]


def signals(df, v, symbol):
    rel, side = releases(df, "atr")
    tr = np.sign((df["Close"] - df["sma200"]).to_numpy(float))
    return [{"i": int(i), "side": int(side[i])} for i in np.flatnonzero(rel)
            if side[i] != 0 and (v["trend"] == "off" or tr[i] == side[i])]


def stops_targets(df, sg, v):
    a = df["atr"].to_numpy(float)[sg["i"]]
    return None if not np.isfinite(a) else {"stop_dist": v["stop"] * a, "targets": [(3.0, 1.0)]}


def exits(df, sg, v):
    return {"exit_close_at": sg["i"] + 5}

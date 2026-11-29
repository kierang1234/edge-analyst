"""E21b Daily trend held while the rule holds (brief S21 long hold; must clear the stricter long-hold bar)."""
from __future__ import annotations

import numpy as np

from ._daily import direction

META = {"id": "E21b", "name": "Daily trend, long hold", "brief": "S21", "tier": 1, "tf": "1d",
        "groups": ["indices", "commod_fut", "fx"], "max_days": 260}


def grid():
    return [{"id": r, "rule": r} for r in ("sma200", "sma100", "mom252", "mom126")]


def signals(df, v, symbol):
    d = direction(df, v["rule"])
    turn = np.r_[False, (d[1:] != d[:-1]) & (d[1:] != 0)]
    return [{"i": int(i), "side": int(d[i]), "_d": d} for i in np.flatnonzero(turn)]


def stops_targets(df, sg, v):
    a = df["atr"].to_numpy(float)[sg["i"]]
    return None if not np.isfinite(a) else {"stop_dist": 5 * a, "targets": []}


def exits(df, sg, v):
    d, i = sg.pop("_d"), sg["i"]
    k = np.flatnonzero(d[i + 1:] != sg["side"])
    return {"exit_open_at": i + 1 + int(k[0]) + 1} if len(k) and i + 2 + int(k[0]) < len(df) else None

"""N2 Double seven (registry amendment 5)."""
from __future__ import annotations

import numpy as np

META = {"id": "N2", "name": "Double seven", "brief": "new", "tier": 2, "tf": "1d", "groups": ["indices", "commod_fut"], "max_days": 5}


def grid():
    return [{"id": f"s{s}", "stop": s} for s in (2.5, 3.5)]


def signals(df, v, symbol):
    c = df["Close"]
    low7 = c <= c.rolling(7).min()
    ok = (low7 & (c > df["sma200"])).to_numpy()
    return [{"i": int(i), "side": 1} for i in np.flatnonzero(ok)]


def stops_targets(df, sg, v):
    a = df["atr"].to_numpy(float)[sg["i"]]
    return None if not np.isfinite(a) else {"stop_dist": v["stop"] * a, "targets": []}


def exits(df, sg, v):
    i = sg["i"]
    c = df["Close"]
    hi7 = (c >= c.rolling(7).max()).to_numpy()
    k = np.flatnonzero(hi7[i + 1:i + 6])
    out = {"exit_close_at": i + 5}
    if len(k):
        out["exit_open_at"] = i + 1 + int(k[0]) + 1
    return out

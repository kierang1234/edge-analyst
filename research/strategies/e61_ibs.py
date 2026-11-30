"""N1 IBS mean reversion (registry amendment 5)."""
from __future__ import annotations

from itertools import product

import numpy as np

META = {"id": "N1", "name": "IBS mean reversion", "brief": "new", "tier": 2, "tf": "1d", "groups": ["indices", "commod_fut"], "max_days": 5}


def grid():
    return [{"id": f"t{t}_{x}", "t": t, "exit": x} for t, x in product((0.15, 0.25), ("ibs_high", "next_close"))]


def _ibs(df):
    h, l, c = (df[k].to_numpy(float) for k in ("High", "Low", "Close"))
    rng = h - l
    return np.where(rng > 0, (c - l) / np.where(rng > 0, rng, 1), 0.5)


def signals(df, v, symbol):
    ok = (_ibs(df) < v["t"]) & (df["Close"] > df["sma200"]).to_numpy()
    return [{"i": int(i), "side": 1} for i in np.flatnonzero(ok)]


def stops_targets(df, sg, v):
    a = df["atr"].to_numpy(float)[sg["i"]]
    return None if not np.isfinite(a) else {"stop_dist": 2.5 * a, "targets": []}


def exits(df, sg, v):
    i = sg["i"]
    if v["exit"] == "next_close":
        return {"exit_close_at": i + 1}
    ib = _ibs(df)
    k = np.flatnonzero(ib[i + 1:i + 6] > 0.75)
    out = {"exit_close_at": i + 5}
    if len(k):
        out["exit_open_at"] = i + 1 + int(k[0]) + 1
    return out

"""N5 VIX spike dip (registry amendment 5)."""
from __future__ import annotations

import numpy as np

from research.harness import data as D

META = {"id": "N5", "name": "VIX spike dip", "brief": "new", "tier": 2, "tf": "1d", "groups": ["indices"], "max_days": 5}


def grid():
    return [{"id": f"h{h}", "hold": h} for h in (3, 5)]


def signals(df, v, symbol):
    vx = D.daily("^VIX")["Close"]
    spike = (vx > 1.25 * vx.rolling(20).mean()).reindex(df.index).fillna(False).to_numpy()
    ok = spike & (df["Close"] > df["sma200"]).to_numpy()
    return [{"i": int(i), "side": 1} for i in np.flatnonzero(ok)]


def stops_targets(df, sg, v):
    a = df["atr"].to_numpy(float)[sg["i"]]
    return None if not np.isfinite(a) else {"stop_dist": 3 * a, "targets": []}


def exits(df, sg, v):
    return {"exit_close_at": sg["i"] + v["hold"]}

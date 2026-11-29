"""E20 Index dip-buy in an uptrend (brief S20). Rules: research/registry.md."""
from __future__ import annotations

from itertools import product

import numpy as np

META = {"id": "E20", "name": "Index dip-buy in an uptrend", "brief": "S20", "tier": 1, "tf": "1d", "groups": ["indices", "commod_fut"],
        "max_days": 5}


def grid():
    return [{"id": f"{t}_{s}_{x}", "trigger": t, "stop_atr": s, "exit": x}
            for t, s, x in product(("rsi2_10", "rsi2_5", "down3"), (2.5, 3.5), ("sma5", "pdh", "same_day"))]


def _trigger(df, t):
    c = df["Close"].to_numpy(float)
    if t == "rsi2_10":
        return df["rsi2"].to_numpy(float) < 10
    if t == "rsi2_5":
        return df["rsi2"].to_numpy(float) < 5
    d = np.r_[False, c[1:] < c[:-1]]
    return d & np.r_[False, d[:-1]] & np.r_[False, False, d[:-2]]


def signals(df, v, symbol):
    up = (df["Close"] > df["sma200"]).to_numpy()
    hit = _trigger(df, v["trigger"]) & up
    return [{"i": int(i), "side": 1} for i in np.flatnonzero(hit)]


def stops_targets(df, sg, v):
    a = df["atr"].to_numpy(float)[sg["i"]]
    return None if not np.isfinite(a) else {"stop_dist": v["stop_atr"] * a, "targets": []}


def exits(df, sg, v):
    i = sg["i"]
    if v["exit"] == "same_day":
        return {"exit_close_at": i + 1}
    c = df["Close"].to_numpy(float)
    ref = df["sma5"].to_numpy(float) if v["exit"] == "sma5" else np.r_[np.nan, df["High"].to_numpy(float)[:-1]]
    k = np.flatnonzero(c[i + 1:i + 6] > ref[i + 1:i + 6])
    out = {"exit_close_at": i + 5}
    if len(k):
        out["exit_open_at"] = i + 1 + int(k[0]) + 1  # seen on that close, sold at the next open
    return out

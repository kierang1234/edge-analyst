"""E28 NR7 breakout (brief S28). Rules: research/registry.md."""
from __future__ import annotations

from itertools import product

import numpy as np

META = {"id": "E28", "name": "NR7 breakout", "brief": "S28", "tier": 2, "tf": "1d", "groups": ["indices", "commod_fut", "fx"], "max_days": 5}
BIG = 1e18


def grid():
    return [{"id": f"{x}_{t}", "exit": x, "trend": t} for x, t in product(("same_day", "r2_5d"), ("any", "with200"))]


def signals(df, v, symbol):
    rng = (df["High"] - df["Low"]).to_numpy(float)
    nr7 = rng <= np.r_[np.full(6, -1.0), np.lib.stride_tricks.sliding_window_view(rng, 7).min(axis=1)]
    up = (df["Close"] > df["sma200"]).to_numpy()
    dn = (df["Close"] < df["sma200"]).to_numpy()
    out = []
    for i in np.flatnonzero(nr7):
        long_ok = v["trend"] == "any" or up[i]
        short_ok = v["trend"] == "any" or dn[i]
        if long_ok or short_ok:
            out.append({"i": int(i), "side": 0, "_l": long_ok, "_s": short_ok})
    return out


def stops_targets(df, sg, v):
    i = sg["i"]
    H, L = float(df["High"].iloc[i]), float(df["Low"].iloc[i])
    return {"type": "oco", "entry_long": H if sg.pop("_l") else BIG, "entry_short": L if sg.pop("_s") else -BIG,
            "stop_long": L, "stop_short": H, "valid_until": i + 1, "targets": [(2.0, 1.0)] if v["exit"] == "r2_5d" else []}


def exits(df, sg, v):
    return {"exit_close_at": sg["i"] + (1 if v["exit"] == "same_day" else 5)}

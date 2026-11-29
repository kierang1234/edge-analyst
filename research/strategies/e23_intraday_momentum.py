"""E23 Intraday momentum: first half hour -> last half hour (brief S23; Gao, Han, Li & Zhou 2018). Rules: research/registry.md."""
from __future__ import annotations

from itertools import product

import numpy as np
import pandas as pd

from research.harness.helpers import bar_at, trend_side

META = {"id": "E23", "name": "Intraday momentum, first to last half hour", "brief": "S23", "tier": 1, "tf": "15m",
        "groups": ["indices", "commod_etf"], "max_days": 0, "delay": 0,
        "caveat": "Entry at 15:30 ET is scheduled (no retail delay). The 16:00 exit is past the user's 15:45 time stop: the CFDs trade on, so it is allowed but labelled."}


def grid():
    return [{"id": f"k{k}_{x}_{t}", "k": k, "exit": x, "trend": t} for k, x, t in product((0.0, 0.5, 1.0), ("1545", "1600"), ("off", "on"))]


def signals(df, v, symbol):
    c = df["Close"].to_numpy(float)
    b10 = bar_at(df, 9 * 60 + 45)  # closes 10:00
    b1530 = bar_at(df, 15 * 60 + 30)
    first = np.r_[True, df["date"].to_numpy()[1:] != df["date"].to_numpy()[:-1]]
    days = np.flatnonzero(first)
    r1 = {}
    for d0 in days:
        i = b10[d0]
        if i < 0:
            continue
        pc = df["prev_close"].iloc[i]
        if np.isfinite(pc) and pc > 0:
            r1[i] = c[i] / pc - 1
    s = pd.Series(r1)
    sd = s.rolling(20, min_periods=20).std().shift(1)
    tr = trend_side(df)
    out = []
    for i, x in s.items():
        if not np.isfinite(sd.get(i, np.nan)) or abs(x) <= v["k"] * sd[i] or x == 0:
            continue
        side = int(np.sign(x))
        if v["trend"] == "on" and tr[i] != side:
            continue
        j = b1530[i]
        if j <= i:
            continue
        out.append({"i": int(i), "side": side, "type": "at", "at": int(j)})
    return out


def stops_targets(df, sg, v):
    a = df["atr_bar"].to_numpy(float)[sg["i"]]
    return None if not np.isfinite(a) else {"stop_dist": 3 * a, "targets": []}


def exits(df, sg, v):
    j = sg["at"]
    x = j if v["exit"] == "1545" else j + 1
    if x >= len(df) or df["date"].iloc[x] != df["date"].iloc[j]:
        return None
    return {"exit_close_at": x}

"""E29h Volatility squeeze on 4h bars (brief S29). Rules: research/registry.md.

Fill: the next 4h bar's open, no extra delay: a 4h bar ends at a fixed time (13:30 / 16:00 ET), so the next bar's open is the
first price after it (fills note in research/results REPORT). Exit: the close of the fill day's last 4h bar (16:00 ET).
"""
from __future__ import annotations

from itertools import product

import numpy as np
import pandas as pd

from research.harness import data as D

from ._squeeze import releases

META = {"id": "E29h", "name": "Volatility squeeze (4h)", "brief": "S29", "tier": 2, "tf": "4h", "groups": ["indices", "commod_etf"],
        "max_days": 0, "delay": 0, "caveat": "Exit at 16:00 ET, after the user's 15:45 time stop (CFDs trade on)."}


def grid():
    return [{"id": f"s{s}_{t}", "stop": s, "trend": t} for s, t in product((2, 3), ("off", "on"))]


def signals(df, v, symbol):
    rel, side = releases(df, "atr_bar")
    d = D.daily(symbol)
    tr = np.zeros(len(df))
    if not d.empty:
        x = np.sign(d["Close"] - d["sma200"]).shift(1)
        x.index = x.index.tz_localize(None) if x.index.tz is not None else x.index
        tr = x.reindex(pd.DatetimeIndex(df["date"])).fillna(0).to_numpy()
    out = []
    for i in np.flatnonzero(rel):
        s = int(side[i])
        if s == 0 or (v["trend"] == "on" and tr[i] != s):
            continue
        out.append({"i": int(i), "side": s})
    return out


def stops_targets(df, sg, v):
    a = df["atr_bar"].to_numpy(float)[sg["i"]]
    return None if not np.isfinite(a) else {"stop_dist": v["stop"] * a, "targets": []}


def exits(df, sg, v):
    j = sg["i"] + 1
    if j >= len(df):
        return None
    day = df["date"].to_numpy()
    k = j
    while k + 1 < len(df) and day[k + 1] == day[j]:
        k += 1
    return {"exit_close_at": int(k)}

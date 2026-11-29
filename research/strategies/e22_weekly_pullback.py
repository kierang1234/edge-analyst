"""E22 Weekly trend, daily pullback (brief S22). Rules: research/registry.md."""
from __future__ import annotations

from itertools import product

import numpy as np
import pandas as pd

META = {"id": "E22", "name": "Weekly trend, daily pullback", "brief": "S22", "tier": 1, "tf": "1d",
        "groups": ["indices", "commod_fut"], "max_days": 5}


def grid():
    return [{"id": f"{t}_{x}_{d}", "trigger": t, "exit": x, "dirs": d}
            for t, x, d in product(("ema20", "down3", "rsi3"), ("r2", "extreme5", "same_day"), ("long", "both"))]


def weekly_trend(df: pd.DataFrame) -> np.ndarray:
    w = df["Close"].resample("W-FRI").last().dropna()
    s10, s30 = w.rolling(10).mean(), w.rolling(30).mean()
    t = np.where((w > s10) & (s10 > s30), 1, np.where((w < s10) & (s10 < s30), -1, 0))
    t = pd.Series(t, index=w.index)
    # a daily bar sees the last week that ended on or before it (a Friday bar completes its own week at that close)
    return t.reindex(df.index, method="ffill").fillna(0).to_numpy(int)


def signals(df, v, symbol):
    wt = weekly_trend(df)
    c, e = df["Close"].to_numpy(float), df["ema20"].to_numpy(float)
    r3 = df["rsi3"].to_numpy(float)
    dn = np.r_[False, c[1:] < c[:-1]]
    up = np.r_[False, c[1:] > c[:-1]]
    three = lambda x: x & np.r_[False, x[:-1]] & np.r_[False, False, x[:-2]]
    if v["trigger"] == "ema20":
        L, S = c < e, c > e
    elif v["trigger"] == "down3":
        L, S = three(dn), three(up)
    else:
        L, S = r3 < 20, r3 > 80
    out = [{"i": int(i), "side": 1} for i in np.flatnonzero((wt == 1) & L)]
    if v["dirs"] == "both":
        out += [{"i": int(i), "side": -1} for i in np.flatnonzero((wt == -1) & S)]
    return out


def stops_targets(df, sg, v):
    a = df["atr"].to_numpy(float)[sg["i"]]
    if not np.isfinite(a):
        return None
    return {"stop_dist": 2 * a, "targets": [(2.0, 1.0)] if v["exit"] == "r2" else []}


def exits(df, sg, v):
    i = sg["i"]
    if v["exit"] == "same_day":
        return {"exit_close_at": i + 1}
    out = {"exit_close_at": i + 5}
    if v["exit"] == "extreme5":
        c = df["Close"].to_numpy(float)
        ext = (df["High"].rolling(5).max() if sg["side"] > 0 else df["Low"].rolling(5).min()).shift(1).to_numpy(float)
        seg = c[i + 1:i + 6] > ext[i + 1:i + 6] if sg["side"] > 0 else c[i + 1:i + 6] < ext[i + 1:i + 6]
        k = np.flatnonzero(seg)
        if len(k):
            out["exit_open_at"] = i + 1 + int(k[0]) + 1
    return out

"""N4 Halloween / sell in May (registry amendment 5): long November-April. Long hold: the stricter bar applies."""
from __future__ import annotations

import numpy as np

META = {"id": "N4", "name": "Halloween (Nov-Apr)", "brief": "new", "tier": 2, "tf": "1d", "groups": ["indices"], "max_days": 130}


def grid():
    return [{"id": "always", "trend": False}, {"id": "with_trend", "trend": True}]


def signals(df, v, symbol):
    m = df.index.month
    first_nov = np.r_[False, (m[1:] == 11) & (m[:-1] == 10)]
    out = []
    for j in np.flatnonzero(first_nov):
        i = j - 1
        if v["trend"] and not (df["Close"].iloc[i] > df["sma200"].iloc[i]):
            continue
        out.append({"i": int(i), "side": 1, "type": "at", "at": int(j)})
    return out


def stops_targets(df, sg, v):
    a = df["atr"].to_numpy(float)[sg["i"]]
    return None if not np.isfinite(a) else {"stop_dist": 5 * a, "targets": []}


def exits(df, sg, v):
    m = df.index.month
    j = sg["at"]
    k = np.flatnonzero((m[j:] == 5))
    if not len(k):
        return None
    return {"exit_close_at": int(j + k[0] - 1)}  # the last trading day of April

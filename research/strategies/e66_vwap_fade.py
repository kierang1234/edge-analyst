"""N6 VWAP extreme fade on quiet days (registry amendment 5)."""
from __future__ import annotations

import numpy as np
import pandas as pd

from research.harness.helpers import session_exit

META = {"id": "N6", "name": "VWAP extreme fade (quiet days)", "brief": "new", "tier": 2, "tf": "15m", "groups": ["indices"], "max_days": 0}


def grid():
    return [{"id": f"k{k}", "k": k} for k in (2.0, 2.5)]


def signals(df, v, symbol):
    c, vw, da = df["Close"].to_numpy(float), df["vwap"].to_numpy(float), df["datr"].to_numpy(float)
    dev = pd.Series(c - vw)
    sd = dev.groupby(df["date"].to_numpy()).transform(lambda x: x.expanding().std()).to_numpy()
    hi = df["High"].groupby(df["date"]).cummax().to_numpy()
    lo = df["Low"].groupby(df["date"]).cummin().to_numpy()
    tod = df["tod"].to_numpy()
    ex = session_exit(df)
    day = df["date"].to_numpy()
    out, used = [], set()
    for i in np.flatnonzero((tod + 15 >= 630) & (tod <= 900)):
        if day[i] in used or not (np.isfinite(sd[i]) and sd[i] > 0 and np.isfinite(da[i])):
            continue
        if hi[i] - lo[i] >= da[i]:
            continue
        z = (c[i] - vw[i]) / sd[i]
        if abs(z) > v["k"]:
            used.add(day[i])
            out.append({"i": int(i), "side": -int(np.sign(z)), "target_px": float(vw[i]), "_x": int(ex[i])})
    return out


def stops_targets(df, sg, v):
    a = df["atr_bar"].to_numpy(float)[sg["i"]]
    if not np.isfinite(a):
        return None
    return {"stop": float(df["Close"].iloc[sg["i"]] - sg["side"] * a), "targets": []}


def exits(df, sg, v):
    return {"exit_close_at": sg.pop("_x")}

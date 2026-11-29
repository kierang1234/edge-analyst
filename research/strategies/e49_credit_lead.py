"""E49 Cross-asset lead (credit) (brief S49): HYG breaks its prior-day extreme before the index does."""
from __future__ import annotations

import numpy as np
import pandas as pd

from research.harness import data as D
from research.harness.helpers import session_exit

META = {"id": "E49", "name": "Credit lead (HYG)", "brief": "S49", "tier": 2, "tf": "15m", "groups": ["spy_qqq"], "max_days": 0}


def grid():
    return [{"id": "hyg", "tlt": False}, {"id": "hyg_tlt", "tlt": True}]


def _aligned(sym, df):
    x = D.intraday(sym, "15m", "alpaca")
    return x.reindex(df.index)


def signals(df, v, symbol):
    hy = _aligned("HYG", df)
    tl = _aligned("TLT", df) if v["tlt"] else None
    c, pdh, pdl = (df[k].to_numpy(float) for k in ("Close", "pdh", "pdl"))
    hc, hh, hl = (hy[k].to_numpy(float) for k in ("Close", "pdh", "pdl"))
    tod = df["tod"].to_numpy()
    ex = session_exit(df)
    day = df["date"].to_numpy()
    out, used = [], set()
    for i in np.flatnonzero((tod + 15 >= 630) & (tod + 15 <= 900)):
        if day[i] in used or not np.isfinite(hh[i]):
            continue
        s = 0
        if hc[i] > hh[i] and c[i] <= pdh[i]:
            s = 1
        elif hc[i] < hl[i] and c[i] >= pdl[i]:
            s = -1
        if s and tl is not None:
            tc, th, tlo = tl["Close"].iloc[i], tl["pdh"].iloc[i], tl["pdl"].iloc[i]
            if not ((s > 0 and tc < tlo) or (s < 0 and tc > th)):
                s = 0
        if s:
            used.add(day[i])
            out.append({"i": int(i), "side": s, "_x": int(ex[i])})
    return out


def stops_targets(df, sg, v):
    a = df["atr_bar"].to_numpy(float)[sg["i"]]
    return None if not np.isfinite(a) else {"stop_dist": 3 * a, "targets": []}


def exits(df, sg, v):
    return {"exit_close_at": sg.pop("_x")}

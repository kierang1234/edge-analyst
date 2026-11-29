"""E44 Opex pinning (brief S44): monthly expiry Friday, fade a move from the open back toward it."""
from __future__ import annotations

import numpy as np
import pandas as pd

from research.harness.helpers import bar_at, session_exit

META = {"id": "E44", "name": "Opex pinning", "brief": "S44", "tier": 2, "tf": "15m", "groups": ["indices"], "max_days": 0}


def grid():
    return [{"id": "t0.3", "t": 0.3}, {"id": "t0.5", "t": 0.5}]


def opex_days(dates) -> set:
    d = pd.DatetimeIndex(sorted(set(dates)))
    fr = d[d.weekday == 4]
    s = pd.Series(fr, index=fr)
    third = s.groupby(fr.to_period("M")).nth(2)
    return set(pd.DatetimeIndex(third.values))


def signals(df, v, symbol):
    c, da = df["Close"].to_numpy(float), df["datr"].to_numpy(float)
    do = df["day_open"].to_numpy(float)
    b = bar_at(df, 10 * 60 + 45)  # closes 11:00
    ex = session_exit(df)
    ox = opex_days(df["date"])
    out = []
    for d0 in np.flatnonzero(np.r_[True, df["date"].to_numpy()[1:] != df["date"].to_numpy()[:-1]]):
        if df["date"].iloc[d0] not in ox:
            continue
        i = b[d0]
        if i < 0 or not np.isfinite(da[i]):
            continue
        dev = c[i] - do[i]
        if abs(dev) > v["t"] * da[i]:
            s = -int(np.sign(dev))
            out.append({"i": int(i), "side": s, "stop": float(c[i] - s * 0.5 * da[i]), "target_px": float(do[i]), "_x": int(ex[i])})
    return out


def stops_targets(df, sg, v):
    return {"targets": []}


def exits(df, sg, v):
    return {"exit_close_at": sg.pop("_x")}

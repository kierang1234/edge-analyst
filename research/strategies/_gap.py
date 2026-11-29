"""Post-gap drift events (E25 / E25L)."""
from __future__ import annotations

import numpy as np


def events(df, g, dirs):
    o, c = df["Open"].to_numpy(float), df["Close"].to_numpy(float)
    pc = np.r_[np.nan, c[:-1]]
    gap = o / pc - 1
    vol = df["Volume"].to_numpy(float)
    v20 = np.r_[np.nan, df["vol20"].to_numpy(float)[:-1]]
    big = vol >= 2 * v20
    up = (gap >= g) & (c > o) & big
    dn = (gap <= -g) & (c < o) & big
    out = [{"i": int(i), "side": 1} for i in np.flatnonzero(up)]
    if dirs == "both":
        out += [{"i": int(i), "side": -1} for i in np.flatnonzero(dn)]
    return out

"""Small shared pieces for plug-ins."""
from __future__ import annotations

import numpy as np
import pandas as pd

CLOSE_OUT_TOD = 15 * 60 + 30  # the 15:30 ET 15m bar closes at 15:45 ET: the user's intraday time stop


def session_exit(df: pd.DataFrame, tod: int = CLOSE_OUT_TOD) -> np.ndarray:
    """For each bar, the index of the last bar of its session starting at or before `tod` (exit at its close)."""
    pos = np.arange(len(df))
    ok = df["tod"].to_numpy() <= tod
    s = pd.Series(np.where(ok, pos, -1)).groupby(df["date"].to_numpy()).transform("max")
    return s.to_numpy()


def bar_at(df: pd.DataFrame, tod: int) -> np.ndarray:
    """For each bar, the index of the bar starting exactly at `tod` on the same session, or -1."""
    pos = np.arange(len(df))
    hit = df["tod"].to_numpy() == tod
    s = pd.Series(np.where(hit, pos, -1)).groupby(df["date"].to_numpy()).transform("max")
    return s.to_numpy()


def first_true_after(cond: np.ndarray, start: int, stop: int) -> int | None:
    """First index k in (start, stop] where cond[k]."""
    seg = np.flatnonzero(cond[start + 1:stop + 1])
    return int(start + 1 + seg[0]) if len(seg) else None


def trend_side(df: pd.DataFrame, col: str = "dsma200", price: str = "dprev_close") -> np.ndarray:
    """+1 above the SMA200, -1 below, 0 unknown, from the previous completed day (intraday) or the bar itself (daily)."""
    p, s = df[price].to_numpy(float), df[col].to_numpy(float)
    return np.where(np.isfinite(s) & np.isfinite(p), np.sign(p - s), 0)


def month_positions(index: pd.DatetimeIndex) -> tuple:
    """(trading day number in month from 1, trading days left in month counting this one as 1) for a daily index."""
    m = pd.Series(index.to_period("M"), index=index)
    first = m.groupby(m).cumcount().to_numpy() + 1
    left = m.groupby(m).cumcount(ascending=False).to_numpy() + 1
    return first, left

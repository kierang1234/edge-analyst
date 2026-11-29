"""Shared pieces for daily plug-ins."""
from __future__ import annotations

import numpy as np
import pandas as pd


def direction(df: pd.DataFrame, rule: str) -> np.ndarray:
    c = df["Close"].to_numpy(float)
    if rule in ("sma200", "sma100"):
        m = df[rule].to_numpy(float)
        return np.where(np.isfinite(m), np.sign(c - m), 0)
    x = df["ret252" if rule == "mom252" else "ret126"].to_numpy(float)
    return np.where(np.isfinite(x), np.sign(x), 0)


def last_of_week(df: pd.DataFrame) -> np.ndarray:
    w = df.index.to_period("W-FRI")
    return np.r_[w[1:] != w[:-1], False]


def complete_months(df: pd.DataFrame) -> np.ndarray:
    """True for bars in a month that has ended in the data (the last month's day counts aren't known yet)."""
    m = df.index.to_period("M")
    return np.asarray(m < m[-1])

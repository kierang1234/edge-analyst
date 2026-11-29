"""Bollinger inside Keltner squeeze, shared by E29h / E29d."""
from __future__ import annotations

import numpy as np
import pandas as pd


def releases(df: pd.DataFrame, atr_col: str, min_bars: int = 6) -> tuple:
    c = df["Close"]
    m, sd = c.rolling(20).mean(), c.rolling(20).std()
    a = df[atr_col]
    sq = ((m + 2 * sd) < (m + 1.5 * a)) & ((m - 2 * sd) > (m - 1.5 * a))
    run = sq.groupby((~sq).cumsum()).cumsum()
    prev_run = run.shift(1).fillna(0).to_numpy()
    rel = (~sq.to_numpy()) & (prev_run >= min_bars)
    side = np.sign((c - m).to_numpy())
    return rel, side

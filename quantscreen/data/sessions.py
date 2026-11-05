"""US equity session labels for bar timestamps (bar open time), DST-aware."""
from __future__ import annotations

import numpy as np
import pandas as pd

ET = "America/New_York"
PRE, REGULAR, POST, CLOSED = "pre", "regular", "post", "closed"
OPEN_MIN, CLOSE_MIN = 9 * 60 + 30, 16 * 60  # 09:30 and 16:00 ET, in minutes after midnight


def label_sessions(index: pd.DatetimeIndex, tf: str) -> np.ndarray:
    """pre 04:00-09:30, regular 09:30-16:00, post 16:00-20:00 ET, else closed (weekends too).
    Daily and weekly bars are 'regular'."""
    if tf in ("1d", "1w"):
        return np.full(len(index), REGULAR, dtype=object)
    et = index.tz_convert(ET)
    m = et.hour * 60 + et.minute
    wk = et.dayofweek < 5
    out = np.full(len(index), CLOSED, dtype=object)
    out[wk & (m >= 4 * 60) & (m < OPEN_MIN)] = PRE
    out[wk & (m >= OPEN_MIN) & (m < CLOSE_MIN)] = REGULAR
    out[wk & (m >= CLOSE_MIN) & (m < 20 * 60)] = POST
    return out


def minutes_since_open(index: pd.DatetimeIndex) -> np.ndarray:
    et = index.tz_convert(ET)
    return np.asarray(et.hour * 60 + et.minute - OPEN_MIN)


def et_dates(index: pd.DatetimeIndex) -> np.ndarray:
    return np.asarray(index.tz_convert(ET).date)

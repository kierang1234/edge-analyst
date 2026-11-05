"""US equity session labels for bar timestamps (bar open time), DST-aware."""
from __future__ import annotations

import numpy as np
import pandas as pd

ET = "America/New_York"
PRE, REGULAR, POST, CLOSED = "pre", "regular", "post", "closed"
OPEN_MIN, CLOSE_MIN = 9 * 60 + 30, 16 * 60  # 09:30 and 16:00 ET, in minutes after midnight


EARLY_CLOSE_MIN = 13 * 60


def early_close(dates) -> np.ndarray:
    """NYSE half-days (13:00 close): 3 July (when a weekday before the 4th), the day after
    Thanksgiving, and 24 December (weekdays)."""
    d = pd.DatetimeIndex(pd.to_datetime(pd.Index(dates)))
    jul3 = (d.month == 7) & (d.day == 3) & (d.dayofweek < 4)
    thx = (d.month == 11) & (d.dayofweek == 4) & (d.day >= 23) & (d.day <= 29)  # 4th Thursday + 1 = Friday 23-29
    dec24 = (d.month == 12) & (d.day == 24) & (d.dayofweek < 5)
    return np.asarray(jul3 | thx | dec24)


def label_sessions(index: pd.DatetimeIndex, tf: str) -> np.ndarray:
    """pre 04:00-09:30, regular 09:30-16:00 (13:00 on half-days), post until 20:00 ET, else closed
    (weekends too). Daily and weekly bars are 'regular'."""
    if tf in ("1d", "1w"):
        return np.full(len(index), REGULAR, dtype=object)
    et = index.tz_convert(ET)
    m = et.hour * 60 + et.minute
    wk = et.dayofweek < 5
    out = np.full(len(index), CLOSED, dtype=object)
    out[wk & (m >= 4 * 60) & (m < OPEN_MIN)] = PRE
    close = np.where(early_close(et.date), EARLY_CLOSE_MIN, CLOSE_MIN)
    out[wk & (m >= OPEN_MIN) & (m < close)] = REGULAR
    out[wk & (m >= close) & (m < CLOSE_MIN)] = POST
    out[wk & (m >= CLOSE_MIN) & (m < 20 * 60)] = POST
    return out


def minutes_since_open(index: pd.DatetimeIndex) -> np.ndarray:
    et = index.tz_convert(ET)
    return np.asarray(et.hour * 60 + et.minute - OPEN_MIN)


def et_dates(index: pd.DatetimeIndex) -> np.ndarray:
    return np.asarray(index.tz_convert(ET).date)

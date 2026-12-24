"""US equity session labels for bar timestamps (bar open time), DST-aware."""
from __future__ import annotations

from functools import lru_cache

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


@lru_cache(maxsize=16)
def _nyse_holidays(year: int) -> frozenset:
    from ..lib.data.base import NYSECalendar
    return frozenset(d.date() for d in NYSECalendar().holidays(f"{year}-01-01", f"{year}-12-31"))


def ny_close_min(day) -> int | None:
    """New York's stock close on this date, in minutes after midnight there: 16:00, 13:00 on a half day, None when shut."""
    d = pd.Timestamp(day)
    if d.dayofweek >= 5 or d.date() in _nyse_holidays(d.year):
        return None
    return EARLY_CLOSE_MIN if bool(early_close([d.date()])[0]) else CLOSE_MIN


def ny_close(day) -> pd.Timestamp:
    """The same as a New York time (16:00 on a day it's shut: callers still need a cut-off for a stray bar)."""
    d = pd.Timestamp(pd.Timestamp(day).date())
    m = ny_close_min(d) or CLOSE_MIN
    return (d + pd.Timedelta(minutes=m)).tz_localize(ET)


def special_days(now: pd.Timestamp, days: int = 21) -> dict:
    """{date: close in minutes, 0 = shut} for the weekdays ahead that aren't ordinary (the site's status bar)."""
    out = {}
    for d in pd.bdate_range(now.tz_convert(ET).date(), periods=days):
        m = ny_close_min(d) or 0
        if m != CLOSE_MIN:
            out[str(d.date())] = m
    return out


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


# ---- the clock the dashboards show (Phase 1): stored in UTC, shown in Dublin time, phases in New York time
DUBLIN = "Europe/Dublin"
PHASES = [  # (start minute ET, label)
    (4 * 60, "pre-market"), (OPEN_MIN, "opening 15 minutes"), (OPEN_MIN + 15, "morning"), (11 * 60 + 30, "lunch"),
    (13 * 60 + 30, "afternoon"), (15 * 60, "power hour"), (CLOSE_MIN, "after hours"), (20 * 60, "closed"),
]


def us_phase(now: pd.Timestamp) -> str:
    """Where the US stock session is right now: pre-market, opening 15 minutes, morning, lunch, afternoon,
    power hour, after hours, or closed (weekends and NYSE holidays)."""
    et = now.tz_convert(ET)
    if ny_close_min(et.date()) is None:
        return "closed"
    m = et.hour * 60 + et.minute
    close = EARLY_CLOSE_MIN if bool(early_close([et.date()])[0]) else CLOSE_MIN
    if m < 4 * 60 or m >= 20 * 60:
        return "closed"
    if close == EARLY_CLOSE_MIN and OPEN_MIN <= m < 20 * 60 and m >= close:
        return "after hours"
    label = "closed"
    for start, name in PHASES:
        if m >= start:
            label = name
    return label


def market_open(now: pd.Timestamp, session: str, kind: str = "") -> bool:
    """Is this market trading now? 'us' stocks: the regular session (Yahoo stock bars are regular hours only).
    Futures, FX and CFDs on them: Sunday 18:00 to Friday 17:00 ET, except the daily 17:00-18:00 ET break.
    Crypto: always. 'local' (non-US cash markets): weekdays only (their hours vary)."""
    et = now.tz_convert(ET)
    if session == "crypto":
        return True
    if session == "us" and kind not in ("index", "commodity"):
        return us_phase(now) in ("opening 15 minutes", "morning", "lunch", "afternoon", "power hour")
    if session in ("us", "fx", "us_fut"):
        if (et.month, et.day) in ((12, 25), (1, 1)) and et.hour < 18:  # futures and FX shut; other holidays trade shortened hours
            return False
        d, m = et.dayofweek, et.hour * 60 + et.minute
        if d == 5 or (d == 4 and m >= 17 * 60) or (d == 6 and m < 18 * 60):
            return False
        return not (17 * 60 <= m < 18 * 60)
    return et.dayofweek < 5


def clock(now: pd.Timestamp | None = None) -> dict:
    now = now if now is not None else pd.Timestamp.now(tz="UTC")
    return {"utc": now.tz_convert("UTC").isoformat(timespec="minutes"), "dublin": now.tz_convert(DUBLIN).strftime("%a %d %b %H:%M"),
            "new_york": now.tz_convert(ET).strftime("%a %H:%M ET"), "us_phase": us_phase(now)}

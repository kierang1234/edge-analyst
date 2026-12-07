"""Shared helpers: polite fetching (quantscreen.altdata.http), US business days and venue-time stamping."""
from __future__ import annotations

import datetime as dt
from zoneinfo import ZoneInfo

import pandas as pd
from pandas.tseries.holiday import USFederalHolidayCalendar
from pandas.tseries.offsets import CustomBusinessDay

ET = ZoneInfo("America/New_York")
BDAY = CustomBusinessDay(calendar=USFederalHolidayCalendar())


def http_get(url: str, cache: str | None = None, gap: float = 0.5) -> bytes:
    from ...altdata.http import get
    return get(url, cache=cache, gap=gap)


def et_time(days, hhmm: str) -> pd.Series:
    """Venue (New York) wall-clock time on each date -> UTC timestamps (DST per date)."""
    h, m = (int(x) for x in hhmm.split(":"))
    d = pd.to_datetime(pd.Series(days)).dt.normalize()
    return (d + pd.Timedelta(hours=h, minutes=m)).dt.tz_localize(ET).dt.tz_convert("UTC")


def roll_business(days, n: int = 0) -> pd.Series:
    """Move each date forward to a US business day (federal holidays skipped), then n more business days."""
    d = pd.to_datetime(pd.Series(days)).dt.normalize()
    return d.apply(lambda x: BDAY.rollforward(x) + n * BDAY)


def check(df: pd.DataFrame) -> pd.DataFrame:
    """Every adapter's output: public_utc present, tz-aware UTC, sorted."""
    assert "public_utc" in df.columns, "public_utc missing"
    if len(df):
        assert str(df["public_utc"].dt.tz) == "UTC"
    return df.sort_values("public_utc").reset_index(drop=True)


def utcnow() -> pd.Timestamp:
    return pd.Timestamp(dt.datetime.now(dt.timezone.utc))

"""Shared helpers: polite fetching (quantscreen.altdata.http), US business days and venue-time stamping."""
from __future__ import annotations

import datetime as dt
from zoneinfo import ZoneInfo

import pandas as pd
from pandas.tseries.holiday import (AbstractHolidayCalendar, GoodFriday, Holiday, USFederalHolidayCalendar, USLaborDay,
                                    USMartinLutherKingJr, USMemorialDay, USPresidentsDay, USThanksgivingDay, nearest_workday)
from pandas.tseries.offsets import CustomBusinessDay

ET = ZoneInfo("America/New_York")
BDAY = CustomBusinessDay(calendar=USFederalHolidayCalendar())  # government / bank releases (FRED, CFTC, FINRA, EIA)


class NYSECalendar(AbstractHolidayCalendar):
    """NYSE full-day closures (regular rules + one-off closures since 2001). Unlike the federal calendar it is open on
    Columbus Day and Veterans Day and closed on Good Friday."""
    rules = [
        Holiday("New Year", month=1, day=1, observance=nearest_workday), USMartinLutherKingJr, USPresidentsDay, GoodFriday,
        USMemorialDay, Holiday("Juneteenth", month=6, day=19, start_date="2022-01-01", observance=nearest_workday),
        Holiday("Independence", month=7, day=4, observance=nearest_workday), USLaborDay, USThanksgivingDay,
        Holiday("Christmas", month=12, day=25, observance=nearest_workday),
    ] + [Holiday(f"closed {d}", year=int(d[:4]), month=int(d[5:7]), day=int(d[8:])) for d in (
        "2001-09-11", "2001-09-12", "2001-09-13", "2001-09-14", "2004-06-11", "2007-01-02", "2012-10-29", "2012-10-30",
        "2018-12-05", "2025-01-09")]


NYSE_BDAY = CustomBusinessDay(calendar=NYSECalendar())


def http_get(url: str, cache: str | None = None, gap: float = 0.5) -> bytes:
    from ...altdata.http import get
    return get(url, cache=cache, gap=gap)


def plain_get(url: str, timeout: int = 60) -> bytes:
    """GET with the library's default User-Agent (FRED stalls requests carrying a custom one; checked 7 Dec 2026)."""
    import requests
    r = requests.get(url, timeout=timeout)
    r.raise_for_status()
    return r.content


def et_time(days, hhmm: str) -> pd.Series:
    """Venue (New York) wall-clock time on each date -> UTC timestamps (DST per date)."""
    h, m = (int(x) for x in hhmm.split(":"))
    d = pd.to_datetime(pd.Series(days)).dt.normalize()
    return (d + pd.Timedelta(hours=h, minutes=m)).dt.tz_localize(ET).dt.tz_convert("UTC")


def roll_business(days, n: int = 0, cal=BDAY) -> pd.Series:
    """Move each date forward to a business day of `cal` (federal by default; NYSE_BDAY for the stock market), then n more."""
    d = pd.to_datetime(pd.Series(days)).dt.normalize()
    return d.apply(lambda x: cal.rollforward(x) + n * cal)


def check(df: pd.DataFrame) -> pd.DataFrame:
    """Every adapter's output: public_utc present, tz-aware UTC, sorted."""
    assert "public_utc" in df.columns, "public_utc missing"
    if len(df):
        assert str(df["public_utc"].dt.tz) == "UTC"
    return df.sort_values("public_utc").reset_index(drop=True)


def utcnow() -> pd.Timestamp:
    return pd.Timestamp(dt.datetime.now(dt.timezone.utc))

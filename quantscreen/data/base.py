"""The provider interface every bar source implements, and the checks its output must pass."""
from __future__ import annotations

from typing import Optional

import pandas as pd

TIMEFRAMES = ("15m", "1h", "1d", "1w")
COLUMNS = ["Open", "High", "Low", "Close", "Volume"]


class BarProvider:
    """bars() returns OHLCV with a UTC DatetimeIndex (bar open time), ascending, no duplicate
    timestamps, no missing closes, adjusted for splits and dividends. Weekly bars end on Friday."""
    name = "base"
    available = True

    def bars(self, symbol: str, tf: str, start: Optional[pd.Timestamp] = None,
             end: Optional[pd.Timestamp] = None) -> pd.DataFrame:
        raise NotImplementedError

    def limits(self) -> dict:
        """What this feed can and can't do: history per timeframe, delay, coverage notes."""
        raise NotImplementedError


def check_bars(df: pd.DataFrame) -> pd.DataFrame:
    """Enforce the interface contract. Raises ValueError if the frame can't be fixed safely."""
    missing = [c for c in COLUMNS if c not in df.columns]
    if missing:
        raise ValueError(f"bars missing columns {missing}")
    if not isinstance(df.index, pd.DatetimeIndex) or df.index.tz is None:
        raise ValueError("bars need a timezone-aware DatetimeIndex")
    out = df[COLUMNS].astype(float)
    out.index = out.index.tz_convert("UTC")
    dup = out.index.duplicated(keep="last")
    nan = out["Close"].isna()
    out = out[~dup].sort_index().dropna(subset=["Close"])
    # what was dropped, so the quality report can show it
    out.attrs.update(dropped_duplicates=int(dup.sum()), dropped_missing_close=int(nan.sum()))
    return out


def weekly_from_daily(daily: pd.DataFrame) -> pd.DataFrame:
    """Weekly bars (Mon-Fri, stamped with the week's first trading day) from daily bars."""
    if daily.empty:
        return daily
    d = daily.copy()
    key = d.index.tz_convert("America/New_York").tz_localize(None).to_period("W-FRI")
    g = d.groupby(key)
    out = pd.DataFrame({"Open": g["Open"].first(), "High": g["High"].max(), "Low": g["Low"].min(),
                        "Close": g["Close"].last(), "Volume": g["Volume"].sum()})
    out.index = pd.DatetimeIndex(g.apply(lambda x: x.index[0]))
    return out

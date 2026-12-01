"""Yahoo Finance bars via yfinance (free, unofficial, no key)."""
from __future__ import annotations

from typing import Optional

import pandas as pd

from ..providers import _retry
from .base import BarProvider, check_bars, weekly_from_daily

# Yahoo's history limits by interval (requests outside them return nothing)
_PERIOD = {"15m": "60d", "1h": "730d", "1d": "max"}
_INTERVAL = {"15m": "15m", "1h": "1h", "1d": "1d"}


def drop_forming_daily(df: pd.DataFrame, now: Optional[pd.Timestamp] = None) -> pd.DataFrame:
    """Daily bars still forming are dropped: any bar dated after New York's date (an Asian session already trading for the next day,
    seen 1 Dec 2026 when the 00:54 UTC run stored a part-day Nikkei bar), and today's bar before 17:00 New York."""
    ny = (now if now is not None else pd.Timestamp.now(tz="UTC")).tz_convert("America/New_York")
    while len(df) and (df.index[-1].date() > ny.date() or (df.index[-1].date() == ny.date() and ny.hour < 17)):
        df = df.iloc[:-1]
    return df


class YahooBars(BarProvider):
    name = "yahoo"

    def bars(self, symbol: str, tf: str, start: Optional[pd.Timestamp] = None,
             end: Optional[pd.Timestamp] = None) -> pd.DataFrame:
        import yfinance as yf
        if tf == "1w":
            return weekly_from_daily(self.bars(symbol, "1d", start, end))
        intraday = tf in ("15m", "1h")

        def load():
            df = yf.Ticker(symbol).history(period=_PERIOD[tf], interval=_INTERVAL[tf], auto_adjust=True,
                                           prepost=intraday, actions=False)
            if df is None or df.empty:
                raise RuntimeError("Too Many Requests (empty response)")
            return df
        df = _retry(load, "yf_px")
        if not intraday:  # daily bars come stamped at local midnight: keep the date, as UTC
            df.index = pd.DatetimeIndex(df.index.tz_localize(None).normalize()).tz_localize("UTC")
        df = check_bars(df)
        # Completed bars only: Yahoo's last bar is still forming (stamped with the current minute
        # intraday, or today's unfinished session on daily)
        step = pd.Timedelta(minutes=15) if tf == "15m" else pd.Timedelta(hours=1) if tf == "1h" else pd.Timedelta(days=1)
        if intraday:
            df = df[df.index + step <= pd.Timestamp.now(tz="UTC")]
        else:
            df = drop_forming_daily(df)
        if start is not None:
            df = df[df.index >= start]
        if end is not None:
            df = df[df.index <= end]
        return df

    def limits(self) -> dict:
        return {
            "provider": "yahoo", "feed": "Yahoo Finance consolidated quotes (unofficial API via yfinance)",
            "history": {"15m": "last 60 days", "1h": "last 730 days", "1d": "full history", "1w": "full history (from daily)"},
            "delay": "US stocks/ETFs near real time; CME futures 10-15 min; some indices ~20 min",
            "adjusted": "splits and dividends (auto_adjust)",
            "extended_hours": "15m and 1h include pre/post-market bars",
            "fragility": "unofficial; throttles cloud hosts; can change without notice",
        }

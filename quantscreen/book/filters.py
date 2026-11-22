"""Refinement filters for the strategy book (docs/STRATEGIES.md). Every filter reads only data public before the signal bar closes.

Daily signals may use the same day's close of SPY / VIX (that bar has closed when the signal bar has). Hourly signals use the
previous day's close. Missing data means the filter does not pass (never a guess)."""
from __future__ import annotations

import numpy as np
import pandas as pd

NAMES = {"market_trend": "SPY above its 200-day average", "vix_below_25": "VIX below 25",
         "rel_strength": "beat SPY over 63 days", "rvol_1_5": "volume 1.5x normal",
         "insider_net_buy": "insider (officer/director) open-market buy in the last 90 days"}


def _day(idx: pd.DatetimeIndex) -> np.ndarray:
    return pd.DatetimeIndex(idx.tz_convert(None) if idx.tz is not None else idx).normalize().to_numpy()


class Context:
    """Market-wide series: SPY close, its 200-day average, VIX close, by date (bar-open date, UTC)."""

    def __init__(self, spy: pd.DataFrame, vix: pd.DataFrame):
        c = spy["Close"]
        self.spy_close = pd.Series(c.to_numpy(), index=_day(spy.index))
        self.spy_trend = pd.Series((c > c.rolling(200).mean()).to_numpy() & c.rolling(200).mean().notna().to_numpy(), index=_day(spy.index))
        self.vix = pd.Series(vix["Close"].to_numpy(), index=_day(vix.index))

    def _asof(self, s: pd.Series, days: np.ndarray, strict: bool) -> np.ndarray:
        """Value on the latest date <= day (strict: < day)."""
        pos = s.index.searchsorted(days, side="left" if strict else "right") - 1
        out = np.full(len(days), np.nan)
        ok = pos >= 0
        out[ok] = s.to_numpy(float)[pos[ok]]
        return out

    def market_trend(self, days, strict):
        v = self._asof(self.spy_trend.astype(float), days, strict)
        return np.nan_to_num(v, nan=0.0) > 0.5

    def vix_below_25(self, days, strict):
        v = self._asof(self.vix, days, strict)
        return ~np.isnan(v) & (v < 25)

    def spy_ret(self, days, strict, n=63):
        r = self.spy_close / self.spy_close.shift(n) - 1
        return self._asof(r, days, strict)


def rvol(df: pd.DataFrame, intraday: bool) -> np.ndarray:
    """Signal bar volume over its average: daily, the previous 20 bars; hourly, the same hour over the previous 20 sessions."""
    v = df["Volume"].astype(float)
    if not intraday:
        base = v.shift(1).rolling(20, min_periods=20).mean()
    else:
        hour = df.index.tz_convert("America/New_York").strftime("%H:%M")
        base = v.groupby(hour).transform(lambda x: x.shift(1).rolling(20, min_periods=20).mean())
    out = (v / base).to_numpy(float)
    return np.where(np.isfinite(out), out, np.nan)


def insider_days(alt_insider: pd.DataFrame) -> dict:
    """symbol -> sorted array of filing days of officer/director open-market purchases."""
    if alt_insider is None or alt_insider.empty:
        return {}
    d = alt_insider[(alt_insider["code"] == "P") & alt_insider["relationship"].fillna("").str.contains("Officer|Director")]
    d = d.assign(day=pd.to_datetime(d["filing_date"], errors="coerce").dt.normalize()).dropna(subset=["day"])
    return {s: np.sort(g["day"].to_numpy()) for s, g in d.groupby("symbol")}


def masks(df: pd.DataFrame, idx: np.ndarray, names: list, ctx: Context, intraday: bool, symbol: str = "",
          ins: dict | None = None) -> dict:
    """name -> boolean array, one per signal bar index in idx."""
    days = _day(df.index[idx]) if len(idx) else np.array([], dtype="datetime64[ns]")
    strict = intraday  # hourly: yesterday's close only
    out = {}
    for n in names:
        if n == "market_trend":
            out[n] = ctx.market_trend(days, strict)
        elif n == "vix_below_25":
            out[n] = ctx.vix_below_25(days, strict)
        elif n == "rvol_1_5":
            out[n] = np.nan_to_num(rvol(df, intraday)[idx], nan=0.0) >= 1.5
        elif n == "rel_strength":
            c = df["Close"].to_numpy(float)
            own = np.array([c[i] / c[i - 63] - 1 if i >= 63 else np.nan for i in idx])
            spy = ctx.spy_ret(days, strict)
            out[n] = ~np.isnan(own) & ~np.isnan(spy) & (own > spy)
        elif n == "insider_net_buy":
            fd = (ins or {}).get(symbol)
            if fd is None or not len(fd):
                out[n] = np.zeros(len(idx), bool)
            else:  # a filing on a day strictly before the signal day, within 90 days
                hi = np.searchsorted(fd, days, side="left")
                lo = np.searchsorted(fd, days - np.timedelta64(90, "D"), side="left")
                out[n] = hi > lo
        else:
            raise ValueError(f"unknown filter {n}")
    return out

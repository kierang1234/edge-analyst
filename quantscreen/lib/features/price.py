"""Bar features: ATR, session VWAP, opening range, pre-market levels, running session high/low, gap, RVOL, daily trend,
relative strength, 52-week-high distance, range compression, breadth. Values at bar i include bar i (use them for i+1)."""
from __future__ import annotations

import numpy as np
import pandas as pd

from ...data.rvol import rvol_time_of_day
from ...engine.smc import blocks

ET = "America/New_York"
OPEN_MIN, CLOSE_MIN, PRE_MIN = 570, 960, 240  # 09:30, 16:00, 04:00 New York


def _ny(df: pd.DataFrame):
    ny = df.index.tz_convert(ET)
    return ny, pd.Index(ny.date), ny.hour * 60 + ny.minute


def atr(df: pd.DataFrame, n: int = 14) -> pd.Series:
    return pd.Series(blocks.atr(df["High"].to_numpy(float), df["Low"].to_numpy(float), df["Close"].to_numpy(float), n), index=df.index)


def regular(df: pd.DataFrame) -> np.ndarray:
    _, _, m = _ny(df)
    return (m >= OPEN_MIN) & (m < CLOSE_MIN)


def session_vwap(df: pd.DataFrame) -> pd.Series:
    """Regular-session VWAP through each bar (typical price x volume); NaN outside the session."""
    _, day, _ = _ny(df)
    reg = regular(df)
    tp = (df["High"] + df["Low"] + df["Close"]) / 3
    pv = (tp * df["Volume"]).where(reg, 0.0)
    v = df["Volume"].where(reg, 0.0)
    out = pv.groupby(day).cumsum() / v.groupby(day).cumsum().replace(0, np.nan)
    return out.where(reg)


def vwap_distance_atr(df: pd.DataFrame, n: int = 14) -> pd.Series:
    return (df["Close"] - session_vwap(df)) / atr(df, n)


def opening_range(df: pd.DataFrame, minutes: int = 15) -> pd.DataFrame:
    """High / low of the first `minutes` of the regular session, shown only on bars that OPEN after it has ended."""
    _, day, m = _ny(df)
    in_or = (m >= OPEN_MIN) & (m < OPEN_MIN + minutes)
    after = (m >= OPEN_MIN + minutes) & (m < CLOSE_MIN)
    t = pd.DataFrame({"d": day, "h": df["High"].where(in_or), "l": df["Low"].where(in_or)}, index=df.index)
    g = t.groupby("d")
    hi, lo = g["h"].transform("max"), g["l"].transform("min")
    return pd.DataFrame({"or_high": hi.where(after), "or_low": lo.where(after)})


def premarket_levels(df: pd.DataFrame) -> pd.DataFrame:
    """Pre-market (04:00-09:30 New York) high / low, shown from the regular open on."""
    _, day, m = _ny(df)
    pre = (m >= PRE_MIN) & (m < OPEN_MIN)
    t = pd.DataFrame({"d": day, "h": df["High"].where(pre), "l": df["Low"].where(pre)}, index=df.index)
    hi, lo = t.groupby("d")["h"].transform("max"), t.groupby("d")["l"].transform("min")
    reg = regular(df)
    return pd.DataFrame({"pm_high": hi.where(reg), "pm_low": lo.where(reg)})


def session_extremes(df: pd.DataFrame) -> pd.DataFrame:
    """Running regular-session high / low including the current bar."""
    _, day, _ = _ny(df)
    reg = regular(df)
    h, l = df["High"].where(reg), df["Low"].where(reg)
    out = pd.DataFrame({"sess_high": h.groupby(day).cummax(), "sess_low": l.groupby(day).cummin()})
    return out.where(pd.Series(reg, index=df.index), axis=0)


def gap_pct(df: pd.DataFrame) -> pd.Series:
    """Today's regular open vs the previous session's regular close, in %; on every regular bar of the day."""
    _, day, _ = _ny(df)
    reg = regular(df)
    r = df[reg]
    rd = pd.Index(day[reg])
    first_open = r["Open"].groupby(rd).first()
    last_close = r["Close"].groupby(rd).last()
    g = (first_open / last_close.shift(1) - 1) * 100
    return pd.Series(pd.Index(day).map(g), index=df.index).where(reg)


def rvol(df: pd.DataFrame, tf: str = "15m", lookback: int = 20) -> pd.DataFrame:
    return rvol_time_of_day(df, tf, lookback).reindex(df.index)


# ---------------- daily bars
def trend(close: pd.Series, n: int = 20) -> pd.Series:
    """+1 above its n-day average, -1 below (NaN until n closes)."""
    ma = close.rolling(n).mean()
    return np.sign(close - ma).where(ma.notna())


def relative_strength(close: pd.Series, bench: pd.Series, n: int = 63) -> pd.Series:
    b = bench.reindex(close.index).ffill()
    return close.pct_change(n) - b.pct_change(n)


def from_high_pct(close: pd.Series, n: int = 252) -> pd.Series:
    """% below the n-day high of closes (0 = at the high)."""
    return (close / close.rolling(n, min_periods=n).max() - 1) * 100


def range_compression(df: pd.DataFrame, short: int = 10, long: int = 50) -> pd.Series:
    """Range of the last `short` days / average daily range of the last `long` days."""
    rng = df["High"].rolling(short).max() - df["Low"].rolling(short).min()
    avg = (df["High"] - df["Low"]).rolling(long).mean()
    return rng / (avg * short)


def breadth(closes: pd.DataFrame, n: int = 50) -> pd.Series:
    """% of columns (members) closing above their n-day average; members without n closes are left out."""
    ma = closes.rolling(n).mean()
    above = (closes > ma).where(ma.notna())
    return above.mean(axis=1) * 100

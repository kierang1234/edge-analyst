"""Indicators for the decision engine: one implementation each, on closed bars, each value using only bars up to it.

Every function takes a DataFrame with Open/High/Low/Close/Volume (oldest first) and returns a Series aligned to it.
"""
from __future__ import annotations

import numpy as np
import pandas as pd


def ema(s: pd.Series, n: int) -> pd.Series:
    return s.ewm(span=n, adjust=False).mean()


def true_range(df: pd.DataFrame) -> pd.Series:
    c = df["Close"].shift()
    return pd.concat([df["High"] - df["Low"], (df["High"] - c).abs(), (df["Low"] - c).abs()], axis=1).max(axis=1)


def atr(df: pd.DataFrame, n: int = 14) -> pd.Series:
    """Wilder's ATR."""
    return true_range(df).ewm(alpha=1 / n, adjust=False, min_periods=n).mean()


def atr_percentile(df: pd.DataFrame, n: int = 14, lookback: int = 100) -> pd.Series:
    """Where today's ATR sits among the last `lookback` values, 0-100."""
    a = atr(df, n)
    return a.rolling(lookback, min_periods=20).apply(lambda w: 100 * (w[:-1] < w[-1]).mean() if len(w) > 1 else np.nan, raw=True)


def adx(df: pd.DataFrame, n: int = 14) -> pd.DataFrame:
    """Wilder's ADX with +DI / -DI."""
    up, dn = df["High"].diff(), -df["Low"].diff()
    plus = pd.Series(np.where((up > dn) & (up > 0), up, 0.0), index=df.index)
    minus = pd.Series(np.where((dn > up) & (dn > 0), dn, 0.0), index=df.index)
    tr = true_range(df).ewm(alpha=1 / n, adjust=False, min_periods=n).mean()
    pdi = 100 * plus.ewm(alpha=1 / n, adjust=False, min_periods=n).mean() / tr
    mdi = 100 * minus.ewm(alpha=1 / n, adjust=False, min_periods=n).mean() / tr
    dx = 100 * (pdi - mdi).abs() / (pdi + mdi).replace(0, np.nan)
    return pd.DataFrame({"adx": dx.ewm(alpha=1 / n, adjust=False, min_periods=n).mean(), "pdi": pdi, "mdi": mdi})


def rsi(s: pd.Series, n: int = 14) -> pd.Series:
    d = s.diff()
    up = d.clip(lower=0).ewm(alpha=1 / n, adjust=False, min_periods=n).mean()
    dn = (-d.clip(upper=0)).ewm(alpha=1 / n, adjust=False, min_periods=n).mean()
    out = 100 - 100 / (1 + up / dn.replace(0, np.nan))
    return out.where(~((dn == 0) & up.notna()), 100.0)  # no down moves at all: RSI is 100


def stoch_rsi(s: pd.Series, rsi_n: int = 14, stoch_n: int = 14, k: int = 3, d: int = 3) -> pd.DataFrame:
    r = rsi(s, rsi_n)
    lo, hi = r.rolling(stoch_n).min(), r.rolling(stoch_n).max()
    raw = 100 * (r - lo) / (hi - lo).replace(0, np.nan)
    kk = raw.rolling(k).mean()
    return pd.DataFrame({"k": kk, "d": kk.rolling(d).mean()})


def macd_hist(s: pd.Series, fast: int = 12, slow: int = 26, sig: int = 9) -> pd.Series:
    m = ema(s, fast) - ema(s, slow)
    return m - ema(m, sig)


def roc(s: pd.Series, n: int = 10) -> pd.Series:
    return s / s.shift(n) - 1


def bollinger_width(s: pd.Series, n: int = 20, k: float = 2.0) -> pd.DataFrame:
    mid = s.rolling(n).mean()
    sd = s.rolling(n).std(ddof=0)
    up, lo = mid + k * sd, mid - k * sd
    return pd.DataFrame({"mid": mid, "upper": up, "lower": lo, "width": (up - lo) / mid})


def percentile_rank(s: pd.Series, lookback: int = 100) -> pd.Series:
    return s.rolling(lookback, min_periods=20).apply(lambda w: 100 * (w[:-1] < w[-1]).mean() if len(w) > 1 else np.nan, raw=True)


def signed_volume(df: pd.DataFrame) -> pd.Series:
    """Estimated buy-minus-sell volume per bar from where the bar closed in its range (an estimate from OHLCV, not the tape)."""
    rng = (df["High"] - df["Low"]).replace(0, np.nan)
    loc = ((df["Close"] - df["Low"]) - (df["High"] - df["Close"])) / rng
    flat = np.sign(df["Close"].diff()).fillna(0)
    return (loc.fillna(flat) * df["Volume"].fillna(0)).astype(float)


def obv(df: pd.DataFrame) -> pd.Series:
    return (np.sign(df["Close"].diff()).fillna(0) * df["Volume"].fillna(0)).cumsum()


def session_vwap(df: pd.DataFrame, session_key: pd.Series) -> pd.Series:
    """VWAP restarting each session (session_key labels each bar's session). Without volume: typical-price average."""
    tp = (df["High"] + df["Low"] + df["Close"]) / 3
    v = df["Volume"].fillna(0)
    has_vol = v.groupby(session_key).transform("sum") > 0
    w = v.where(has_vol, 1.0)
    return (tp * w).groupby(session_key).cumsum() / w.groupby(session_key).cumsum()


def swings(df: pd.DataFrame, k: int = 3) -> tuple:
    """Confirmed pivot highs and lows: a bar is a pivot once k later bars exist (no look-ahead at the last k bars)."""
    h, l = df["High"], df["Low"]
    hi = h[(h == h.rolling(2 * k + 1, center=True).max())].dropna()
    lo = l[(l == l.rolling(2 * k + 1, center=True).min())].dropna()
    return hi, lo


def structure(df: pd.DataFrame, k: int = 3) -> int:
    """+1 higher highs and higher lows, -1 lower highs and lower lows, 0 mixed (last two confirmed swings)."""
    hi, lo = swings(df, k)
    if len(hi) < 2 or len(lo) < 2:
        return 0
    hh, hl = hi.iloc[-1] > hi.iloc[-2], lo.iloc[-1] > lo.iloc[-2]
    return 1 if hh and hl else -1 if (not hh and not hl) else 0

"""Bars for the harness: completed bars from data/bars.db, with the derived columns every plug-in shares.

Daily frames: index = the session date (UTC midnight). Intraday frames: regular session only, UTC bar-open index, plus NY date,
time of day (minutes), the day's open, the previous close, VWAP, ATR, and the PREVIOUS completed day's daily ATR / SMA200 (never
today's, which isn't known until the close).
"""
from __future__ import annotations

from functools import lru_cache

import numpy as np
import pandas as pd

from quantscreen.data.store import BarStore

GROUPS = {
    "indices": ["QQQ", "SPY", "DIA", "IWM"],
    "commod_etf": ["GLD", "SLV", "USO", "UNG"],
    "commod_fut": ["GC=F", "CL=F"],
    "fx": ["EURUSD=X"],
    "spy_qqq": ["SPY", "QQQ"],
    "gold_fut": ["GC=F"],
}


def stocks() -> list:
    from quantscreen.data.universe import NASDAQ100_LIQUID
    return list(NASDAQ100_LIQUID)


def us_large() -> list:
    from pathlib import Path
    f = Path(__file__).resolve().parents[2] / "backtests" / "universe" / "us_large_frozen.csv"
    return list(pd.read_csv(f)["ticker"])


def members(group: str) -> list:
    if group == "stocks":
        return stocks()
    if group == "us_large":
        return us_large()
    return GROUPS[group]


_S = None


def store() -> BarStore:
    global _S
    _S = _S or BarStore()
    return _S


def atr(h, l, c, n: int = 14) -> np.ndarray:
    pc = np.r_[np.nan, c[:-1]]
    tr = np.nanmax(np.vstack([h - l, np.abs(h - pc), np.abs(l - pc)]), axis=0)
    return pd.Series(tr).rolling(n, min_periods=n).mean().to_numpy()


def rsi(c: np.ndarray, n: int) -> np.ndarray:
    d = np.diff(c, prepend=np.nan)
    up = pd.Series(np.where(d > 0, d, 0.0)).ewm(alpha=1 / n, adjust=False).mean()
    dn = pd.Series(np.where(d < 0, -d, 0.0)).ewm(alpha=1 / n, adjust=False).mean()
    rs = up / dn.replace(0, np.nan)
    out = (100 - 100 / (1 + rs)).to_numpy()
    out[:n] = np.nan
    return out


@lru_cache(maxsize=64)
def daily(symbol: str) -> pd.DataFrame:
    df = store().load(symbol, "1d", "yahoo")
    if df.empty:
        return df
    df = df[(df["High"] > df["Low"]) & (df["Close"] > 0)].copy()
    df.index = df.index.normalize()
    df = df[~df.index.duplicated(keep="last")]
    h, l, c = (df[k].to_numpy(float) for k in ("High", "Low", "Close"))
    df["atr"] = atr(h, l, c)
    for n in (5, 20, 100, 200):
        df[f"sma{n}"] = df["Close"].rolling(n, min_periods=n).mean()
    df["ema20"] = df["Close"].ewm(span=20, adjust=False).mean()
    df["rsi2"], df["rsi3"] = rsi(c, 2), rsi(c, 3)
    df["ret126"], df["ret252"] = df["Close"].pct_change(126), df["Close"].pct_change(252)
    df["vol20"] = df["Volume"].rolling(20, min_periods=20).mean()
    return df


@lru_cache(maxsize=64)
def intraday(symbol: str, tf: str = "15m", provider: str = "alpaca", regular_only: bool = True) -> pd.DataFrame:
    df = store().load(symbol, tf, provider)
    if df.empty:
        return df
    df = df[((df["Session"] == "regular") | (not regular_only)) & (df["High"] >= df["Low"])].copy()
    df = df[~df.index.duplicated(keep="last")]
    ny = df.index.tz_convert("America/New_York")
    df["date"] = pd.to_datetime(ny.date)
    df["tod"] = ny.hour * 60 + ny.minute
    df["hour_et"] = ny.hour
    g = df.groupby("date")
    df["day_open"] = g["Open"].transform("first")
    day_close = g["Close"].last()
    df["prev_close"] = df["date"].map(day_close.shift(1))
    tp = (df["High"] + df["Low"] + df["Close"]) / 3
    pv = (tp * df["Volume"]).groupby(df["date"]).cumsum()
    vv = df["Volume"].groupby(df["date"]).cumsum()
    df["vwap"] = (pv / vv.replace(0, np.nan)).to_numpy()
    h, l, c = (df[k].to_numpy(float) for k in ("High", "Low", "Close"))
    df["atr_bar"] = atr(h, l, c)
    df["bar_n"] = g.cumcount()
    # RVOL at this time of day over the previous 20 sessions (same bar number)
    vol = df.pivot_table(index="date", columns="tod", values="Volume", aggfunc="sum")
    base = vol.rolling(20, min_periods=10).mean().shift(1)
    key = base.stack()
    df["rvol"] = df["Volume"].to_numpy() / pd.Series(list(zip(df["date"], df["tod"]))).map(key.to_dict()).to_numpy()
    d = daily_for(symbol)
    if not d.empty:
        prev = d[["atr", "sma200", "Close", "High", "Low"]].shift(1)  # the previous completed session's values
        prev.columns = ["datr", "dsma200", "dprev_close", "pdh", "pdl"]
        prev.index = prev.index.tz_localize(None) if prev.index.tz is not None else prev.index
        df = df.join(prev, on="date")
    return df


def daily_for(symbol: str) -> pd.DataFrame:
    """Daily bars for an intraday proxy (the same ETF from Yahoo)."""
    return daily(symbol)


@lru_cache(maxsize=4)
def context() -> pd.DataFrame:
    """Per-session context from COMPLETED daily bars, shifted so a row dated D holds what was known before D's open."""
    q = daily("QQQ")
    v, v3 = daily("^VIX"), daily("^VIX3M")
    ctx = pd.DataFrame(index=q.index)
    ctx["qqq_up"] = (q["Close"] > q["sma200"]).astype(float).where(q["sma200"].notna())
    ctx["vix"] = v["Close"].reindex(ctx.index)
    ctx["vix_ratio"] = (v["Close"] / v3["Close"]).reindex(ctx.index)
    return ctx.shift(1)


def four_hour(symbol: str) -> pd.DataFrame:
    """4h bars from completed Alpaca 1h regular-session bars: 09:30-13:30 and 13:30-16:00 New York."""
    h = intraday(symbol, "1h", "alpaca")
    if h.empty:
        return h
    blk = np.where(h["tod"] < 13 * 60 + 30, 0, 1)
    key = [h["date"], blk]
    g = h.groupby(key)
    out = pd.DataFrame({"Open": g["Open"].first(), "High": g["High"].max(), "Low": g["Low"].min(), "Close": g["Close"].last(),
                        "Volume": g["Volume"].sum(), "ts": g.apply(lambda x: x.index[0])})
    out = out.reset_index(drop=True).set_index("ts").sort_index()
    out.index.name = "ts_utc"
    ny = out.index.tz_convert("America/New_York")
    out["date"] = pd.to_datetime(ny.date)
    out["tod"] = ny.hour * 60 + ny.minute
    out["hour_et"] = ny.hour
    hh, ll, cc = (out[k].to_numpy(float) for k in ("High", "Low", "Close"))
    out["atr_bar"] = atr(hh, ll, cc)
    return out

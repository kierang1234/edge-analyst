"""Ticker tape and watchlist quotes for the terminal site (DESIGN.md, 7 Dec 2026). Descriptive only: nothing here changes a card,
a gate or an alert.

One Yahoo daily history call per market (cached 2 minutes, one fetch at a time). Not yf.download: it shares one result table
between parallel downloads, and on 7 Dec 2026 a dashboard loading at the same time dropped 8 of the 12 markets. The last row may be today's running bar: its close is the latest
(delayed) price; the change is against the last COMPLETED daily close. Volume vs average = the last completed session's volume over
the mean of the 20 completed sessions before it (None when Yahoo has no volume, e.g. FX). Prices are about 15 minutes delayed.
"""
from __future__ import annotations

import threading
import time

import pandas as pd

TAPE = {"US100": "^NDX", "NQ": "NQ=F", "US500": "^GSPC", "US30": "^DJI", "VIX": "^VIX", "DXY": "DX-Y.NYB", "OIL": "CL=F",
        "GOLD": "GC=F", "DE40": "^GDAXI", "UK100": "^FTSE", "EURUSD": "EURUSD=X", "GBPUSD": "GBPUSD=X"}
WATCH = ("US100", "US500", "US30", "DE40", "UK100", "GOLD", "OIL", "EURUSD", "GBPUSD")  # the CFD markets the site trades
TTL_S = 120
_CACHE: dict = {}
_LOCK = threading.Lock()


def _fetch(symbol: str) -> pd.DataFrame:
    import yfinance as yf
    return yf.Ticker(symbol).history(period="2mo", interval="1d", auto_adjust=True)[["Close", "Volume"]]


def _completed(idx: pd.DatetimeIndex, now_ny: pd.Timestamp) -> pd.Series:
    """True for daily bars that are finished: dated before today (New York), or today after 17:00 New York."""
    d = pd.to_datetime(idx).tz_localize(None).normalize() if getattr(idx, "tz", None) is not None else pd.to_datetime(idx).normalize()
    today = now_ny.tz_localize(None).normalize()
    return pd.Series((d < today) | ((d == today) & (now_ny.hour >= 17)), index=idx)


def quote(df: pd.DataFrame, now_ny: pd.Timestamp) -> dict | None:
    """One market's quote from its daily OHLCV frame (index dates, columns Close/Volume)."""
    df = df.dropna(subset=["Close"])
    if df.empty:
        return None
    done = _completed(df.index, now_ny)
    comp = df[done.to_numpy()]
    if comp.empty:
        return None
    last = float(df["Close"].iloc[-1])
    prev = float(comp["Close"].iloc[-1]) if not bool(done.iloc[-1]) else (float(comp["Close"].iloc[-2]) if len(comp) > 1 else None)
    out = {"last": round(last, 5 if last < 10 else 2), "prev_close": None if prev is None else round(prev, 5 if prev < 10 else 2),
           "chg_pct": None if not prev else round((last / prev - 1) * 100, 2), "as_of": str(pd.Timestamp(df.index[-1]).date()),
           "running": not bool(done.iloc[-1]), "vol_ratio": None}
    v = comp["Volume"] if "Volume" in comp else None
    if v is not None and len(v) >= 21 and float(v.iloc[-21:-1].mean() or 0) > 0 and float(v.iloc[-1] or 0) > 0:
        out["vol_ratio"] = round(float(v.iloc[-1] / v.iloc[-21:-1].mean()), 2)
    return out


def build(fetch=_fetch, now: float | None = None) -> dict:
    now_ny = pd.Timestamp(now or time.time(), unit="s", tz="UTC").tz_convert("America/New_York")
    rows, missing = [], []
    for name, sym in TAPE.items():
        try:
            q = quote(fetch(sym), now_ny)
        except Exception:
            q = None
        if q is None:
            missing.append(name)
            continue
        rows.append({"market": name, "symbol": sym, **q})
    from .data.sessions import special_days
    return {"special_days": special_days(now_ny), "rows": rows, "watch": list(WATCH), "missing": missing, "source": "Yahoo Finance daily bars",
            "delay": "about 15 minutes delayed", "made_utc": pd.Timestamp(now or time.time(), unit="s", tz="UTC").isoformat(timespec="seconds"),
            "note": "Change is against the last completed daily close. Volume vs average: the last completed session against the 20 before it."}


def tape(force: bool = False) -> dict:
    with _LOCK:
        hit = _CACHE.get("tape")
        if hit and not force and time.time() - hit[0] < TTL_S:
            return hit[1]
        out = build()
        _CACHE["tape"] = (time.time(), out)
        return out

"""Live tick for the dashboards: the latest 1-minute bars, price, volume and estimated
buy/sell flow, fetched fresh (a few seconds' memo, not the minutes-long cache the
analysis uses). The browser polls this every 10-20 seconds.

Freshness depends on the exchange: US stocks, crypto and FX come through close to
real time; CME futures (NQ, ES, GC, CL...) are delayed about 10 minutes on Yahoo.
"""
from __future__ import annotations

import threading
import time

import pandas as pd
import yfinance as yf

from .flow import _signed_volume

_MEMO: dict = {}  # yahoo symbol -> (fetched_at, bars)
_LOCK = threading.Lock()
MEMO_S = 8


def bars_1m(symbol: str) -> pd.DataFrame:
    """Today's 1-minute bars (2 days for 24h markets that just rolled), cached for MEMO_S seconds."""
    with _LOCK:
        hit = _MEMO.get(symbol)
        if hit and time.time() - hit[0] < MEMO_S:
            return hit[1]
    tk = yf.Ticker(symbol)
    df = tk.history(period="2d", interval="1m", auto_adjust=True)
    if df is None or df.empty:
        raise ValueError(f"No live data for {symbol}")
    df = df[["Open", "High", "Low", "Close", "Volume"]].dropna(subset=["Close"]).copy()
    # The quote in the same response can be newer than the last finished 1-minute bar: fold it in
    meta = getattr(tk, "history_metadata", None) or {}
    q, qt = meta.get("regularMarketPrice"), meta.get("regularMarketTime")
    df.attrs["quote_time"] = int(qt) if qt else int(df.index[-1].timestamp()) + 60
    if q and qt and qt >= df.index[-1].timestamp():
        i = df.index[-1]
        df.loc[i, "Close"] = q
        df.loc[i, "High"] = max(df.loc[i, "High"], q)
        df.loc[i, "Low"] = min(df.loc[i, "Low"], q)
    with _LOCK:
        _MEMO[symbol] = (time.time(), df)
        if len(_MEMO) > 200:
            for k in sorted(_MEMO, key=lambda k: _MEMO[k][0])[:50]:
                _MEMO.pop(k, None)
    return df


def _flow(df: pd.DataFrame, n: int) -> dict:
    """Last n bars that have volume (the bar still forming often reports none yet)."""
    df = df[df["Volume"] > 0]
    t = df.iloc[-n:]
    v = float(t["Volume"].sum())
    if v <= 0:
        return {"volume": 0, "delta_pct": None}
    d = float(_signed_volume(t).sum())
    return {"volume": v, "delta": d, "delta_pct": round(d / v * 100, 1)}


def live_tick(price_feed: str, shift: float = 0.0, flow_feed: str | None = None, invert: bool = False,
              n_bars: int = 90) -> dict:
    """price_feed: where the dashboard's price comes from; shift: added to its prices (futures basis
    and/or broker offset). flow_feed: where volume comes from when the price feed has none."""
    px = bars_1m(price_feed)
    now = pd.Timestamp.now(tz="UTC")
    last_t = px.index[-1]
    age_s = max(0.0, now.timestamp() - px.attrs.get("quote_time", last_t.timestamp() + 60))
    vol = px
    if flow_feed and flow_feed != price_feed:
        try:
            vol = bars_1m(flow_feed)
            if invert:
                vol = vol.assign(Open=1 / vol["Open"], High=1 / vol["Low"], Low=1 / vol["High"], Close=1 / vol["Close"])
        except Exception:
            vol = px
    has_vol = float(vol["Volume"].iloc[-30:].sum()) > 0
    tail = px.iloc[-n_bars:]
    d = 5 if float(tail["Close"].iloc[-1]) + shift < 5 else 2
    # Volume per bar from the flow feed, matched by minute
    vv = vol["Volume"].reindex(tail.index).fillna(0) if vol is not px else tail["Volume"]
    dd = _signed_volume(vol).reindex(tail.index).fillna(0) if vol is not px else _signed_volume(tail)
    out_bars = [{"t": int(t.timestamp()), "o": round(float(r.Open) + shift, d), "h": round(float(r.High) + shift, d),
                 "l": round(float(r.Low) + shift, d), "c": round(float(r.Close) + shift, d),
                 "v": float(v), "delta": float(x)}
                for t, r, v, x in zip(tail.index, tail.itertuples(), vv, dd)]
    session = px[px.index.date == last_t.date()]
    sv = vol[vol.index.date == vol.index[-1].date()] if has_vol else session
    tp = (sv["High"] + sv["Low"] + sv["Close"]) / 3
    vwap_raw = float((tp * sv["Volume"]).sum() / sv["Volume"].sum()) if has_vol and sv["Volume"].sum() > 0 else float(tp.mean())
    if vol is not px and len(sv):  # flow feed differs (futures): carry its VWAP onto the price feed's level
        vwap_raw += float(px["Close"].iloc[-1]) - float(sv["Close"].iloc[-1])
    return {
        "price": round(float(px["Close"].iloc[-1]) + shift, d), "t": int(last_t.timestamp()),
        "age_s": round(age_s), "quote_time": int(px.attrs.get("quote_time", 0)), "feed": price_feed, "flow_feed": flow_feed or price_feed, "has_volume": has_vol,
        "session_high": round(float(session["High"].max()) + shift, d), "session_low": round(float(session["Low"].min()) + shift, d),
        "session_open": round(float(session["Open"].iloc[0]) + shift, d), "vwap": round(vwap_raw + shift, d),
        "flow": {"1m": _flow(vol, 1), "5m": _flow(vol, 5), "15m": _flow(vol, 15), "60m": _flow(vol, 60)} if has_vol else {},
        "bars": out_bars,
        "server_time": int(time.time()),
    }


def rvol_now(daily: pd.DataFrame, today_volume: float) -> float | None:
    """Today's volume so far vs the 20-day average, projected to a full session (stocks)."""
    try:
        avg = float(daily["Volume"].iloc[-21:-1].mean())
        now = pd.Timestamp.now(tz="America/New_York")
        frac = (now - now.normalize() - pd.Timedelta(hours=9, minutes=30)) / pd.Timedelta(hours=6, minutes=30)
        frac = max(0.05, min(1.0, float(frac)))
        return round(today_volume / max(frac ** 0.7, 0.2) / avg, 2) if avg else None
    except Exception:
        return None


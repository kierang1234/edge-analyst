"""Regime per timeframe, and the factor groups (each one score from -1 to +1; + = bullish).

Indicators that measure the same thing are averaged inside their group, so a trend counts once, not five times.
Volatility and catalysts have no direction: they are reported and used by the hard rules, not added to the score.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from . import indicators as ind

ET = "America/New_York"


def _sgn(x) -> float:
    return 0.0 if x is None or (isinstance(x, float) and np.isnan(x)) else float(np.sign(x))


def _mean(xs: list) -> float:
    xs = [x for x in xs if x is not None and not np.isnan(x)]
    return round(float(np.clip(np.mean(xs), -1, 1)), 3) if xs else 0.0


def regime(df: pd.DataFrame, p: dict) -> dict:
    """Trending up / Trending down / Range / High-volatility chop, from ADX, EMA 20/50 stack and slope, ATR percentile."""
    if df is None or len(df) < 60:
        return {"regime": "unknown", "why": f"only {0 if df is None else len(df)} bars"}
    pi, pr = p["indicators"], p["regime"]
    c = df["Close"]
    ef, es = ind.ema(c, pi["ema_fast"]), ind.ema(c, pi["ema_slow"])
    slope = float(ef.iloc[-1] / ef.iloc[-6] - 1)
    a = ind.adx(df, pi["adx"]).iloc[-1]
    ap = float(ind.atr_percentile(df, pi["atr"], pi["percentile_lookback"]).iloc[-1])
    adx_v = float(a["adx"]) if not np.isnan(a["adx"]) else 0.0
    up = ef.iloc[-1] > es.iloc[-1] and slope > 0
    dn = ef.iloc[-1] < es.iloc[-1] and slope < 0
    if adx_v >= pr["adx_trend"] and up:
        r = "trending up"
    elif adx_v >= pr["adx_trend"] and dn:
        r = "trending down"
    elif ap >= pr["atr_pct_chop"] and adx_v < pr["adx_trend"]:
        r = "high-volatility chop"
    else:
        r = "range"
    return {"regime": r, "adx": round(adx_v, 1), "atr_pct": None if np.isnan(ap) else round(ap), "ema_slope_pct": round(100 * slope, 3),
            "ema_fast_above_slow": bool(ef.iloc[-1] > es.iloc[-1])}


def trend_group(d: pd.DataFrame, h: pd.DataFrame, p: dict) -> dict:
    pi = p["indicators"]
    parts = {}
    if d is not None and len(d) >= 60:
        cd = d["Close"]
        parts["daily EMA 20 vs 50"] = _sgn(ind.ema(cd, pi["ema_fast"]).iloc[-1] - ind.ema(cd, pi["ema_slow"]).iloc[-1])
        if len(d) >= pi["ema_long"]:
            parts["daily close vs EMA 200"] = _sgn(cd.iloc[-1] - ind.ema(cd, pi["ema_long"]).iloc[-1])
    if h is not None and len(h) >= 60:
        ch = h["Close"]
        ef = ind.ema(ch, pi["ema_fast"])
        parts["1h EMA 20 vs 50"] = _sgn(ef.iloc[-1] - ind.ema(ch, pi["ema_slow"]).iloc[-1])
        parts["1h EMA 20 slope"] = _sgn(ef.iloc[-1] - ef.iloc[-6])
        parts["1h structure"] = float(ind.structure(h, pi["swing_k"]))
        a = ind.adx(h, pi["adx"]).iloc[-1]
        parts["1h ADX direction"] = _sgn(a["pdi"] - a["mdi"]) if a["adx"] >= p["regime"]["adx_trend"] else 0.0
    return {"score": _mean(list(parts.values())), "parts": parts}


def momentum_group(t: pd.DataFrame, p: dict) -> dict:
    pi, ps = p["indicators"], p["setups"]
    c = t["Close"]
    r = ind.rsi(c, pi["rsi"]).iloc[-1]
    st = ind.stoch_rsi(c, *pi["stoch_rsi"])
    k, dd, k1, d1 = st["k"].iloc[-1], st["d"].iloc[-1], st["k"].iloc[-2], st["d"].iloc[-2]
    cross_up, cross_dn = k > dd and k1 <= d1, k < dd and k1 >= d1
    if cross_up and min(k, k1) < ps["stoch_low"]:
        s = 1.0
    elif cross_dn and max(k, k1) > ps["stoch_high"]:
        s = -1.0
    else:
        s = 0.5 * _sgn(k - dd)
    parts = {"RSI": float(np.clip((r - 50) / 20, -1, 1)) if not np.isnan(r) else 0.0, "Stochastic RSI": s,
             "MACD histogram": _sgn(ind.macd_hist(c).iloc[-1]), "rate of change": _sgn(ind.roc(c, pi["roc"]).iloc[-1])}
    return {"score": _mean(list(parts.values())), "parts": parts, "stoch_k": None if np.isnan(k) else round(float(k), 1),
            "stoch_d": None if np.isnan(dd) else round(float(dd), 1), "stoch_cross_up_from_low": bool(cross_up and min(k, k1) < ps["stoch_low"]),
            "stoch_cross_down_from_high": bool(cross_dn and max(k, k1) > ps["stoch_high"]), "rsi": None if np.isnan(r) else round(float(r), 1)}


def volume_group(t: pd.DataFrame, vwap: pd.Series, rvol: float | None) -> dict:
    sv = ind.signed_volume(t).iloc[-8:].sum()
    ob = ind.obv(t)
    parts = {"price vs VWAP": _sgn(t["Close"].iloc[-1] - vwap.iloc[-1]), "estimated buy/sell volume (8 bars)": _sgn(sv),
             "OBV slope (8 bars)": _sgn(ob.iloc[-1] - ob.iloc[-9]) if len(ob) > 9 else 0.0}
    if t["Volume"].iloc[-30:].sum() <= 0:  # indices and FX often carry no volume on the feed
        parts = {"price vs VWAP": parts["price vs VWAP"]}
    return {"score": _mean(list(parts.values())), "parts": parts, "rvol": rvol,
            "note": "Volume split by where each bar closed in its range: an estimate from OHLCV bars, not the tape"}


def structure_group(price: float, lv: dict, h: pd.DataFrame, p: dict) -> dict:
    parts = {}
    pdh, pdl = lv.get("pdh"), lv.get("pdl")
    if pdh and pdl and pdh > pdl:
        loc = (price - pdl) / (pdh - pdl)
        parts["prior-day range"] = 1.0 if price > pdh else -1.0 if price < pdl else float(np.clip(2 * loc - 1, -1, 1)) * 0.5
    hi, lo = ind.swings(h, p["indicators"]["swing_k"]) if h is not None and len(h) > 20 else (pd.Series(dtype=float), pd.Series(dtype=float))
    if len(hi) and len(lo):
        parts["1h swing break"] = 1.0 if price > hi.iloc[-1] else -1.0 if price < lo.iloc[-1] else 0.0
    return {"score": _mean(list(parts.values())), "parts": parts}


def context_group(ctx: dict, symbol_bars: pd.DataFrame | None, is_stock: bool) -> dict:
    parts, info = {}, {}
    q = ctx.get("QQQ")
    if q is not None and len(q) >= 60:
        cq = q["Close"]
        parts["QQQ trend (EMA 20 vs 50)"] = _sgn(ind.ema(cq, 20).iloc[-1] - ind.ema(cq, 50).iloc[-1])
        info["qqq_5d_pct"] = round(100 * float(cq.iloc[-1] / cq.iloc[-6] - 1), 2)
    v = ctx.get("^VIX")
    if v is not None and len(v) >= 2:
        chg = float(v["Close"].iloc[-1] / v["Close"].iloc[-2] - 1)
        parts["VIX change"] = -1.0 if chg > 0.05 else 1.0 if chg < -0.05 else 0.0
        info["vix"] = round(float(v["Close"].iloc[-1]), 2)
        info["vix_chg_pct"] = round(100 * chg, 1)
    if is_stock and symbol_bars is not None and q is not None and len(symbol_bars) > 21 and len(q) > 21:
        rs = float(symbol_bars["Close"].iloc[-1] / symbol_bars["Close"].iloc[-21] - q["Close"].iloc[-1] / q["Close"].iloc[-21])
        parts["relative strength vs QQQ (20 sessions)"] = _sgn(rs)
        info["rs_vs_qqq_pct"] = round(100 * rs, 1)
    return {"score": _mean(list(parts.values())), "parts": parts, **info}


def volatility_info(t: pd.DataFrame, p: dict) -> dict:
    pi = p["indicators"]
    bb = ind.bollinger_width(t["Close"], *pi["bollinger"])
    wp = ind.percentile_rank(bb["width"], pi["percentile_lookback"])
    a = ind.atr(t, pi["atr"])
    ap = ind.atr_percentile(t, pi["atr"], pi["percentile_lookback"])
    return {"atr": round(float(a.iloc[-1]), 6), "atr_pct": None if np.isnan(ap.iloc[-1]) else round(float(ap.iloc[-1])),
            "bb_width_pct": None if np.isnan(wp.iloc[-1]) else round(float(wp.iloc[-1])),
            "squeeze": bool((wp.iloc[-6:-1] <= p["setups"]["squeeze_pct"]).any())}


DIRECTIONAL = ("trend", "momentum", "volume", "structure", "context")


def combine(groups: dict, weights: dict) -> float:
    w = sum(weights[g] for g in DIRECTIONAL)
    return round(sum(groups[g]["score"] * weights[g] for g in DIRECTIONAL) / w, 3) if w else 0.0


def aligned(groups: dict, side: int, thr: float) -> list:
    return [g for g in DIRECTIONAL if groups[g]["score"] * side >= thr]

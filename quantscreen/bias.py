"""Multi-timeframe market bias (1-hour, daily, weekly, monthly).

Each timeframe is scored -7..+7 from seven checks: price vs 21-EMA, 8/21 and
21/50 EMA stack, 21-EMA slope, MACD histogram, RSI regime, and swing structure
(higher highs + higher lows vs lower highs + lower lows).
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from .providers import YahooProvider

# Tested on 12 markets + 20 stocks (2y of 1H, full daily/weekly history): the weekly reading predicted
# the next 4-13 weeks modestly; daily barely; 1H not at all. Weights follow the evidence.
WEIGHTS = {"1H": 0.05, "Daily": 0.25, "Weekly": 0.45, "Monthly": 0.25}


def _label(score: float) -> str:
    if score >= 4:
        return "Strong Bullish"
    if score >= 2:
        return "Bullish"
    if score > -2:
        return "Neutral"
    if score > -4:
        return "Bearish"
    return "Strong Bearish"


def _rsi(c: pd.Series, n: int = 14) -> pd.Series:
    d = c.diff()
    up = d.clip(lower=0).ewm(alpha=1 / n, adjust=False).mean()
    dn = (-d.clip(upper=0)).ewm(alpha=1 / n, adjust=False).mean()
    return 100 - 100 / (1 + up / dn.replace(0, np.nan))


def _swings(h: pd.Series, l: pd.Series, k: int = 3):
    """Confirmed pivot highs/lows (k bars each side)."""
    hi = h[(h == h.rolling(2 * k + 1, center=True).max())].dropna()
    lo = l[(l == l.rolling(2 * k + 1, center=True).min())].dropna()
    return hi, lo


def score_frame(df: pd.DataFrame, name: str) -> dict:
    df = df.dropna(subset=["Close"])
    if len(df) < 30:
        return {"timeframe": name, "error": f"only {len(df)} bars"}
    c, h, l = df["Close"], df["High"], df["Low"]
    e8, e21 = c.ewm(span=8, adjust=False).mean(), c.ewm(span=21, adjust=False).mean()
    e50 = c.ewm(span=50, adjust=False).mean() if len(df) >= 60 else None
    macd = c.ewm(span=12, adjust=False).mean() - c.ewm(span=26, adjust=False).mean()
    hist = macd - macd.ewm(span=9, adjust=False).mean()
    rsi = _rsi(c)
    hi, lo = _swings(h, l)

    checks = []
    def add(cond_up, cond_dn, text_up, text_dn):
        pts = 1 if cond_up else (-1 if cond_dn else 0)
        checks.append({"points": pts, "note": text_up if pts > 0 else (text_dn if pts < 0 else "")})

    last = c.iloc[-1]
    add(last > e21.iloc[-1], last < e21.iloc[-1], "Price above 21-EMA", "Price below 21-EMA")
    add(e8.iloc[-1] > e21.iloc[-1], e8.iloc[-1] < e21.iloc[-1], "8-EMA over 21-EMA", "8-EMA under 21-EMA")
    if e50 is not None:
        add(e21.iloc[-1] > e50.iloc[-1], e21.iloc[-1] < e50.iloc[-1], "21-EMA over 50-EMA", "21-EMA under 50-EMA")
    slope = e21.iloc[-1] / e21.iloc[-6] - 1
    add(slope > 0.002, slope < -0.002, "21-EMA rising", "21-EMA falling")
    add(hist.iloc[-1] > 0, hist.iloc[-1] < 0, "MACD momentum positive", "MACD momentum negative")
    add(rsi.iloc[-1] > 55, rsi.iloc[-1] < 45, f"RSI {rsi.iloc[-1]:.0f} (bull regime)", f"RSI {rsi.iloc[-1]:.0f} (bear regime)")
    structure = "mixed"
    if len(hi) >= 2 and len(lo) >= 2:
        hh, hl = hi.iloc[-1] > hi.iloc[-2], lo.iloc[-1] > lo.iloc[-2]
        if hh and hl:
            structure = "higher highs & higher lows"
        elif not hh and not hl:
            structure = "lower highs & lower lows"
        add(hh and hl, (not hh) and (not hl), "Higher highs & higher lows", "Lower highs & lower lows")

    score = sum(x["points"] for x in checks)
    max_pts = len(checks)
    norm = score / max_pts * 7  # normalize to -7..+7 when a check is unavailable
    return {
        "timeframe": name,
        "bars": len(df),
        "as_of": str(df.index[-1])[:16],
        "close": round(float(last), 2),
        "score": round(norm, 1),
        "bias": _label(norm),
        "rsi": round(float(rsi.iloc[-1]), 1),
        "ema8": round(float(e8.iloc[-1]), 2),
        "ema21": round(float(e21.iloc[-1]), 2),
        "ema50": round(float(e50.iloc[-1]), 2) if e50 is not None else None,
        "structure": structure,
        "resistance": round(float(hi.iloc[-1]), 2) if len(hi) else None,
        "support": round(float(lo.iloc[-1]), 2) if len(lo) else None,
        "reasons": [x["note"] for x in checks if x["note"]],
    }


def _alignment(scores: dict) -> str:
    sign = {k: (1 if v >= 2 else (-1 if v <= -2 else 0)) for k, v in scores.items()}
    vals = set(sign.values())
    if vals == {1}:
        return "All timeframes aligned bullish"
    if vals == {-1}:
        return "All timeframes aligned bearish"
    longer = sign.get("Monthly", 0) or sign.get("Weekly", 0)
    shorter = sign.get("Daily", 0) or sign.get("1H", 0)
    if longer > 0 and shorter < 0:
        return "Short-term correction inside a long-term uptrend"
    if longer < 0 and shorter > 0:
        return "Short-term bounce inside a long-term downtrend"
    if longer > 0 and shorter >= 0:
        return "Long-term uptrend, short-term pausing"
    if longer < 0 and shorter <= 0:
        return "Long-term downtrend, short-term pausing"
    return "No clear trend on the higher timeframes (range-bound)"


def _resample(daily: pd.DataFrame, rule: str) -> pd.DataFrame:
    return daily.resample(rule).agg({"Open": "first", "High": "max", "Low": "min",
                                     "Close": "last", "Volume": "sum"}).dropna()


def multi_timeframe(symbol: str) -> dict:
    y = YahooProvider(symbol)
    daily = y.prices("max")
    daily.index = daily.index.tz_localize(None) if daily.index.tz is not None else daily.index
    # closed candles only (Phase 1): not the forming hour, today's daily bar before the close, this week or this month
    from .data.fresh import closed_daily, closed_intraday, closed_period
    now = pd.Timestamp.now(tz="UTC")
    daily = closed_daily(daily.tz_localize("America/New_York"), now).tz_localize(None)
    frames = {
        "1H": closed_intraday(y.prices("60d", "1h"), "1h", now),
        "Daily": daily.iloc[-500:],
        "Weekly": closed_period(_resample(daily, "W-FRI"), now).iloc[-300:],
        "Monthly": closed_period(_resample(daily, "ME"), now).iloc[-240:],
    }
    out = [score_frame(df, name) for name, df in frames.items()]
    valid = [f for f in out if "score" in f]
    w = sum(WEIGHTS[f["timeframe"]] for f in valid)
    overall = sum(f["score"] * WEIGHTS[f["timeframe"]] for f in valid) / w if w else 0.0
    alignment = _alignment({f["timeframe"]: f["score"] for f in valid})
    return {"overall_score": round(overall, 1), "overall_bias": _label(overall),
            "alignment": alignment, "timeframes": out}

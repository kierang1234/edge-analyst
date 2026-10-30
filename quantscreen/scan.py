"""Ranked scans: score every market (Trade) or stock (Invest) for today's setup
quality, with the reasons behind each score and a plan to draw on its chart.

The score (0-100) ranks how many things line up: trend agreement across
timeframes, momentum, room to the target, reward:risk, and whether the entry
is ready now. It is a ranking of setup quality, not a calibrated probability.
Only the Invest breakout pattern (V6/V8) has backtest numbers behind it.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from .bias import _resample, score_frame
from .flow import daily_indicators
from .providers import YahooProvider
from .screener import market_open_now, trade_levels

TRADE_UNIVERSE = ["US100", "US500", "US30", "US2000", "DE40", "UK100", "GOLD", "SILVER", "OIL",
                  "EURUSD", "GBPUSD", "USDJPY", "BTCUSD", "ETHUSD", "QQQ", "SPY"]
INVEST_UNIVERSE = ["NVDA", "AAPL", "MSFT", "AMZN", "GOOGL", "META", "AVGO", "TSLA", "AMD", "NFLX",
                   "COST", "LLY", "JPM", "V", "MA", "XOM", "ORCL", "CRM", "PLTR", "UBER",
                   "SHOP", "MU", "QCOM", "PANW", "CRWD", "COIN", "ARM", "ANET", "NOW", "INTC"]

# 60-day results from results/backtest_summary.csv (no stop): share of signals up after 60 sessions
BACKTEST_60D = {"V6": 63.5, "V8": 65.8, "baseline": 62.4}


def grade(score: float) -> str:
    return "A" if score >= 70 else "B" if score >= 55 else "C" if score >= 40 else "D"


def _clamp(x: float) -> int:
    return int(round(max(0.0, min(100.0, x))))


# ---------------------------------------------------------------- Trade (intraday)
def score_trade(p: dict) -> dict:
    """Score a trade pack (daytrade.trade_pack output) for today's setup quality."""
    b = p.get("bias") or {}
    htf, ltf = b.get("htf_score") or 0, b.get("ltf_score") or 0
    plan = p.get("plan") or {}
    side = plan.get("side", "long")
    sgn = 1 if side == "long" else -1
    tfs = [f for f in b.get("timeframes", []) if "score" in f]
    agree = sum(1 for f in tfs if f["score"] * sgn >= 2)
    against = sum(1 for f in tfs if f["score"] * sgn <= -2)
    ready = p.get("direction") in ("LONG", "SHORT")
    rr = plan.get("rr_tp1") or 0
    used = p.get("day_range_vs_atr") or 0
    atr15 = p.get("atr_15m") or 0
    stretch = (p["price"] - p["vwap"]) / atr15 if atr15 else 0
    age = p.get("data_age_min") or 0
    word = "bullish" if sgn > 0 else "bearish"

    pros, cons = [], []
    s = min(abs(htf) / 5, 1) * 30 if htf * sgn > 0 else 0
    if htf * sgn >= 2:
        pros.append(f"4H, 1H and daily trend {word} (score {htf:+.1f} of 7)")
    elif abs(htf) < 2:
        cons.append("No clear higher-timeframe trend: a breakout trade either way")
    else:
        cons.append("Counter-trend: the higher timeframes point the other way")
    if ltf * sgn > 0:
        s += min(abs(ltf) / 4, 1) * 15
        pros.append(f"5m and 15m momentum agree ({ltf:+.1f})")
    elif ltf * sgn < 0:
        s -= 10
        cons.append(f"5m and 15m momentum is against it right now ({ltf:+.1f})")
    s += agree / 7 * 15 - against / 7 * 10
    if agree >= 5:
        pros.append(f"{agree} of 7 timeframes line up {word}")
    if ready:
        s += 20
        pros.append(f"Entry ready now: price is {'above' if sgn > 0 else 'below'} VWAP with the trend")
    else:
        s += 5
        trig = plan.get("entry")
        cons.append(f"Not triggered yet: waits for a {'break above' if sgn > 0 else 'break below'} {trig}")
    s += min(rr / 3, 1) * 10
    if rr >= 2:
        pros.append(f"TP1 is {rr:.1f}R away (reward vs risk)")
    if used < 0.6:
        s += 10
        pros.append(f"Only {used:.0%} of the normal daily range used: room to move")
    elif used < 0.9:
        s += 5
    else:
        s -= 12 if used >= 1.2 else 5
        cons.append(f"{used:.0%} of the normal daily range already used: late in the move")
    if abs(stretch) > 2:
        s -= min(10 + (abs(stretch) - 2) * 4, 25)
        cons.append(f"Stretched {abs(stretch):.1f} ATR from VWAP: chasing risk, wait for a pullback")
    if age > 20:
        s -= 5
        cons.append(f"Market closed or feed delayed ({age:.0f} min old): re-check at the open")
    score = _clamp(s)
    return {"score": score, "grade": grade(score), "side": side, "ready": ready, "pros": pros, "cons": cons}


def trade_card(p: dict) -> dict:
    sc = score_trade(p)
    plan = p.get("plan") or {}
    s15 = (p.get("series") or {}).get("15m", [])[-110:]
    return {
        "symbol": p["symbol"], "name": p.get("name"), "kind": p.get("kind"), "price": p["price"],
        "direction": p.get("direction"), "lean": p.get("lean"), "why": p.get("why"),
        "htf_bias": (p.get("bias") or {}).get("htf_bias"), "ltf_bias": (p.get("bias") or {}).get("ltf_bias"),
        "vwap": p.get("vwap"), "plan": plan, "data_age_min": p.get("data_age_min"),
        "tf": "15m", "series": s15, **sc,
    }


# ---------------------------------------------------------------- Invest (daily swing)
def _short_levels(df: pd.DataFrame) -> dict:
    r = df.iloc[-1]
    entry = float(r["Close"])
    stop = max(float(r["ema20"]), float(df["High"].iloc[-10:].max())) + 0.25 * float(r["atr14"])
    stop = min(stop, entry * 1.12)
    risk = stop - entry
    return {"entry": round(entry, 2), "stop": round(stop, 2), "t1": round(entry - 2 * risk, 2),
            "t2": round(entry - 3.5 * risk, 2), "risk_pct": round(risk / entry * 100, 1)}


def invest_card(ticker: str) -> dict:
    px = YahooProvider(ticker).prices("2y")
    if px is None or len(px) < 120:
        raise ValueError("not enough price history")
    df = daily_indicators(px)
    d = df.index.tz_localize(None) if df.index.tz is not None else df.index
    dn = df.set_axis(d)
    daily_b = score_frame(dn, "Daily")
    weekly_b = score_frame(_resample(dn, "W-FRI"), "Weekly")
    ds, ws = daily_b.get("score", 0), weekly_b.get("score", 0)
    r, prev = df.iloc[-1], df.iloc[-2]
    c = float(r["Close"])
    rvol = float(r["rvol"]) if r["rvol"] == r["rvol"] else 0.0
    vol_note = "normal"
    if market_open_now() and df.index[-1].date() == pd.Timestamp.now(tz="America/New_York").date():
        # Today's bar is still forming: scale its volume up by the share of the session gone (front-loaded curve)
        now = pd.Timestamp.now(tz="America/New_York")
        frac = (now - now.normalize() - pd.Timedelta(hours=9, minutes=30)) / pd.Timedelta(hours=6, minutes=30)
        rvol /= max(0.2, min(1.0, float(frac) ** 0.7))
        vol_note = "normal (projected for the full day)"
    up_day = c > float(prev["Close"])
    high50 = c >= float(df["Close"].iloc[-50:].max())
    off_high = (c / float(r["high52w"]) - 1) * 100
    cmf = float(r["cmf20"]) if r["cmf20"] == r["cmf20"] else 0.0
    above = c > float(r["ema8"]) and c > float(r["ema20"])
    steep_down = c < float(r["ema20"]) < float(r["ema50"]) and float(df["ema20"].iloc[-1]) < float(df["ema20"].iloc[-6])
    trend = 0.6 * ds + 0.4 * ws
    side = "short" if trend <= -2 and steep_down else "long"
    sgn = 1 if side == "long" else -1
    word = "bullish" if sgn > 0 else "bearish"

    pros, cons = [], []
    s = min(max(trend * sgn, 0) / 5, 1) * 30
    if trend * sgn >= 2:
        pros.append(f"Daily and weekly trend {word} (daily {ds:+.1f}, weekly {ws:+.1f})")
    elif trend * sgn <= -2:
        cons.append("Trend is against this side")
    else:
        cons.append("No clear daily/weekly trend")
    if side == "long":
        if above:
            s += 15
            pros.append("Above the 8 and 20 EMA (your Phase 3 trend rule)")
        else:
            cons.append("Below the 8 or 20 EMA: wait for a reclaim")
        if high50:
            s += 12
            pros.append("New 50-day closing high: breakout")
        if -8 <= off_high <= 0:
            s += 8
            pros.append(f"{abs(off_high):.1f}% from the 52-week high: near highs, little overhead supply")
        elif off_high < -30:
            cons.append(f"{abs(off_high):.0f}% below the 52-week high")
        if steep_down:
            s -= 15
            cons.append("Steep downtrend (below a falling 20-EMA)")
    else:
        pros.append("Below a falling 20 and 50 EMA: sell-the-rally setup")
        s += 15
    if rvol >= 2 and (up_day if sgn > 0 else not up_day):
        s += min(rvol / 4, 1) * 15
        pros.append(f"Volume {rvol:.1f}x {vol_note} on a{'n up' if sgn > 0 else ' down'} day: big money involved")
    elif rvol >= 1.3:
        s += 4
    elif rvol < 0.7:
        cons.append(f"Light volume ({rvol:.1f}x {vol_note})")
    if cmf * sgn > 0.05:
        s += 8
        pros.append(f"Money flow (CMF {cmf:+.2f}) shows {'accumulation' if sgn > 0 else 'distribution'}")
    elif cmf * sgn < -0.05:
        s -= 5
        cons.append(f"Money flow (CMF {cmf:+.2f}) disagrees")
    lv = trade_levels(df) if side == "long" else _short_levels(df)
    risk = lv.get("risk_pct")
    if risk == risk and risk is not None:
        if risk <= 6:
            s += 7
            pros.append(f"Tight stop: {risk}% risk")
        elif risk >= 10:
            cons.append(f"Wide stop: {risk}% risk, size down")
    pattern = None
    if side == "long" and rvol >= 3 and up_day and high50:
        pattern = "V6"
        s += 5
        pros.append(f"Matches the backtested V6 breakout: {BACKTEST_60D['V6']}% of past cases were up 60 days later "
                    f"(vs {BACKTEST_60D['baseline']}% for any day)")
    score = _clamp(s)
    bars = df.iloc[-120:]
    e8, e21, e50 = (df["Close"].ewm(span=n, adjust=False).mean().iloc[-120:] for n in (8, 21, 50))
    series = [{"t": int(pd.Timestamp(t).timestamp()), "o": round(float(b.Open), 4), "h": round(float(b.High), 4),
               "l": round(float(b.Low), 4), "c": round(float(b.Close), 4), "v": int(b.Volume),
               "e8": round(float(a), 4), "e21": round(float(m), 4), "e50": round(float(z), 4)}
              for t, b, a, m, z in zip(bars.index.tz_localize(None) if bars.index.tz is not None else bars.index,
                                       bars.itertuples(), e8, e21, e50)]
    return {
        "symbol": ticker, "name": ticker, "price": round(c, 2), "change_pct": round((c / float(prev["Close"]) - 1) * 100, 2),
        "side": side, "direction": "LONG" if side == "long" else "SHORT", "ready": above if side == "long" else True,
        "daily_bias": daily_b.get("bias"), "weekly_bias": weekly_b.get("bias"), "rvol": round(rvol, 2),
        "pattern": pattern, "plan": {"side": side, "entry": lv["entry"], "stop": lv["stop"], "tp1": lv["t1"],
                                     "tp2": lv["t2"], "risk_pct": lv.get("risk_pct"),
                                     "rr_tp1": 2.0, "rr_tp2": round(abs(lv["t2"] - lv["entry"]) / abs(lv["entry"] - lv["stop"]), 1)
                                     if lv["stop"] == lv["stop"] and lv["entry"] != lv["stop"] else None},
        "tf": "1D", "series": series, "score": score, "grade": grade(score), "pros": pros, "cons": cons,
    }


def rank(cards: list) -> list:
    return sorted(cards, key=lambda c: (-c["score"], -int(bool(c.get("ready")))))

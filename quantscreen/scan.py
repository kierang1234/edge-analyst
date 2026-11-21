"""Ranked scans: score every market (Trade) or stock (Invest) for a chosen holding
period, with the reasons behind each score and a plan to draw on its chart.

Trade horizons (15 min .. 1 week) change which timeframes count as "the trend",
which chart the entry and stop come from, and how far the targets are.
Invest horizons follow the user's 3-phase framework: Phase 1 (ROIC, balance sheet,
O'Glove earnings quality, valuation) weighs more the longer the hold; Phase 3
(RVOL, 8/20 EMA alignment, steep-downtrend veto) sets the timing and the plan.
Phase 2 (moat, management, growth engine) can't be scored from data: the AI review
covers it.

The score (0-100) ranks how much lines up. It is not a calibrated probability.
"""
from __future__ import annotations

import time

import numpy as np
import pandas as pd
from numpy.lib.stride_tricks import sliding_window_view

from .bias import _resample, score_frame
from .flow import daily_indicators
from .instruments import resolve
from .plans import ENTRY_TEXT, TEMPLATES, cost_for, market_edge, pooled
from .providers import YahooProvider
from .quality import FINANCIAL_SECTORS, phase1
from .screener import market_open_now

TRADE_UNIVERSE = ["US100", "US500", "US30", "US2000", "DE40", "UK100", "GOLD", "SILVER", "OIL",
                  "EURUSD", "GBPUSD", "USDJPY", "BTCUSD", "ETHUSD", "QQQ", "SPY"]
INVEST_UNIVERSE = ["NVDA", "AAPL", "MSFT", "AMZN", "GOOGL", "META", "AVGO", "TSLA", "AMD", "NFLX",
                   "COST", "LLY", "JPM", "V", "MA", "XOM", "ORCL", "CRM", "PLTR", "UBER",
                   "SHOP", "MU", "QCOM", "PANW", "CRWD", "COIN", "ARM", "ANET", "NOW", "INTC"]

# 60-day results from results/backtest_summary.csv (no stop): share of signals up after 60 sessions
BACKTEST_60D = {"V6": 63.5, "V8": 65.8, "baseline": 62.4}

# exec: the chart the entry/stop come from. trend: timeframe weights for "the trend".
# swing: bars for the swing stop. risk: stop distance bounds in exec-chart ATRs.
TRADE_HORIZONS = {
    "15m": {"bars": 6, "label": "15 minutes", "hold": "15-30 minutes", "exec": "5m", "trend": {"5m": .3, "15m": .4, "1H": .3},
            "swing": 12, "risk": (.8, 2.5), "intraday": True},
    "1h": {"bars": 5, "label": "1 hour", "hold": "about 1 hour", "exec": "15m", "trend": {"15m": .3, "1H": .4, "4H": .3},
           "swing": 12, "risk": (.8, 2.5), "intraday": True},
    "hours": {"bars": 4, "label": "A few hours", "hold": "2-4 hours", "exec": "1H", "trend": {"1H": .35, "4H": .35, "Daily": .3},
              "swing": 10, "risk": (.8, 2.5), "intraday": True},
    "day": {"bars": 12, "label": "1 day", "hold": "the rest of the session, up to 1 day", "exec": "1H",
            "trend": {"4H": .3, "Daily": .4, "Weekly": .3}, "swing": 16, "risk": (1, 3), "intraday": True},
    "week": {"bars": 5, "label": "1 week", "hold": "3-5 trading days", "exec": "1D", "trend": {"Daily": .4, "Weekly": .4, "Monthly": .2},
             "swing": 7, "risk": (.8, 2.5), "intraday": False},
}
INVEST_HORIZONS = {
    "day": {"bars": 7, "label": "1 day", "hold": "1 day", "exec": "1H", "trend": {"1H": .4, "Daily": .4, "Weekly": .2},
            "swing": 14, "risk": (.8, 2.5), "cap": .05, "fund_w": 0.0},
    "week": {"bars": 5, "label": "1 week", "hold": "3-5 trading days", "exec": "1D", "trend": {"Daily": .6, "Weekly": .4},
             "swing": 7, "risk": (.8, 2.5), "cap": .08, "fund_w": .1},
    "st": {"bars": 40, "label": "1-8 weeks", "hold": "1-8 weeks (short term)", "exec": "1D", "trend": {"Daily": .5, "Weekly": .5},
           "swing": 10, "risk": (.5, 4), "cap": .12, "fund_w": .25},
    "mt": {"bars": 26, "label": "3-6 months", "hold": "3-6 months (medium term)", "exec": "1W", "trend": {"Daily": .2, "Weekly": .5, "Monthly": .3},
           "swing": 10, "risk": (.8, 3), "cap": .20, "fund_w": .45},
    "lt": {"bars": 52, "label": "1+ years", "hold": "1 year or more (long term)", "exec": "1W", "trend": {"Weekly": .4, "Monthly": .6},
           "swing": 26, "risk": (1, 5), "cap": .30, "fund_w": .65},
}
HORIZONS = {"trade": TRADE_HORIZONS, "invest": INVEST_HORIZONS}
DEFAULT_HORIZON = {"trade": "hours", "invest": "st"}
MIN_EDGE_R = 0.03  # below this the expected result is within noise of zero


def grade(score: float) -> str:
    return "A" if score >= 70 else "B" if score >= 55 else "C" if score >= 40 else "D"


def _clamp(x: float) -> int:
    return int(round(max(0.0, min(100.0, x))))


def _rnd(x: float, ref: float) -> float:
    return round(float(x), 5 if ref < 5 else 4 if ref < 50 else 2)


# ---------------------------------------------------------------- shared plan maths
def _frame(series: list) -> pd.DataFrame:
    """Closed bars only: bars flagged 'forming' are for charts, never for a call."""
    df = pd.DataFrame([b for b in series if not b.get("forming")])
    return df.rename(columns={"o": "Open", "h": "High", "l": "Low", "c": "Close", "v": "Volume"})


def _atr(df: pd.DataFrame, n: int = 14) -> float:
    c = df["Close"]
    tr = pd.concat([df["High"] - df["Low"], (df["High"] - c.shift()).abs(), (df["Low"] - c.shift()).abs()], axis=1).max(axis=1)
    return float(tr.iloc[-n:].mean())


def _pivots(df: pd.DataFrame, k: int = 3) -> tuple:
    h, l = df["High"], df["Low"]
    hi = h[h == h.rolling(2 * k + 1, center=True).max()].dropna().tolist()
    lo = l[l == l.rolling(2 * k + 1, center=True).min()].dropna().tolist()
    return hi, lo


def build_plan(df: pd.DataFrame, side: str, price: float, cfg: dict, extra_levels: list = (),
               cap: float | None = None) -> dict:
    """Entry, stop and two targets from one chart (the horizon's execution timeframe).
    Long: buy now if price is within 1 ATR of the 21-EMA, else on a pullback toward it; stop below
    the swing low / 21-EMA; targets at the next resistance 1.5-4R away, else 2R and 3.5R."""
    atr = _atr(df)
    e21 = float(df["Close"].ewm(span=21, adjust=False).mean().iloc[-1])
    n = cfg["swing"]
    lo_r, hi_r = cfg["risk"]
    sgn = 1 if side == "long" else -1
    stretched = (price - e21) * sgn > 1.0 * atr
    # Stretched: wait for a pullback toward the 21-EMA, but no more than 1.5 ATR (after a gap the EMA can be far away)
    entry = price - sgn * min(abs(price - (e21 + sgn * 0.25 * atr)), 1.5 * atr) if stretched else price
    if side == "long":
        stop = min(float(df["Low"].iloc[-n:].min()), e21) - 0.25 * atr
        risk = entry - stop
    else:
        stop = max(float(df["High"].iloc[-n:].max()), e21) + 0.25 * atr
        risk = stop - entry
    # Size to the holding window: price typically travels about ATR x sqrt(bars) in that time, so
    # keep the stop within 0.6 of that move and TP1 (2R) about one move away, or it rarely gets hit
    move = atr * cfg["bars"] ** 0.5
    risk = min(max(risk, lo_r * atr), hi_r * atr, 0.6 * move)
    if cap:
        risk = min(risk, cap * entry)
    stop = entry - sgn * risk
    piv_hi, piv_lo = _pivots(df.iloc[-150:])
    pool = list(extra_levels) + (piv_hi + [float(df["High"].iloc[-60:].max())] if side == "long"
                                 else piv_lo + [float(df["Low"].iloc[-60:].min())])
    ahead = sorted({x for x in pool if (x - entry) * sgn > 0.25 * risk}, key=lambda x: abs(x - entry))
    reach1, reach2 = max(1.2 * move, 1.5 * risk), max(2 * move, 2.5 * risk)
    tp1 = next((x for x in ahead if 1.5 * risk <= abs(x - entry) <= min(4 * risk, reach1)), entry + sgn * 2 * risk)
    tp2 = next((x for x in ahead if max(2.5 * risk, abs(tp1 - entry) + risk) <= abs(x - entry) <= reach2),
               entry + sgn * max(min(3.5 * risk, reach2), abs(tp1 - entry) + risk))
    r = lambda x: _rnd(x, price)
    return {"side": side, "entry": r(entry), "stop": r(stop), "tp1": r(tp1), "tp2": r(tp2),
            "entry_note": (f"{'Buy a dip' if sgn > 0 else 'Sell a bounce'} to {r(entry)} (toward the 21-EMA at {r(e21)})" if stretched
                           else f"{'Buy' if sgn > 0 else 'Sell'} near the current price"),
            "risk_points": r(risk), "risk_pct": round(risk / entry * 100, 2),
            "rr_tp1": round(abs(tp1 - entry) / risk, 1), "rr_tp2": round(abs(tp2 - entry) / risk, 1),
            "atr": r(atr), "stretch_atr": round((price - e21) / atr, 2) if atr else 0, "stretched": stretched}


TF_NAME = {"5m": "5-minute", "15m": "15-minute", "1H": "1-hour", "1D": "daily", "1W": "weekly"}


def _trend(scores: dict, weights: dict) -> float:
    w = {k: v for k, v in weights.items() if k in scores}
    tot = sum(w.values()) or 1
    return sum(scores[k] * v for k, v in w.items()) / tot


# ---------------------------------------------------------------- odds from history
def hit_odds(df: pd.DataFrame, plan: dict, bars: int, max_signals: int = 4000) -> dict:
    """How often the same plan worked on this chart before. Every past bar where the trend was set
    up the same way (close on the plan's side of the 21-EMA, 8-EMA on that side of the 21, 21-EMA
    sloping that way) is a sample: enter at the next bar's open with the plan's stop and targets
    in ATR / R terms, then see what got hit first within the holding window. A bar that touches
    both the stop and a target counts as stopped (conservative). Not hit within the window:
    closed at the window's last close."""
    sgn = 1 if plan["side"] == "long" else -1
    if not plan.get("atr") or not plan.get("risk_points"):
        return {"n": 0}
    df = df.dropna(subset=["Open", "High", "Low", "Close"])
    o, h, l, c = (df[k].to_numpy(float) for k in ("Open", "High", "Low", "Close"))
    if len(c) < bars + 80:
        return {"n": 0}
    cs = df["Close"]
    e8, e21 = cs.ewm(span=8, adjust=False).mean().to_numpy(), cs.ewm(span=21, adjust=False).mean().to_numpy()
    tr = np.maximum(h - l, np.maximum(np.abs(h - np.roll(c, 1)), np.abs(l - np.roll(c, 1))))
    atr = pd.Series(tr).rolling(14).mean().to_numpy()
    slope = e21 - np.roll(e21, 5)
    cond = (sgn * (c - e21) > 0) & (sgn * (e8 - e21) > 0) & (sgn * slope > 0) & (atr > 0)
    cond[:60] = False
    idx = np.nonzero(cond[: len(c) - bars - 1])[0][-max_signals:]
    if len(idx) < 30:
        return {"n": int(len(idx))}
    risk_atr = plan["risk_points"] / plan["atr"]
    entry, risk = o[idx + 1], risk_atr * atr[idx]
    H, L = sliding_window_view(h[1:], bars)[idx], sliding_window_view(l[1:], bars)[idx]
    fav, adv = (H, L) if sgn > 0 else (-L, -H)  # favourable / adverse extremes, in long terms
    e, r = (sgn * entry)[:, None], risk[:, None]

    def first(mask):
        return np.where(mask.any(1), mask.argmax(1), bars)

    t_stop = first(adv <= e - r)
    t1, t2 = first(fav >= e + plan["rr_tp1"] * r), first(fav >= e + plan["rr_tp2"] * r)
    hit1, hit2, stopped = t1 < t_stop, t2 < t_stop, (t_stop < bars) & ~(t1 < t_stop)
    end_r = sgn * (c[idx + bars] - entry) / risk
    result = np.where(hit1, plan["rr_tp1"], np.where(stopped, -1.0, np.clip(end_r, -1, plan["rr_tp1"])))
    return {"n": int(len(idx)), "p_tp1": round(float(hit1.mean()) * 100, 1), "p_tp2": round(float(hit2.mean()) * 100, 1),
            "p_stop": round(float(stopped.mean()) * 100, 1), "p_profit": round(float((result > 0).mean()) * 100, 1),
            "exp_r": round(float(result.mean()), 2)}


def odds_notes(odds: dict, pros: list, cons: list) -> None:
    if odds.get("n", 0) < 30:
        cons.append("Not enough similar past setups on this chart to estimate the odds")
        return
    if odds["exp_r"] > 0.15:
        pros.append(f"History favours it: past setups like this averaged {odds['exp_r']:+.2f}R")
    elif odds["exp_r"] < 0:
        cons.append(f"Past setups like this lost on average ({odds['exp_r']:+.2f}R): negative edge")


_HIST_TF = {"5m": ("60d", "5m"), "15m": ("60d", "15m"), "1H": ("730d", "1h"), "1D": ("max", "1d")}


def _trade_history(symbol: str, tf: str, fallback: list) -> pd.DataFrame:
    """Longer history than the trade pack keeps, for the odds. Levels don't matter (odds are in
    ATR / R terms), so the raw futures or cash feed is fine."""
    try:
        spec = resolve(symbol)
        period, interval = _HIST_TF[tf]
        for feed in [x for x in (spec.get("fut"), spec["cash"]) if x]:
            df = YahooProvider(feed).prices(period, interval)
            if df is not None and len(df) > 200:
                return df.iloc[-2600:] if tf == "1D" else df
    except Exception:
        pass
    return _frame(fallback)


def _daily_for(symbol: str) -> pd.DataFrame | None:
    try:
        spec = resolve(symbol)
        for feed in [x for x in (spec.get("fut"), spec["cash"]) if x]:
            d = YahooProvider(feed).prices("max")
            if d is not None and len(d) > 200:
                return d
    except Exception:
        pass
    return None


def template_plan(df: pd.DataFrame, side: str, price: float, tpl: dict) -> dict:
    """The tested plan on the dashboard's own chart. Breakout: buy stop above the last 20 closed
    bars' high (sell stop below the low); trend: enter at the price. Stop = template ATRs from the
    entry, TP1 = the tested target (rr x risk), TP2 = a runner 1.5R further."""
    atr = _atr(df.iloc[:-1])
    sgn = 1 if side == "long" else -1
    risk = tpl["stop"] * atr
    closed = df.iloc[-21:-1]
    e21 = df["Close"].ewm(span=21, adjust=False).mean()
    sloped = sgn * (e21.iloc[-2] - e21.iloc[-7]) > 0
    if tpl["entry"] == "breakout":
        trig = float(closed["High"].max()) if sgn > 0 else float(closed["Low"].min())
        past = (price - trig) * sgn  # how far beyond the trigger price already is
        if past < 0:
            entry, status = trig, "pending" if -past <= 1.5 * atr else "far"
        else:
            entry, status = (price, "now") if past <= 0.5 * risk else (trig, "late")
    else:
        e8 = df["Close"].ewm(span=8, adjust=False).mean()
        on = sgn * (df["Close"].iloc[-2] - e21.iloc[-2]) > 0 and sgn * (e8.iloc[-2] - e21.iloc[-2]) > 0
        entry, status, trig = price, "now" if on else "far", None
    if not sloped:
        status = "far" if status != "late" else status
    stop, tp1, tp2 = entry - sgn * risk, entry + sgn * tpl["rr"] * risk, entry + sgn * (tpl["rr"] + 1.5) * risk
    r = lambda x: _rnd(x, price)
    verb = "Buy" if sgn > 0 else "Sell"
    note = {
        "now": f"{verb} now: {'just broke ' + ('above' if sgn > 0 else 'below') + f' {r(trig)}' if trig is not None else 'trend setup active'}",
        "pending": f"{verb} stop at {r(entry)}: only if price breaks {'above' if sgn > 0 else 'below'} the last 20 bars' {'high' if sgn > 0 else 'low'}",
        "far": (f"No setup yet: the break level {r(trig)} is {abs(price - trig) / atr:.1f} ATR away" if trig is not None
                else "No setup yet: wait for the trend setup on this chart"),
        "late": f"Missed: price is already {abs(price - entry) / risk:.1f}R past {r(entry)}. Don't chase; wait for a new break",
    }[status]
    return {"side": side, "entry": r(entry), "stop": r(stop), "tp1": r(tp1), "tp2": r(tp2), "entry_note": note,
            "status": status, "trigger": r(trig) if trig is not None else None, "rule": ENTRY_TEXT[tpl["entry"]],
            "stop_atr": tpl["stop"], "risk_points": r(risk), "risk_pct": round(risk / entry * 100, 2),
            "rr_tp1": tpl["rr"], "rr_tp2": tpl["rr"] + 1.5, "atr": r(atr), "stretched": status == "late"}


# ---------------------------------------------------------------- Trade
def trade_card(p: dict, horizon: str) -> dict:
    """Score a trade pack (daytrade.trade_pack output) for a holding period, with the plan that
    tested best for that holding time and this market's own record with it after spreads."""
    cfg = TRADE_HORIZONS[horizon]
    tpl = TEMPLATES[horizon]
    tfs = [f for f in (p.get("bias") or {}).get("timeframes", []) if "score" in f]
    sc = {f["timeframe"]: f["score"] for f in tfs}
    trend = _trend(sc, cfg["trend"])
    exec_tf = cfg["exec"]
    mom = sc.get(exec_tf if exec_tf != "1D" else "Daily", 0)
    side = "long" if trend > 0 or (trend == 0 and mom >= 0) else "short"
    sgn = 1 if side == "long" else -1
    word = "bullish" if sgn > 0 else "bearish"
    price = p["price"]
    df = _frame(p["series"][exec_tf])
    plan = template_plan(df, side, price, tpl)
    names = " / ".join(cfg["trend"])
    tfn = TF_NAME.get(exec_tf, exec_tf)
    pros, cons = [], []

    s = min(abs(trend) / 5, 1) * 30 if trend * sgn > 0 else 0
    if abs(trend) >= 2:
        pros.append(f"{names} trend {word} (score {trend:+.1f} of 7)")
    else:
        cons.append(f"No clear {names} trend: a range, breaks often fail")
    if mom * sgn >= 2:
        s += min(abs(mom) / 5, 1) * 15
        pros.append(f"{tfn.capitalize()} momentum agrees ({mom:+.0f})")
    elif mom * sgn <= -2:
        s -= 10
        cons.append(f"{tfn.capitalize()} momentum is against it right now ({mom:+.0f})")
    wk = sc.get("Weekly", 0) * sgn
    if wk <= -2:
        s -= 15
        cons.append("Against the weekly trend: the tested plans skip these")
    elif wk >= 2:
        s += 10
        pros.append("With the weekly trend (the reading that held up in testing)")
    st = plan["status"]
    s += {"now": 25, "pending": 15, "far": 0, "late": -5}[st]
    if st in ("far", "late"):
        cons.append(plan["entry_note"])
    used = p.get("day_range_vs_atr") or 0
    if cfg["intraday"] and used >= 1.2:
        s -= 8
        cons.append(f"{used:.0%} of the normal daily range already used: late in the day's move")
    age = p.get("data_age_min") or 0
    if age > 20 and cfg["intraday"]:
        s -= 5
        cons.append(f"Market closed or feed delayed ({age:.0f} min old): re-check at the open")

    odds = {"n": 0, "pooled": pooled(tpl, sgn)}
    daily = _daily_for(p["symbol"])
    hist = _trade_history(p["symbol"], exec_tf, p["series"][exec_tf])
    if daily is not None and len(hist) > 200:
        try:
            odds = market_edge(hist, daily, sgn, tpl, cfg["bars"], cost_for(p["symbol"], price) * _scale(hist, price))
        except Exception:
            pass
    pool = odds["pooled"]
    edge = odds.get("exp_r", pool["exp_r"])
    odds["cost_r"] = round(cost_for(p["symbol"], price) / max(float(plan["risk_points"]), 1e-12), 3)
    if pool["holds_up"]:
        pros.append(f"This plan made money for {cfg['label'].lower()} holds after spreads, including on data it wasn't tuned on "
                    f"({pool['os']:+.2f}R per trade)")
    else:
        cons.append(f"No plan tested for {cfg['label'].lower()} holds made money after spreads on data it wasn't tuned on "
                    f"(best: {pool['os']:+.2f}R per trade): treat any trade here as a coin flip that pays the spread")
    if odds.get("n", 0) >= 20:
        (pros if odds["own_r"] > 0 else cons).append(
            f"On {p['symbol']} itself: {odds['n']} past trades, {odds['p_profit']:.0f}% profitable, {odds['own_r']:+.2f}R average after spreads")
    # One market's record alone is mostly noise (per-market tuning failed out-of-sample), so it
    # counts only if it made money in both halves of its history
    own_ok = (odds.get("own_is") or 0) > 0 and (odds.get("own_os") or 0) > 0 and odds.get("n", 0) >= 20
    has_edge = edge >= MIN_EDGE_R and (pool["holds_up"] or own_ok)
    odds["has_edge"] = has_edge
    s += max(-20, min(20, edge * 100))
    # The tested rule is the whole filter (break + 21-EMA slope + weekly trend): extra untested
    # conditions would make the record above describe a different plan
    stale = bool((p.get("data") or {}).get("stale")) and cfg["intraday"]
    if stale:
        cons.insert(0, f"{p['data']['badge']}: no intraday call on stale data")
    from .proof import PROVEN_ONLY, held_reason
    if PROVEN_ONLY and has_edge and st in ("now", "pending"):  # the scan's own study is not the proven standard: no trade call
        cons.insert(0, held_reason("This scan plan"))
    ready = st in ("now", "pending") and wk > -2 and has_edge and not stale and not PROVEN_ONLY
    direction = ("LONG" if sgn > 0 else "SHORT") if ready else "WAIT" if has_edge else "NO EDGE"
    verdict = {"LONG": "LONG", "SHORT": "SHORT", "WAIT": f"WAIT · {side}", "NO EDGE": f"NO EDGE · {side}"}[direction]
    if ready and st == "pending":
        verdict += " on break"
    score = _clamp(s)
    return {
        "symbol": p["symbol"], "name": p.get("name"), "kind": p.get("kind"), "price": price,
        "horizon": horizon, "hold": cfg["hold"], "direction": direction, "side": side, "ready": ready,
        "verdict": verdict, "edge_r": edge,
        "trend_label": f"{names}: {word if abs(trend) >= 2 else 'neutral'} ({trend:+.1f})",
        "vwap": p.get("vwap") if cfg["intraday"] else None, "plan": plan, "tf": exec_tf,
        "series": p["series"][exec_tf][-110:], "score": score, "grade": grade(score), "pros": pros, "cons": cons,
        "odds": odds,
    }


def _scale(hist: pd.DataFrame, price: float) -> float:
    """The cost table is in the dashboard's price units; history can be on another scale (FX futures)."""
    last = float(hist["Close"].iloc[-1])
    return last / price if price and last and 0.2 < last / price < 5 else 1.0


# ---------------------------------------------------------------- Invest (3-phase framework)
_BASE: dict = {}  # ticker -> (built_at, base data) so switching horizon doesn't refetch


def _fundamentals(ticker: str, price: float) -> dict:
    """Phase 1 summary: points from -5 to +4 and plain-English findings."""
    try:
        p1 = phase1(ticker, price)
    except Exception as e:
        return {"available": False, "note": f"Fundamentals unavailable right now ({type(e).__name__})"}
    og, sn = p1["oglove"], p1["safety_net"]
    pts, good, bad = 0, [], []
    for lvl, txt in sn["flags"]:
        if lvl == "OK":
            pts += 1
            good.append(txt.rstrip("."))
        elif lvl == "SEVERE":
            pts -= 1
            bad.append(txt.rstrip("."))
        elif "not checkable" in txt:
            bad.append(txt.rstrip("."))
    v = og.get("verdict")
    if v == "PASS":
        pts += 1
        good.append(f"O'Glove earnings quality PASS (FCF/net income {og.get('fcf_to_ni_3y', float('nan')):.2f} over 3y)")
    elif v == "FAIL":
        pts -= 2
        worst = next((t for l, t in og.get("flags", []) if l == "SEVERE"), "")
        bad.append(f"O'Glove FAIL: {worst.rstrip('.')}")
    elif v == "CAUTION":
        warn = next((t for l, t in og.get("flags", []) if l == "WARN"), "")
        bad.append(f"O'Glove caution: {warn.rstrip('.')}")
    severe = sum(1 for l, _ in sn["flags"] if l == "SEVERE")
    return {"available": True, "points": pts, "score": _clamp((pts + 5) / 9 * 100), "good": good, "bad": bad,
            "oglove": v, "fail": v == "FAIL", "pass": v != "FAIL" and severe <= 1,
            "roic": sn.get("roic"), "fcf_to_ni_3y": og.get("fcf_to_ni_3y"),
            "peg": next((x for x in (sn.get("peg_yahoo"), sn.get("peg_forward"), sn.get("peg_trailing")) if x and x == x), None)}


def _invest_base(ticker: str, need_hourly: bool) -> dict:
    hit = _BASE.get(ticker)
    if hit and time.time() - hit[0] < 300 and (hit[1].get("h1") is not None or not need_hourly):
        return hit[1]
    y = YahooProvider(ticker)
    px = y.prices("max")
    if px is None or len(px) < 120:
        raise ValueError("not enough price history")
    px = px.copy()
    px.index = px.index.tz_localize(None) if px.index.tz is not None else px.index
    df = daily_indicators(px.iloc[-800:])
    wk, mo = _resample(px, "W-FRI"), _resample(px, "ME")
    h1 = None
    if need_hourly:
        h1 = y.prices("60d", "1h")
        h1.index = h1.index.tz_localize(None) if h1.index.tz is not None else h1.index
    price = float(df["Close"].iloc[-1])
    sector = None
    try:
        sector = (y.info() or {}).get("sector")
    except Exception:
        pass
    base = {"df": df, "px": px, "wk": wk, "mo": mo, "h1": h1, "price": price, "sector": sector,
            "fund": _fundamentals(ticker, price) if sector not in FINANCIAL_SECTORS else
            {"available": False, "note": "Bank/insurer: O'Glove and ROIC checks don't apply"}}
    _BASE[ticker] = (time.time(), base)
    if len(_BASE) > 80:
        for k in sorted(_BASE, key=lambda k: _BASE[k][0])[:20]:
            _BASE.pop(k, None)
    return base


def _series_out(df: pd.DataFrame, n: int) -> list:
    df = df.dropna(subset=["Close"]).iloc[-(n + 60):]
    c = df["Close"]
    e8, e21, e50 = (c.ewm(span=s, adjust=False).mean() for s in (8, 21, 50))
    out = [{"t": int(pd.Timestamp(t).timestamp()), "o": round(float(r.Open), 4), "h": round(float(r.High), 4),
            "l": round(float(r.Low), 4), "c": round(float(r.Close), 4), "v": int(r.Volume or 0),
            "e8": round(float(a), 4), "e21": round(float(b), 4), "e50": round(float(d), 4)}
           for t, r, a, b, d in zip(df.index, df.itertuples(), e8, e21, e50)]
    return out[-n:]


def _tech(base: dict) -> dict:
    """Phase 3 facts from the daily chart."""
    df = base["df"]
    r, prev = df.iloc[-1], df.iloc[-2]
    c = float(r["Close"])
    rvol = float(r["rvol"]) if r["rvol"] == r["rvol"] else 0.0
    projected = False
    if market_open_now() and df.index[-1].date() == pd.Timestamp.now(tz="America/New_York").date():
        now = pd.Timestamp.now(tz="America/New_York")
        frac = (now - now.normalize() - pd.Timedelta(hours=9, minutes=30)) / pd.Timedelta(hours=6, minutes=30)
        rvol /= max(0.2, min(1.0, float(frac) ** 0.7))  # today's bar is still forming: project the full day
        projected = True
    rvol5 = max(rvol, float(df["rvol"].iloc[-6:-1].max()))
    return {
        "price": c, "change_pct": (c / float(prev["Close"]) - 1) * 100, "up_day": c > float(prev["Close"]),
        "rvol": rvol, "rvol5": rvol5, "rvol_projected": projected,
        "above8": c > float(r["ema8"]), "above20": c > float(r["ema20"]), "above50": c > float(r["ema50"]),
        "above200": c > float(r["sma200"]) if r["sma200"] == r["sma200"] else None,
        "steep_down": c < float(r["ema20"]) < float(r["ema50"]) and float(df["ema20"].iloc[-1]) < float(df["ema20"].iloc[-6]),
        "high50": c >= float(df["Close"].iloc[-50:].max()),
        "off_high": (c / float(r["high52w"]) - 1) * 100, "cmf": float(r["cmf20"]) if r["cmf20"] == r["cmf20"] else 0.0,
        "scores": {}}


def _verdict(h: str, side: str, score: int, t: dict, fund: dict, ready: bool) -> tuple:
    """Framework verdict for one horizon, and what would change it."""
    long_ok = t["above8"] and t["above20"] and not t["steep_down"]
    f_ok = fund.get("pass", True) if fund.get("available") else True
    if h in ("st", "mt", "lt") and fund.get("fail"):
        return "Avoid", "O'Glove earnings-quality FAIL: a potential value trap whatever the chart says"
    if side == "short":
        if h in ("mt", "lt"):
            return "Avoid", "Downtrend: no buy until the weekly trend turns (a weekly close back above the 21-week EMA)"
        return ("Sell", "Downtrend with sellers in control: short or stay out") if score >= 55 else \
            ("Avoid", "Weak and choppy: no edge either way")
    if h == "lt":
        if fund.get("available") and fund["points"] >= 2 and score >= 60 and t["above200"] is not False:
            return "Definitive Buy", ""
        if score >= 50 and t["above200"] is not False:
            return "Conditional Buy", ("Fundamentals unverified right now: confirm Phase 1" if not fund.get("available")
                                       else "Buy in stages or on pullbacks; not every Phase 1 check passes")
        return "Avoid", "Long-term case not there: weak fundamentals or below the 200-day average"
    if not long_ok:
        return ("Conditional Buy", "Buy only on a close back above the 8 and 20-day EMAs") if score >= 50 else \
            ("Avoid", "Below the 8/20 EMA or in a steep downtrend: the framework says don't buy yet")
    need_vol = h in ("day", "week", "st") and t["rvol5"] < 2
    if score >= 70 and ready and f_ok and not need_vol:
        return "Definitive Buy", ""
    if score >= 50:
        cond = []
        if need_vol:
            cond.append("an institutional volume surge (RVOL 2x+)")
        if not ready:
            cond.append("the pullback entry")
        if not f_ok:
            cond.append("Phase 1 red flags cleared")
        return "Conditional Buy", ("Wait for " + " and ".join(cond)) if cond else "Size down: only a moderate setup"
    return "Avoid", "Too little lines up for this holding period"


def _score_invest(h: str, base: dict, t: dict) -> dict:
    cfg = INVEST_HORIZONS[h]
    df, fund = base["df"], base["fund"]
    frames = {"Daily": df, "Weekly": base["wk"], "Monthly": base["mo"]}
    if base.get("h1") is not None:
        frames["1H"] = base["h1"]
    sc = t["scores"]
    for k in cfg["trend"]:
        if k not in sc and k in frames:
            sc[k] = score_frame(frames[k], k).get("score", 0)
    trend = _trend(sc, cfg["trend"])
    side = "short" if trend <= -2 and (t["steep_down"] or not t["above20"]) else "long"
    sgn = 1 if side == "long" else -1
    word = "bullish" if sgn > 0 else "bearish"
    names = " / ".join(cfg["trend"])
    exec_df = {"1H": base.get("h1"), "1D": df, "1W": base["wk"]}[cfg["exec"]]
    plan = build_plan(exec_df, side, t["price"], cfg, [float(df["high52w"].iloc[-1])] if sgn > 0 else [], cfg["cap"])
    pros, cons = [], []

    # ---- Phase 3: technical & momentum ----
    s = min(max(trend * sgn, 0) / 5, 1) * 35
    if trend * sgn >= 2:
        pros.append(f"{names} trend {word} ({trend:+.1f} of 7)")
    else:
        cons.append(f"No clear {names} trend ({trend:+.1f})")
    if side == "long":
        if t["above8"] and t["above20"]:
            s += 15
            pros.append("Above the 8 and 20-day EMAs (Phase 3 rule)")
        else:
            cons.append("Below the 8 or 20-day EMA: the framework says wait")
        if t["steep_down"]:
            s -= 20
            cons.append("Steep downtrend (below a falling 20-EMA)")
        if h in ("mt", "lt"):
            if t["above200"]:
                s += 10
                pros.append("Above the 200-day average: long-term uptrend")
            elif t["above200"] is False:
                s -= 10
                cons.append("Below the 200-day average")
        if t["high50"]:
            s += 10
            pros.append("New 50-day closing high: breakout")
        if -8 <= t["off_high"] <= 0:
            s += 5
            pros.append(f"{abs(t['off_high']):.1f}% from the 52-week high: little overhead supply")
    else:
        s += 15
        pros.append("Below a falling 20-day EMA: sellers in control")
    vol_word = "projected for today" if t["rvol_projected"] else "today"
    if t["rvol5"] >= 2 and h in ("day", "week", "st"):
        s += min(t["rvol5"] / 3, 1) * 15
        pros.append(f"Institutional volume: RVOL {t['rvol5']:.1f}x in the last 5 days (framework wants 2-3x)")
    elif h in ("day", "week", "st"):
        cons.append(f"No volume surge: RVOL {t['rvol']:.1f}x {vol_word}, framework wants 2-3x")
    if t["cmf"] * sgn > 0.05:
        s += 8
        pros.append(f"Money flow (CMF {t['cmf']:+.2f}) shows {'accumulation' if sgn > 0 else 'distribution'}")
    elif t["cmf"] * sgn < -0.05:
        s -= 5
        cons.append(f"Money flow (CMF {t['cmf']:+.2f}) disagrees")
    s += min(plan["rr_tp1"] / 3, 1) * 7
    ready = not plan["stretched"]
    if not ready:
        cons.append(f"Extended from the {TF_NAME.get(cfg['exec'], cfg['exec'])} 21-EMA: better entry on a pullback to {plan['entry']}")
    if plan["risk_pct"] >= cfg["cap"] * 100 * 0.95:
        cons.append(f"Stop capped at {cfg['cap']:.0%} risk: size down")
    pattern = None
    if side == "long" and t["rvol"] >= 3 and t["up_day"] and t["high50"]:
        pattern = "V6"
        pros.append(f"Matches the backtested V6 breakout: {BACKTEST_60D['V6']}% of past cases were up 60 days "
                    f"later (vs {BACKTEST_60D['baseline']}% for any day)")
    hist = {"1H": base.get("h1"), "1D": base["px"].iloc[-2600:], "1W": base["wk"].iloc[-1100:]}[cfg["exec"]]
    odds = hit_odds(hist, plan, cfg["bars"])
    odds_notes(odds, pros, cons)
    tech_score = _clamp(s)

    # ---- Phase 1: fundamentals, weighted by holding period ----
    w = cfg["fund_w"]
    if fund.get("available"):
        fs = fund["score"]
        if w >= .25 or fund.get("fail"):
            pros += [f"Phase 1: {x}" for x in fund["good"][:3]]
            cons += [f"Phase 1: {x}" for x in fund["bad"][:3]]
    else:
        fs = 50
        if w > 0:
            cons.append(fund.get("note", "Fundamentals unavailable"))
    score = _clamp(tech_score * (1 - w) + fs * w)
    if w >= .25 and fund.get("fail"):
        score = min(score, 39)
    verdict, condition = _verdict(h, side, score, t, fund, ready)
    from .proof import PROVEN_ONLY, held_reason
    if PROVEN_ONLY and verdict in ("Definitive Buy", "Conditional Buy", "Sell"):  # an untested score: describe, don't call
        condition = (f"Framework read: {verdict}" + (f" ({condition})" if condition else "") + ". " + held_reason("This framework"))
        verdict = "Watch"
    if verdict == "Avoid":
        score = min(score, 45)
    return {"horizon": h, "hold": cfg["hold"], "side": side, "plan": plan, "score": score, "grade": grade(score),
            "verdict": verdict, "condition": condition, "ready": ready, "pros": pros, "cons": cons, "pattern": pattern,
            "odds": odds,
            "trend_label": f"{names}: {word if abs(trend) >= 2 else 'neutral'} ({trend:+.1f})", "tf": cfg["exec"]}


def invest_card(ticker: str, horizon: str) -> dict:
    base = _invest_base(ticker, need_hourly=horizon == "day")
    t = _tech(base)
    main = _score_invest(horizon, base, t)
    # The framework's three verdicts, whatever horizon is being scanned
    terms = {h: (main if h == horizon else _score_invest(h, base, t)) for h in ("st", "mt", "lt")}
    exec_df = {"1H": base.get("h1"), "1D": base["df"], "1W": base["wk"]}[main["tf"]]
    fund = base["fund"]
    return {
        "symbol": ticker, "name": ticker, "price": round(t["price"], 2), "change_pct": round(t["change_pct"], 2),
        "rvol": round(t["rvol"], 2),
        "direction": {"Definitive Buy": "BUY", "Conditional Buy": "BUY?", "Sell": "SELL", "Avoid": "AVOID", "Watch": "WATCH"}[main["verdict"]],
        **main,
        "terms": {h: {"verdict": v["verdict"], "score": v["score"], "p_profit": v["odds"].get("p_profit")} for h, v in terms.items()},
        "fundamentals": {k: fund.get(k) for k in ("available", "oglove", "roic", "fcf_to_ni_3y", "peg", "note")},
        "series": _series_out(exec_df, 110 if main["tf"] == "1H" else 120 if main["tf"] == "1D" else 160),
    }


def rank(cards: list) -> list:
    """Most likely to be profitable first: chance of a profit from similar past setups, then the
    average result. Setups the framework says to Avoid, or with too little history, go last."""
    def key(c):
        o = c.get("odds") or {}
        if "edge_r" in c:  # trade: tested edge after spreads, then whether the entry is live
            return (c["direction"] == "NO EDGE", not c.get("ready"), -c["edge_r"], -c["score"])
        known = o.get("n", 0) >= 30
        return (c.get("verdict") == "Avoid", not known, -(o.get("p_profit") or 0), -(o.get("exp_r") or -9), -c["score"])
    return sorted(cards, key=key)

"""Named intraday setups on the trigger timeframe (15m, closed bars). Rules are documented in docs/SETUPS.md.

Each detector looks only at the last closed bars and returns candidates:
  id, name, side (+1 long / -1 short), entry_type ('stop' = on a break of the trigger bar, 'market' = next bar's open,
  'limit' = at a level), entry, zone [lo, hi], stop, stop_reason, invalidation, regimes it is allowed in, counter_trend,
  and optionally a fixed target (range reversion aims at the range midpoint).
Stops are always a structure level plus a volatility buffer (ATR); a stop wider than max_stop_atr skips the setup.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from . import indicators as ind
from ..data.rvol import rvol_time_of_day

ET = "America/New_York"
OPEN_MIN = 9 * 60 + 30
US_SESSION_KINDS = ("index", "stock/etf", "stock")

NAMES = {"opening_range_breakout": "Opening range breakout", "trend_pullback": "Trend pullback to VWAP / 20 EMA",
         "level_break_retest": "Prior-day high / low break and retest", "sweep_reclaim": "Liquidity sweep and reclaim",
         "vwap_reclaim": "VWAP reclaim / rejection", "squeeze_breakout": "Squeeze breakout",
         "range_reversion": "Range mean-reversion"}
PRIORITY = list(NAMES)
TREND = {1: "trending up", -1: "trending down"}


def prepare(t: pd.DataFrame, spec: dict) -> dict:
    """Session labels, VWAP, opening range and RVOL for the trigger bars."""
    t = t.copy()
    t.index = t.index.tz_convert(ET)
    us = spec.get("session") == "us" and spec.get("kind") in US_SESSION_KINDS
    mins = np.asarray(t.index.hour * 60 + t.index.minute)
    if us:
        rth = (mins >= OPEN_MIN) & (mins < 16 * 60) & (t.index.dayofweek < 5)
        key = pd.Series(t.index.date, index=t.index).where(rth)
        sess = t[rth]
        vw = ind.session_vwap(sess, key[rth]).reindex(t.index).ffill()
    else:  # futures / FX trading day rolls at 18:00 ET
        key = pd.Series((t.index + pd.Timedelta(hours=6)).date, index=t.index)
        vw = ind.session_vwap(t, key)
    today = key.iloc[-1]
    in_today = (key == today).to_numpy() if pd.notna(today) else np.zeros(len(t), bool)
    first = np.argmax(in_today) if in_today.any() else None
    out = {"bars": t, "vwap": vw, "us_session": us, "in_session": bool(pd.notna(today)),
           "mins_since_open": int(mins[-1] - OPEN_MIN) if us and pd.notna(today) else None,
           "session_bars": int(in_today.sum())}
    if us and first is not None:
        try:
            r = rvol_time_of_day(t.tz_convert("UTC"), "15m")
            out["rvol"] = None if r.empty or pd.isna(r["cum_rvol"].iloc[-1]) else round(float(r["cum_rvol"].iloc[-1]), 2)
        except Exception:
            out["rvol"] = None
    else:
        out["rvol"] = None
    out["first_today"] = first
    return out


def _cand(sid, side, entry_type, entry, zone, stop, stop_reason, invalidation, allowed, counter=False, **extra) -> dict:
    return {"id": sid, "name": NAMES[sid], "side": side, "entry_type": entry_type, "entry": float(entry),
            "zone": [float(min(zone)), float(max(zone))], "stop": float(stop), "stop_reason": stop_reason,
            "invalidation": invalidation, "allowed_regimes": allowed, "counter_trend": counter, **extra}


def detect(prep: dict, levels: dict, mom: dict, vol: dict, reg_h: str, p: dict) -> list:
    """All setups present on the last closed trigger bar, both directions."""
    ps = p["setups"]
    t, vw = prep["bars"], prep["vwap"]
    if len(t) < 40:
        return []
    A = float(ind.atr(t, p["indicators"]["atr"]).iloc[-1])
    if not A or np.isnan(A):
        return []
    buf, touch = ps["stop_buffer_atr"] * A, ps["touch_atr"] * A
    last = t.iloc[-1]
    o, h, l, c, v = last["Open"], last["High"], last["Low"], last["Close"], last["Volume"]
    e20 = ind.ema(t["Close"], p["indicators"]["ema_fast"])
    out = []
    tick = 0.02 * A
    trend_side = 1 if reg_h == "trending up" else -1 if reg_h == "trending down" else 0

    # 1. Opening range breakout: first close outside the 15-minute opening range, with RVOL, in the first 2 hours
    f = prep.get("first_today")
    msince = prep.get("mins_since_open")
    if prep["us_session"] and f is not None and msince is not None:
        n_or = max(1, ps["orb_minutes"] // 15)
        orb = t.iloc[f:f + n_or]
        if len(t) - f > n_or and ps["orb_minutes"] <= msince <= ps["orb_window_min"]:
            orh, orl = float(orb["High"].max()), float(orb["Low"].min())
            mid, prev_c = (orh + orl) / 2, float(t["Close"].iloc[-2])
            rv = prep.get("rvol")
            if rv is not None and rv >= ps["rvol_min"]:
                if c > orh >= prev_c:
                    out.append(_cand("opening_range_breakout", 1, "market", c, (c, c + 0.1 * A), mid - buf,
                                     f"opening-range midpoint {mid:.2f} less {ps['stop_buffer_atr']} ATR",
                                     f"a 15m close back inside the opening range (below {orh:.2f})", ["trending up", "range"], orh=orh, orl=orl))
                if c < orl <= prev_c:
                    out.append(_cand("opening_range_breakout", -1, "market", c, (c - 0.1 * A, c), mid + buf,
                                     f"opening-range midpoint {mid:.2f} plus {ps['stop_buffer_atr']} ATR",
                                     f"a 15m close back inside the opening range (above {orl:.2f})", ["trending down", "range"], orh=orh, orl=orl))

    # 2. Trend pullback to VWAP / 20 EMA with a Stochastic RSI reset, in a 1h trend
    if trend_side:
        lows, highs = t["Low"].iloc[-3:], t["High"].iloc[-3:]
        value_hi, value_lo = max(vw.iloc[-1], e20.iloc[-1]), min(vw.iloc[-1], e20.iloc[-1])
        if trend_side > 0 and lows.min() <= value_hi + touch and c > e20.iloc[-1] and mom.get("stoch_cross_up_from_low"):
            out.append(_cand("trend_pullback", 1, "stop", h + tick, (h + tick, h + tick + 0.1 * A), float(lows.min()) - buf,
                             f"pullback low {lows.min():.2f} less {ps['stop_buffer_atr']} ATR",
                             f"a 15m close below {lows.min():.2f}", ["trending up"]))
        if trend_side < 0 and highs.max() >= value_lo - touch and c < e20.iloc[-1] and mom.get("stoch_cross_down_from_high"):
            out.append(_cand("trend_pullback", -1, "stop", l - tick, (l - tick - 0.1 * A, l - tick), float(highs.max()) + buf,
                             f"pullback high {highs.max():.2f} plus {ps['stop_buffer_atr']} ATR",
                             f"a 15m close above {highs.max():.2f}", ["trending down"]))

    # 3. Prior-day high / low: broken in the last few bars, retested, and held
    pdh, pdl = levels.get("pdh"), levels.get("pdl")
    recent = t["Close"].iloc[-ps["retest_bars"] - 1:-1]
    if pdh and (recent > pdh).any() and l <= pdh + touch and c > pdh:
        out.append(_cand("level_break_retest", 1, "stop", h + tick, (h + tick, h + tick + 0.1 * A), min(l, pdh) - buf,
                         f"retest low below prior-day high {pdh:.2f} less {ps['stop_buffer_atr']} ATR",
                         f"a 15m close back below the prior-day high {pdh:.2f}", ["trending up", "range"]))
    if pdl and (recent < pdl).any() and h >= pdl - touch and c < pdl:
        out.append(_cand("level_break_retest", -1, "stop", l - tick, (l - tick - 0.1 * A, l - tick), max(h, pdl) + buf,
                         f"retest high above prior-day low {pdl:.2f} plus {ps['stop_buffer_atr']} ATR",
                         f"a 15m close back above the prior-day low {pdl:.2f}", ["trending down", "range"]))

    # 4. Liquidity sweep and reclaim: trades through the prior-day or 20-bar extreme, then closes back inside
    lo_ref = min(x for x in (pdl, float(t["Low"].iloc[-21:-1].min())) if x)
    hi_ref = max(x for x in (pdh, float(t["High"].iloc[-21:-1].max())) if x)
    if l < lo_ref < c:
        out.append(_cand("sweep_reclaim", 1, "stop", h + tick, (h + tick, h + tick + 0.1 * A), l - buf,
                         f"sweep low {l:.2f} less {ps['stop_buffer_atr']} ATR", f"a 15m close back below {lo_ref:.2f}",
                         ["range", "trending up", "trending down"], counter=trend_side < 0, swept=lo_ref))
    if h > hi_ref > c:
        out.append(_cand("sweep_reclaim", -1, "stop", l - tick, (l - tick - 0.1 * A, l - tick), h + buf,
                         f"sweep high {h:.2f} plus {ps['stop_buffer_atr']} ATR", f"a 15m close back above {hi_ref:.2f}",
                         ["range", "trending up", "trending down"], counter=trend_side > 0, swept=hi_ref))

    # 5. VWAP reclaim / rejection: three closes on one side, then a close back across on above-average volume
    closes = t["Close"].iloc[-4:-1]
    vavg = float(t["Volume"].iloc[-21:-1].mean())
    vol_ok = vavg <= 0 or v >= 1.2 * vavg  # no volume on the feed: price alone
    if (closes < vw.iloc[-4:-1]).all() and c > vw.iloc[-1] and vol_ok:
        out.append(_cand("vwap_reclaim", 1, "stop", h + tick, (h + tick, h + tick + 0.1 * A), l - buf,
                         f"reclaim bar low {l:.2f} less {ps['stop_buffer_atr']} ATR", f"a 15m close back below VWAP {vw.iloc[-1]:.2f}",
                         ["trending up", "range"], counter=trend_side < 0))
    if (closes > vw.iloc[-4:-1]).all() and c < vw.iloc[-1] and vol_ok:
        out.append(_cand("vwap_reclaim", -1, "stop", l - tick, (l - tick - 0.1 * A, l - tick), h + buf,
                         f"rejection bar high {h:.2f} plus {ps['stop_buffer_atr']} ATR", f"a 15m close back above VWAP {vw.iloc[-1]:.2f}",
                         ["trending down", "range"], counter=trend_side > 0))

    # 6. Squeeze breakout: Bollinger width in its lowest decile, then a close outside the band on volume
    bb = ind.bollinger_width(t["Close"], *p["indicators"]["bollinger"])
    rv = prep.get("rvol")
    vol_ok2 = (rv is not None and rv >= ps["rvol_min"]) or (vavg > 0 and v >= ps["rvol_min"] * vavg)
    if vol.get("squeeze") and vol_ok2:
        if c > bb["upper"].iloc[-1]:
            base = float(t["Low"].iloc[-6:].min())
            out.append(_cand("squeeze_breakout", 1, "market", c, (c, c + 0.1 * A), base - buf, f"squeeze range low {base:.2f} less {ps['stop_buffer_atr']} ATR",
                             f"a 15m close back inside the bands (below {bb['upper'].iloc[-1]:.2f})", ["range", "trending up"]))
        if c < bb["lower"].iloc[-1]:
            base = float(t["High"].iloc[-6:].max())
            out.append(_cand("squeeze_breakout", -1, "market", c, (c - 0.1 * A, c), base + buf, f"squeeze range high {base:.2f} plus {ps['stop_buffer_atr']} ATR",
                             f"a 15m close back inside the bands (above {bb['lower'].iloc[-1]:.2f})", ["range", "trending down"]))

    # 7. Range mean-reversion: at the 20-bar extreme with a Stochastic RSI turn, aiming at the range midpoint
    hi20, lo20 = float(t["High"].iloc[-20:].max()), float(t["Low"].iloc[-20:].min())
    midr = (hi20 + lo20) / 2
    if h >= hi20 - touch and mom.get("stoch_cross_down_from_high"):
        out.append(_cand("range_reversion", -1, "stop", l - tick, (l - tick - 0.1 * A, l - tick), hi20 + buf,
                         f"range high {hi20:.2f} plus {ps['stop_buffer_atr']} ATR", f"a 15m close above the range high {hi20:.2f}", ["range"],
                         target=midr, target_reason=f"range midpoint {midr:.2f}"))
    if l <= lo20 + touch and mom.get("stoch_cross_up_from_low"):
        out.append(_cand("range_reversion", 1, "stop", h + tick, (h + tick, h + tick + 0.1 * A), lo20 - buf,
                         f"range low {lo20:.2f} less {ps['stop_buffer_atr']} ATR", f"a 15m close below the range low {lo20:.2f}", ["range"],
                         target=midr, target_reason=f"range midpoint {midr:.2f}"))

    for x in out:
        x["risk"] = abs(x["entry"] - x["stop"])
        x["atr"] = A
        x["too_wide"] = x["risk"] > ps["max_stop_atr"] * A
    return [x for x in out if x["risk"] > 0]


def choose_all(cands: list, reg_h: str) -> list:
    """Every usable candidate (not too wide), regime-allowed and with-trend first."""
    pool = [c for c in cands if not c["too_wide"]]
    return sorted(pool, key=lambda c: (reg_h not in c["allowed_regimes"], c["counter_trend"], PRIORITY.index(c["id"])))


def choose(cands: list, reg_h: str) -> dict | None:
    """With-trend and regime-allowed first, then by the order in PRIORITY."""
    ok = [c for c in cands if reg_h in c["allowed_regimes"] and not c["too_wide"]]
    pool = ok or [c for c in cands if not c["too_wide"]]
    if not pool:
        return None
    return sorted(pool, key=lambda c: (c["counter_trend"], PRIORITY.index(c["id"])))[0]


# ---------------------------------------------------------------- setup state (engine v2, 20 Nov 2026)
# A setup used to exist only on its exact trigger bar, so a move already under way (price 5 points through the opening-range
# low) showed no candidate. Each setup now has a state, recomputed from closed bars every time (no memory, no look-ahead):
#   armed      the conditions are forming: "if X happens, then LONG/SHORT" with approximate levels
#   triggered  it fired on the last closed bar (the original rule)
#   in-play    it fired in the last `state_bars` bars, filled, and has hit neither its stop nor target 1:
#              a re-entry is offered at market (price still within 0.25R of the original entry) or on a retest of the entry
#   expired    never filled, stopped out, reached target 1, or older than `state_bars`
# Re-entries are a different entry rule from the tested one, so they carry their own setup id (<id>_reentry), start untested
# and are paper only until measured.

def follow(c: dict, after: pd.DataFrame, t1: float | None, valid_bars: int) -> tuple:
    """(state, why) for candidate c given the closed bars after its signal bar. Stop first on a bar touching both."""
    side, e, st = c["side"], c["entry"], c["stop"]
    filled = None
    for k, row in enumerate(after.itertuples()):
        if filled is None:
            if c["entry_type"] == "market":
                filled = k
            elif c["entry_type"] == "stop" and ((row.High >= e) if side > 0 else (row.Low <= e)):
                filled = k
            elif c["entry_type"] == "limit" and ((row.Low <= e) if side > 0 else (row.High >= e)):
                filled = k
            if filled is None:
                if k + 1 >= valid_bars:
                    return "expired", "the entry never triggered"
                continue
        if (row.Low <= st) if side > 0 else (row.High >= st):
            return "expired", "stopped out"
        if t1 is not None and ((row.High >= t1) if side > 0 else (row.Low <= t1)):
            return "expired", "target 1 already reached"
    if filled is None:
        return "armed", "waiting for the entry to trigger"
    return "in-play", "triggered, filled, stop and target 1 not touched"


def reentry(c: dict, px: float, A: float) -> dict:
    """The re-entry for an in-play setup: at market when price is still near the original entry, else a limit on a retest."""
    side, e, st = c["side"], c["entry"], c["stop"]
    R = abs(e - st)
    away = side * (px - e)
    if away <= 0.25 * R:
        entry, etype, zone = px, "market", (px, px + side * 0.1 * A)
    else:
        entry, etype, zone = e, "limit", (e, e + side * 0.25 * R)
    out = {**c, "entry": float(entry), "entry_type": etype, "zone": [float(min(zone)), float(max(zone))], "reentry": True}
    out["risk"] = abs(out["entry"] - st)
    out["name"] = c["name"] + " (re-entry)"
    return out


def armed(prep: dict, levels: dict, mom: dict, vol: dict, reg_h: str, p: dict) -> list:
    """If/then plans: setups whose conditions are forming on the last closed bar. Levels are approximate until it triggers."""
    ps = p["setups"]
    t, vw = prep["bars"], prep["vwap"]
    if len(t) < 40:
        return []
    A = float(ind.atr(t, p["indicators"]["atr"]).iloc[-1])
    if not A or np.isnan(A):
        return []
    buf = ps["stop_buffer_atr"] * A
    c = float(t["Close"].iloc[-1])
    out = []

    def add(sid, side, trigger, entry, stop, etype="stop", note=None):
        if side * (entry - stop) > 0:
            out.append({"id": sid, "name": NAMES[sid], "side": side, "trigger": trigger, "entry": float(entry), "stop": float(stop),
                        "entry_type": etype, "risk": abs(entry - stop), "atr": A, "note": note})

    f, ms = prep.get("first_today"), prep.get("mins_since_open")
    rv = prep.get("rvol")
    if prep["us_session"] and f is not None and ms is not None and ps["orb_minutes"] <= ms <= ps["orb_window_min"]:
        orb = t.iloc[f:f + max(1, ps["orb_minutes"] // 15)]
        orh, orl = float(orb["High"].max()), float(orb["Low"].min())
        mid = (orh + orl) / 2
        if orl <= c <= orh:
            need = None if (rv is not None and rv >= ps["rvol_min"]) else f"needs RVOL {ps['rvol_min']}+ (now {rv if rv is not None else 'unknown'})"
            add("opening_range_breakout", 1, f"a 15m close above the opening-range high {orh:.2f}", orh + 0.05 * A, mid - buf, "market", need)
            add("opening_range_breakout", -1, f"a 15m close below the opening-range low {orl:.2f}", orl - 0.05 * A, mid + buf, "market", need)
    pdh, pdl = levels.get("pdh"), levels.get("pdl")
    if pdh and 0 < pdh - c <= A:
        add("level_break_retest", 1, f"a 15m close above the prior-day high {pdh:.2f}, then a retest that holds", pdh + 0.05 * A, pdh - 2 * buf)
    if pdl and 0 < c - pdl <= A:
        add("level_break_retest", -1, f"a 15m close below the prior-day low {pdl:.2f}, then a retest that holds", pdl - 0.05 * A, pdl + 2 * buf)
    closes, vws = t["Close"].iloc[-3:], vw.iloc[-3:]
    v_now = float(vw.iloc[-1])
    if (closes < vws).all() and v_now - c <= A:
        add("vwap_reclaim", 1, f"a 15m close back above VWAP {v_now:.2f} on above-average volume", v_now + 0.1 * A,
            float(t["Low"].iloc[-3:].min()) - buf)
    if (closes > vws).all() and c - v_now <= A:
        add("vwap_reclaim", -1, f"a 15m close back below VWAP {v_now:.2f} on above-average volume", v_now - 0.1 * A,
            float(t["High"].iloc[-3:].max()) + buf)
    trend = 1 if reg_h == "trending up" else -1 if reg_h == "trending down" else 0
    if trend:
        e20 = float(ind.ema(t["Close"], p["indicators"]["ema_fast"]).iloc[-1])
        hi_v, lo_v = max(v_now, e20), min(v_now, e20)
        if trend > 0 and c > hi_v + ps["touch_atr"] * A:
            add("trend_pullback", 1, f"a pullback into VWAP / 20 EMA ({lo_v:.2f}-{hi_v:.2f}) and a Stochastic RSI turn up", hi_v + 0.2 * A, lo_v - 2 * buf)
        if trend < 0 and c < lo_v - ps["touch_atr"] * A:
            add("trend_pullback", -1, f"a bounce into VWAP / 20 EMA ({lo_v:.2f}-{hi_v:.2f}) and a Stochastic RSI turn down", lo_v - 0.2 * A, hi_v + 2 * buf)
    if vol.get("squeeze"):
        bb = ind.bollinger_width(t["Close"], *p["indicators"]["bollinger"])
        up, lo = float(bb["upper"].iloc[-1]), float(bb["lower"].iloc[-1])
        add("squeeze_breakout", 1, f"a 15m close above the upper band {up:.2f} on RVOL {ps['rvol_min']}+", up, float(t["Low"].iloc[-6:].min()) - buf, "market")
        add("squeeze_breakout", -1, f"a 15m close below the lower band {lo:.2f} on RVOL {ps['rvol_min']}+", lo, float(t["High"].iloc[-6:].max()) + buf, "market")
    return [x for x in out if x["risk"] <= ps["max_stop_atr"] * A]

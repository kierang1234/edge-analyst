"""The email trade check, v3 (from 10 Nov 2026). Completed 1H bars only; 4H bars are built from them. Same-day trades only.

In the user's order, each required:
  1. Liquidity: a sell-side or buy-side sweep that held (4H in the last 6 bars, or 1H in the last 12).
  2. Bias: 4H structure (last BOS/CHoCH) and 4H EMA 21 vs 50 agree, and there is a sweep of the liquidity AGAINST that
     bias (sell-side sweep for a long, buy-side for a short). The bias sets the direction; a sweep the other way is ignored.
  3. Break of structure on 1H the bias's way after the sweep.
  4. Major confluence: an IFVG, FVG or order block to enter from (IFVG preferred when one is in range).
  5. Same-day target: Target 1 at least 1R and a draw on liquidity at least MIN_DRAW_R away, reachable before the
     21:00 UK close-out, with at least MIN_HOURS_LEFT hours left.
Then direction, at least 2 of 3: Stochastic RSI turn, volume, EMA 8/21/50 stack.
Also checked and reported (they rank, they don't block): estimated order flow, SMT divergence (when a partner market is
given), equilibrium (discount for longs, premium for shorts), order block at the entry.

Every threshold is a fixed judgement call. UNTESTED: passing is not evidence that a trade works.
Order flow is estimated from where bars closed in their range (Yahoo has bars, not the tape)."""
from __future__ import annotations

from datetime import datetime, timezone
from zoneinfo import ZoneInfo

import pandas as pd

from . import confluence as v1
from . import confluence_v2 as v2
from . import smc

UK = ZoneInfo("Europe/London")
CLOSE_OUT_UK = (21, 0)    # every trade is closed by 21:00 UK: no overnight funding
FIRST_SIGNAL_UK = (8, 0)  # no signals before the London open
MIN_HOURS_LEFT = 2
SWEEP_4H_BARS, SWEEP_1H_BARS = 6, 12
ZONE_ATR, STOP_PAD_ATR = 1.5, 0.25
MIN_T1_R, MIN_DRAW_R = 1.0, 1.5
REACH_ATR_PER_HOUR = 1.0  # a target counts as reachable today if it is no more 1H ATRs away than hours left
VOL_BARS, VOL_BASE, VOL_SPIKE = 6, 20, 1.5
MIN_DIRECTION = 2

REQUIRED = ["1. Liquidity sweep", "2. Bias (4H structure + 4H EMAs)", "3. Break of structure", "4. Major confluence (IFVG / FVG / order block)", "5. Same-day target"]


def _fail(steps: list, why: str) -> dict:
    steps = steps + [(n, False, why) for n in REQUIRED[len(steps):]]
    return {"ok": False, "required": steps, "preferred": [], "plan": None, "side": None, "top": False}


def hours_left(last_bar_t: int) -> tuple:
    """(hours from the end of the last completed 1H bar to the 21:00 UK close-out, whether it's past the London open)."""
    end = datetime.fromtimestamp(last_bar_t + 3600, timezone.utc).astimezone(UK)
    cut = end.replace(hour=CLOSE_OUT_UK[0], minute=CLOSE_OUT_UK[1], second=0, microsecond=0)
    started = (end.hour, end.minute) >= FIRST_SIGNAL_UK and end.weekday() < 5
    return (cut - end).total_seconds() / 3600, started


def bias4(h4: list) -> int:
    """+1 bullish, -1 bearish, 0 when the 4H structure and 4H EMA 21/50 disagree."""
    z = smc.detect(h4)
    s = pd.Series([b["c"] for b in h4], dtype=float)
    ema = 1 if s.ewm(span=21, adjust=False).mean().iloc[-1] > s.ewm(span=50, adjust=False).mean().iloc[-1] else -1
    return z["trend"] if z["trend"] == ema else 0


def _sweeps(bars: list, z: dict, recent: int, tf_secs: int, h1: list) -> list:
    """Sweeps in the last `recent` bars whose level no later 1H close has given back."""
    n = len(bars)
    out = []
    for m in z["sweeps"]:
        if m["i"] < n - recent:
            continue
        after = bars[m["i"]]["t"] + tf_secs
        lost = any((b["c"] < m["p"]) if m["side"] == "bull" else (b["c"] > m["p"]) for b in h1 if b["t"] >= after)
        if not lost:
            out.append({**m, "t": bars[m["i"]]["t"], "wick": bars[m["i"]]["l"] if m["side"] == "bull" else bars[m["i"]]["h"], "tf": "4H" if tf_secs == v2.H4 else "1H"})
    return out


def _targets(entry: float, risk: float, long_: bool, pools: list, eq: float) -> tuple:
    r = lambda p: (p - entry) / risk if long_ else (entry - p) / risk
    order = sorted([p for p in pools if r(p) > 0], key=r)
    draw = next((p for p in order if r(p) >= MIN_DRAW_R), None)
    if draw is None:
        return None, None
    near = [p for p in order + [eq] if MIN_T1_R <= r(p) < r(draw)]
    return (min(near, key=r), draw) if near else (draw, None)


def evaluate(h1: list, partner: list | None = None, partner_name: str | None = None) -> dict:
    h4 = v2.to_4h(h1)
    if len(h1) < 60 or len(h4) < 30:
        return _fail([], "not enough bars")
    steps = []
    z1, z4 = smc.detect(h1), smc.detect(h4)
    A = z1["atr"]
    px = h1[-1]["c"]
    sw = _sweeps(h4, z4, SWEEP_4H_BARS, v2.H4, h1) + _sweeps(h1, z1, SWEEP_1H_BARS, 3600, h1)
    if not sw:
        return _fail([("1. Liquidity sweep", False, "no high or low swept and held recently (4H last 6 bars, 1H last 12)")], "needs a liquidity sweep first")
    desc = lambda m: f"{m['tf']} {'sell-side (lows)' if m['side'] == 'bull' else 'buy-side (highs)'} at {m['p']:,.2f}"
    steps.append(("1. Liquidity sweep", True, "; ".join(desc(m) for m in sorted(sw, key=lambda m: -m["t"])[:3]) + " swept and held"))

    b = bias4(h4)
    want = "bull" if b > 0 else "bear"
    with_bias = [m for m in sw if m["side"] == want] if b else []
    if not b:
        steps.append(("2. Bias (4H structure + 4H EMAs)", False, "4H structure and 4H EMAs disagree, so there is no clear bias"))
        return _fail(steps, "needs a clear bias")
    if not with_bias:
        steps.append(("2. Bias (4H structure + 4H EMAs)", False, f"4H bias is {'bullish' if b > 0 else 'bearish'}, but the only sweeps took the "
                      f"{'buy-side' if b > 0 else 'sell-side'} liquidity, which points against it"))
        return _fail(steps, "needs a sweep in line with the bias")
    long_ = b > 0
    side = "long" if long_ else "short"
    sweep = max(with_bias, key=lambda m: (m["tf"] == "4H", m["t"]))
    steps.append(("2. Bias (4H structure + 4H EMAs)", True, f"4H {'bullish' if long_ else 'bearish'}: last 4H structure break and EMA 21 vs 50 agree, and the "
                  f"{desc(sweep)} sweep took stops against it, so the direction is {side.upper()}"))

    n = len(h1)
    i_s = next((i for i, x in enumerate(h1) if x["t"] >= sweep["t"]), n - 1)
    bos = [m for m in z1["marks"] if m["kind"] != "Sweep" and m["side"] == want and m["i"] >= i_s]
    steps.append(("3. Break of structure", bool(bos), f"1H {bos[-1]['kind']} at {bos[-1]['p']:,.2f} after the sweep" if bos else "no 1H break of structure the bias's way since the sweep"))

    dist = lambda g: (px - g["top"] if px > g["top"] else 0) if long_ else (g["bot"] - px if px < g["bot"] else 0)
    usable = lambda g: (px >= g["bot"] if long_ else px <= g["top"]) and dist(g) <= ZONE_ATR * A
    inv = [g for g in v1.inversions(h1) if g["side"] == want]
    zones = ([{**g, "kind": "IFVG"} for g in inv if usable(g)] + [{**g, "kind": "FVG"} for g in z1["fvg"] if g["side"] == want and usable(g)] +
             [{**g, "kind": "Order block"} for g in z1["ob"] if g["side"] == want and usable(g)])
    rank = {"IFVG": 0, "FVG": 1, "Order block": 2}
    zone = min(zones, key=lambda g: (rank[g["kind"]], dist(g))) if zones else None
    steps.append(("4. Major confluence (IFVG / FVG / order block)", bool(zone),
                  f"{zone['kind']} {zone['bot']:,.2f} to {zone['top']:,.2f} to enter from" + (" (an inverse FVG: the strongest kind here)" if zone and zone["kind"] == "IFVG" else "")
                  if zone else f"no IFVG, FVG or order block within {ZONE_ATR} ATR on the trade's side"))
    if not zone:
        return _fail(steps, "needs an entry zone first")

    w = h4[-v2.RANGE_4H:]
    eq = (max(x["h"] for x in w) + min(x["l"] for x in w)) / 2
    entry = min(px, zone["top"]) if long_ else max(px, zone["bot"])
    stop = min(sweep["wick"], zone["bot"]) - STOP_PAD_ATR * A if long_ else max(sweep["wick"], zone["top"]) + STOP_PAD_ATR * A
    risk = abs(entry - stop)
    pool_side = "buy" if long_ else "sell"
    pools4 = [l["p"] for l in z4["liq"] if l["side"] == pool_side]
    pools = pools4 + [l["p"] for l in z1["liq"] if l["side"] == pool_side]
    t1, draw = _targets(entry, risk, long_, pools, eq) if risk > 0 else (None, None)
    left, started = hours_left(h1[-1]["t"])
    reach = abs(t1 - entry) / A if (t1 is not None and A) else None
    plan = None
    if t1 is not None and started and left >= MIN_HOURS_LEFT and reach is not None and reach <= left * REACH_ATR_PER_HOUR:
        sgn = 1 if long_ else -1
        rr = lambda p: round(sgn * (p - entry) / risk, 2) if p is not None else None
        plan = {"side": side, "entry": entry, "stop": stop, "tp1": t1, "tp2": draw, "rr_tp1": rr(t1), "rr_tp2": rr(draw), "risk_points": risk, "atr": A,
                "entry_note": "Now: price is inside the zone" if entry == px else f"Limit order at the {zone['kind']} edge"}
    if plan:
        d5 = f"T1 {t1:,.2f} ({plan['rr_tp1']}R, about {reach:.0f} 1H ATRs away)" + (f", draw on liquidity {draw:,.2f} ({plan['rr_tp2']}R)" if draw is not None else "") + f"; {left:.0f}h left before the 21:00 UK close-out"
    elif not started:
        d5 = "before the London open: no same-day signal"
    elif left < MIN_HOURS_LEFT:
        d5 = f"only {max(left, 0):.1f}h left before the 21:00 UK close-out"
    elif t1 is None:
        d5 = f"no target at least {MIN_DRAW_R}R away"
    else:
        d5 = f"Target 1 is about {reach:.0f} 1H ATRs away, too far to reach in the {left:.0f}h left today"
    steps.append(("5. Same-day target", plan is not None, d5))

    closes = [x["c"] for x in h1]
    k, d = v1.stoch_rsi(closes)
    vols = [x.get("v") or 0 for x in h1]
    base = vols[-VOL_BARS - VOL_BASE:-VOL_BARS]
    avg = sum(base) / len(base) if base else 0
    spike = max(vols[-VOL_BARS:]) / avg if avg else None
    sbar = h1[i_s].get("v") or 0
    pre = vols[max(0, i_s - 20):i_s]
    sweep_rvol = sbar / (sum(pre) / len(pre)) if pre and sum(pre) else None
    vol_ok = (spike is not None and spike >= VOL_SPIKE) or (sweep_rvol is not None and sweep_rvol >= 1.2)
    fmt = lambda x: "n/a" if x is None else f"{x:.0f}"
    ema_ok = v2.ema_stack(closes, long_)
    direction = [("Stochastic RSI", v1.stoch_turn(k, d, long_), f"%K {fmt(k[-1])} / %D {fmt(d[-1])}, needs a turn {'up from oversold' if long_ else 'down from overbought'}"),
                 ("Volume", vol_ok, (f"recent peak {spike:.1f}x normal" if spike is not None else "no volume on this feed") +
                  (f", sweep bar {sweep_rvol:.1f}x" if sweep_rvol is not None else "")),
                 ("EMA 8 / 21 / 50", ema_ok, "stacked the trade's way" if ema_ok else "not stacked the trade's way")]
    vol6 = sum(vols[-VOL_BARS:])
    flow = sum(v1.delta(h1)[-VOL_BARS:]) / vol6 if vol6 else None
    s = v1.smt(h1, partner, long_) if partner else None
    ok_eq = (entry < eq) if long_ else (entry > eq)
    ob = next((g for g in z1["ob"] if g["side"] == want and g["bot"] - A * .25 <= entry <= g["top"] + A * .25), None)
    extras = [("Order flow (estimated)", flow is not None and (flow if long_ else -flow) >= v1.MIN_FLOW, f"{flow * 100:+.0f}% net over {VOL_BARS} bars" if flow is not None else "no volume on this feed"),
              ("SMT divergence", bool(s), (f"against {partner_name}: {s['held']} held its {'low' if long_ else 'high'}" if s else f"none against {partner_name}") if partner else "not checked: no partner market on this timeframe"),
              ("Equilibrium", ok_eq, f"{'discount' if long_ else 'premium'} entry below/above the 4H midpoint {eq:,.2f}" if ok_eq else f"entry is on the wrong side of the 4H midpoint {eq:,.2f}"),
              ("Order block", bool(ob), f"order block at {ob['bot']:,.2f} to {ob['top']:,.2f} under the entry" if ob else "none at the entry")]
    n_dir = sum(1 for x in direction if x[1])
    ok = all(st[1] for st in steps) and n_dir >= MIN_DIRECTION
    top = ok and n_dir == 3 and sum(1 for x in extras if x[1]) >= 2
    bars_left = max(1, int(left))
    return {"ok": ok, "top": top, "required": steps, "preferred": direction + extras, "direction": n_dir, "plan": plan, "side": side, "z": z1, "eq": eq,
            "hold": ("intraday", f"today only: close by 21:00 UK at the latest ({left:.0f}h left), so there is no overnight funding", bars_left),
            "overlay": {"stoch": (k, d), "delta": v1.delta(h1), "ifvg": inv, "eq": eq, "smt": s, "partner": partner_name,
                        "sweep": {"i": min(i_s + (3 if sweep["tf"] == "4H" else 0), n - 1), "p": sweep["p"], "side": sweep["side"]}, "zone": zone, "draw": draw if draw is not None else t1}}

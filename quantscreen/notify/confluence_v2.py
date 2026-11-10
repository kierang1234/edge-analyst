"""The ordered trade check the emails use (v2). Completed 1H bars only; 4H bars are built from them.

In order, each step required:
  1. Volume: a recent 1H volume spike.
  2. Higher-timeframe liquidity sweep: a 4H swing high or low taken and reclaimed. Its side sets the direction.
  3. Confluence on 1H after the sweep: a break of structure (BOS or CHoCH) the trade's way, and an FVG, IFVG or
     order block to enter from.
  4. Targets: equilibrium of the 4H range or resting liquidity, with a draw at least 2R away.
Then confirmations, at least MIN_CONFIRM of: Stochastic RSI turn, EMA 8/21/50 stack, estimated order flow,
4H structure bias, and a draw that sits on the 4H chart. The hold time comes from how far the draw is in 1H ATRs.

Every threshold is a fixed judgement call. This rule set is UNTESTED: passing it is not evidence that a trade works.
Order flow is estimated from where bars closed in their range (Yahoo has bars, not the tape)."""
from __future__ import annotations

import pandas as pd

from . import confluence as v1
from . import smc

H4 = 4 * 3600
VOL_BARS, VOL_BASE, VOL_SPIKE = 6, 20, 1.5
HTF_SWEEP_BARS = 6      # the 4H sweep must be this recent (about a day)
RANGE_4H = 30           # 4H dealing range for equilibrium
ZONE_ATR, STOP_PAD_ATR = 1.5, 0.25
MIN_CONFIRM = 2
HOLD = [(6, "intraday", "a few hours: close it by the end of the session", 7),
        (30, "1-2 days", "one to two days: manage it on the 1H chart", 14),
        (None, "swing", "several days: manage it on the 4H chart", 35)]  # (max ATRs to the draw, label, advice, max hold in 1H bars)


def to_4h(h1: list) -> list:
    """4H bars (UTC buckets) from 1H bars. The last bucket is dropped unless the 1H data covers its end."""
    groups: dict = {}
    for b in h1:
        groups.setdefault(b["t"] // H4 * H4, []).append(b)
    out = []
    end = h1[-1]["t"] + 3600 if h1 else 0
    for t, g in sorted(groups.items()):
        if t + H4 > end:
            continue
        out.append({"t": t, "o": g[0]["o"], "h": max(x["h"] for x in g), "l": min(x["l"] for x in g), "c": g[-1]["c"], "v": sum(x.get("v") or 0 for x in g)})
    return out


def ema_stack(closes: list, long_: bool) -> bool:
    s = pd.Series(closes, dtype=float)
    e8, e21, e50 = (s.ewm(span=n, adjust=False).mean().iloc[-1] for n in (8, 21, 50))
    return e8 > e21 > e50 if long_ else e8 < e21 < e50


def hold_for(atrs: float) -> tuple:
    for lim, label, advice, bars in HOLD:
        if lim is None or atrs <= lim:
            return label, advice, bars
    return HOLD[-1][1:]


def _fail(steps: list, why: str) -> dict:
    names = ["1. Volume", "2. Higher-timeframe liquidity sweep", "3. Break of structure + FVG / IFVG / order block", "4. Targets: equilibrium or liquidity"]
    steps = steps + [(n, False, why) for n in names[len(steps):]]
    return {"ok": False, "required": steps, "preferred": [], "plan": None, "side": None}


def evaluate(h1: list, h4: list | None = None) -> dict:
    """Run the steps in order. 'ok' only when steps 1-4 pass and at least MIN_CONFIRM confirmations agree."""
    h4 = h4 if h4 is not None else to_4h(h1)
    if len(h1) < 60 or len(h4) < 30:
        return _fail([], "not enough bars")
    steps = []

    vols = [b.get("v") or 0 for b in h1]
    base = vols[-VOL_BARS - VOL_BASE:-VOL_BARS]
    avg = sum(base) / len(base) if base else 0
    spike = max(vols[-VOL_BARS:]) / avg if avg else None
    steps.append(("1. Volume", spike is not None and spike >= VOL_SPIKE,
                  f"peak 1H volume in the last {VOL_BARS} bars is {spike:.1f}x the {VOL_BASE} before (needs {VOL_SPIKE}x)" if spike is not None else "no volume on this feed"))

    z4 = smc.detect(h4)
    n4 = len(h4)
    last_t = h1[-1]["t"]
    held = lambda m: not any((b["c"] < m["p"]) if m["side"] == "bull" else (b["c"] > m["p"]) for b in h1 if b["t"] >= h4[m["i"]]["t"] + H4)
    cands = [m for m in z4["sweeps"] if m["i"] >= n4 - HTF_SWEEP_BARS and held(m) and
             not any((x["c"] < m["p"]) if m["side"] == "bull" else (x["c"] > m["p"]) for x in h4[m["i"] + 1:])]
    sweep = max(cands, key=lambda m: m["i"]) if cands else None
    if not sweep:
        steps.append(("2. Higher-timeframe liquidity sweep", False, f"no 4H high or low swept and held in the last {HTF_SWEEP_BARS} 4H bars"))
        return _fail(steps, "needs the 4H sweep first")
    long_ = sweep["side"] == "bull"
    side, want = ("long", "bull") if long_ else ("short", "bear")
    sweep_bar = h4[sweep["i"]]
    hours_ago = (last_t + 3600 - sweep_bar["t"] - H4) // 3600
    steps.append(("2. Higher-timeframe liquidity sweep", True,
                  f"4H {'lows' if long_ else 'highs'} at {sweep['p']:,.2f} swept and reclaimed, about {max(hours_ago, 0)}h ago, so the direction is {side.upper()}"))

    z1 = smc.detect(h1)
    A = z1["atr"]
    n = len(h1)
    i_s = next((i for i, b in enumerate(h1) if b["t"] >= sweep_bar["t"]), n - 1)
    px = h1[-1]["c"]
    bos = [m for m in z1["marks"] if m["kind"] != "Sweep" and m["side"] == want and m["i"] >= i_s]
    dist = lambda g: (px - g["top"] if px > g["top"] else 0) if long_ else (g["bot"] - px if px < g["bot"] else 0)
    usable = lambda g: (px >= g["bot"] if long_ else px <= g["top"]) and dist(g) <= ZONE_ATR * A
    inv = [g for g in v1.inversions(h1) if g["side"] == want]
    zones = ([{**g, "kind": "FVG"} for g in z1["fvg"] if g["side"] == want and usable(g)] + [{**g, "kind": "IFVG"} for g in inv if usable(g)] +
             [{**g, "kind": "Order block"} for g in z1["ob"] if g["side"] == want and usable(g)])
    zone = min(zones, key=dist) if zones else None
    ok3 = bool(bos) and bool(zone)
    detail3 = ((f"{bos[-1]['kind']} at {bos[-1]['p']:,.2f} after the sweep" if bos else "no break of structure the trade's way since the sweep") + "; " +
               (f"{zone['kind']} {zone['bot']:,.2f} to {zone['top']:,.2f} to enter from" if zone else f"no FVG, IFVG or order block within {ZONE_ATR} ATR"))
    steps.append(("3. Break of structure + FVG / IFVG / order block", ok3, detail3))
    if not zone:
        return _fail(steps, "needs an entry zone first")

    w = h4[-RANGE_4H:]
    eq = (max(b["h"] for b in w) + min(b["l"] for b in w)) / 2
    entry = min(px, zone["top"]) if long_ else max(px, zone["bot"])
    wick = sweep_bar["l"] if long_ else sweep_bar["h"]
    stop = min(wick, zone["bot"]) - STOP_PAD_ATR * A if long_ else max(wick, zone["top"]) + STOP_PAD_ATR * A
    risk = abs(entry - stop)
    pool_side = "buy" if long_ else "sell"
    pools4 = [l["p"] for l in z4["liq"] if l["side"] == pool_side]
    pools = pools4 + [l["p"] for l in z1["liq"] if l["side"] == pool_side]
    t1, draw = v1._targets(entry, risk, long_, pools, eq)
    final = draw if draw is not None else t1
    plan = None
    if t1 is not None and risk > 0:
        sgn = 1 if long_ else -1
        rr = lambda p: round(sgn * (p - entry) / risk, 2) if p is not None else None
        plan = {"side": side, "entry": entry, "stop": stop, "tp1": t1, "tp2": draw, "rr_tp1": rr(t1), "rr_tp2": rr(draw), "risk_points": risk, "atr": A,
                "entry_note": "Now: price is inside the zone" if entry == px else f"Limit order at the {zone['kind']} edge"}
    steps.append(("4. Targets: equilibrium or liquidity", plan is not None,
                  (f"T1 {t1:,.2f}" + (f", draw on liquidity {draw:,.2f}" if draw is not None else "") + f"; 4H equilibrium {eq:,.2f}") if plan else f"no target {v1.MIN_DRAW_R:.0f}R or more away"))

    k, d = v1.stoch_rsi([b["c"] for b in h1])
    vol6 = sum(vols[-VOL_BARS:])
    flow = sum(v1.delta(h1)[-VOL_BARS:]) / vol6 if vol6 else None
    fmt = lambda x: "n/a" if x is None else f"{x:.0f}"
    htf_draw = final is not None and (final == eq or any(abs(final - p) < 1e-9 for p in pools4))
    conf = [("Stochastic RSI", v1.stoch_turn(k, d, long_), f"%K {fmt(k[-1])} / %D {fmt(d[-1])}"),
            ("EMA 8 / 21 / 50", ema_stack([b["c"] for b in h1], long_), "stacked the trade's way" if ema_stack([b["c"] for b in h1], long_) else "not stacked the trade's way"),
            ("Order flow (estimated)", flow is not None and (flow if long_ else -flow) >= v1.MIN_FLOW, f"{flow * 100:+.0f}% net over {VOL_BARS} bars" if flow is not None else "no volume on this feed"),
            ("4H bias", z4["trend"] == (1 if long_ else -1), f"last 4H structure break was {'bullish' if z4['trend'] > 0 else 'bearish' if z4['trend'] < 0 else 'none'}"),
            ("4H draw", htf_draw, "the target is 4H liquidity or 4H equilibrium" if htf_draw else "the target is only on the 1H chart")]
    hold = hold_for(abs(final - entry) / A) if (plan and A) else HOLD[0][1:]
    ok = all(s[1] for s in steps) and sum(1 for c in conf if c[1]) >= MIN_CONFIRM
    sweep1 = {"i": min(i_s + 3, n - 1), "p": sweep["p"], "side": sweep["side"]}
    return {"ok": ok, "required": steps, "preferred": conf, "plan": plan, "side": side, "z": z1, "hold": hold, "eq": eq,
            "overlay": {"stoch": (k, d), "delta": v1.delta(h1), "ifvg": inv, "eq": eq, "smt": None, "partner": None, "sweep": sweep1, "zone": zone, "draw": final}}

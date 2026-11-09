"""The strict check every emailed trade must pass, and the plan built from it. Completed bars only.

Required: Stochastic RSI turn, estimated order flow, liquidity sweep, volume on the sweep, FVG or IFVG to enter from,
and a draw on liquidity at least MIN_DRAW_R away. Preferred (they rank trades, they don't block them): SMT divergence,
entry on the right side of equilibrium, order block at the entry. The thresholds are fixed judgement calls: this rule set
is UNTESTED, and passing it is not evidence that a trade will work.

Order flow is estimated from where each bar closed in its range (Yahoo has bars, not the tape)."""
from __future__ import annotations

import pandas as pd

from . import smc

SWEEP_BARS = 12       # the sweep must be this recent
FLOW_BARS = 6
MIN_FLOW = 0.10       # net share of volume on the trade's side, estimated
MIN_SWEEP_RVOL = 1.2  # sweep bar's volume against the mean of the 20 bars before it
ZONE_ATR = 1.5        # how close price must be to the FVG / IFVG
MIN_T1_R, MIN_DRAW_R = 1.0, 2.0
RANGE_BARS = 40       # dealing range for equilibrium
STOP_PAD_ATR = 0.25

# Correlated pairs for SMT divergence. Both must be on the same timeframe with shared bar times.
SMT_PARTNER = {"US100": "US500", "US500": "US100", "US30": "US500", "US2000": "US500", "DE40": "UK100", "UK100": "DE40",
               "GOLD": "SILVER", "SILVER": "GOLD", "EURUSD": "GBPUSD", "GBPUSD": "EURUSD", "BTCUSD": "ETHUSD", "ETHUSD": "BTCUSD"}
STOCK_PARTNER = "QQQ"


def partner_of(symbol: str, is_stock: bool) -> str | None:
    return STOCK_PARTNER if is_stock else SMT_PARTNER.get(symbol)


def stoch_rsi(closes: list, rsi_n: int = 14, stoch_n: int = 14, k_n: int = 3, d_n: int = 3) -> tuple:
    """(%K, %D), 0-100, oldest first, None until enough bars. Each value uses only closes up to that bar."""
    c = pd.Series(closes, dtype=float).diff()
    up = c.clip(lower=0).ewm(alpha=1 / rsi_n, adjust=False, min_periods=rsi_n).mean()
    dn = (-c.clip(upper=0)).ewm(alpha=1 / rsi_n, adjust=False, min_periods=rsi_n).mean()
    rsi = 100 - 100 / (1 + up / dn)
    lo, hi = rsi.rolling(stoch_n).min(), rsi.rolling(stoch_n).max()
    k = (((rsi - lo) / (hi - lo)) * 100).rolling(k_n).mean()
    d = k.rolling(d_n).mean()
    return tuple([None if pd.isna(x) else float(x) for x in s] for s in (k, d))


def stoch_turn(k: list, d: list, long_: bool, lookback: int = 5) -> bool:
    """Long: %K was oversold recently and is now above %D, and isn't already overbought. Short mirrors it."""
    recent = [x for x in k[-lookback:] if x is not None]
    if not recent or k[-1] is None or d[-1] is None:
        return False
    if long_:
        return min(recent) <= 20 and k[-1] > d[-1] and k[-1] < 80
    return max(recent) >= 80 and k[-1] < d[-1] and k[-1] > 20


def delta(bars: list) -> list:
    """Estimated buy minus sell volume per bar, from the close's position in the bar's range."""
    out = []
    for b in bars:
        rng = b["h"] - b["l"]
        out.append((b.get("v") or 0) * (2 * ((b["c"] - b["l"]) / rng if rng > 0 else 0.5) - 1))
    return out


def inversions(bars: list, recent: int = 40) -> list:
    """Inverse FVGs: a gap a later bar CLOSED through, which flips sides, and that no close has since reclaimed."""
    atr, n, out = smc._atr(bars), len(bars), []
    for i in range(2, n):
        a, c = bars[i - 2], bars[i]
        if c["l"] > a["h"] and c["l"] - a["h"] >= 0.15 * atr[i]:
            bot, top, flip, broke, back = a["h"], c["l"], "bear", lambda x: x["c"] < a["h"], lambda t: (lambda x: x["c"] > t)
        elif c["h"] < a["l"] and a["l"] - c["h"] >= 0.15 * atr[i]:
            bot, top, flip, broke, back = c["h"], a["l"], "bull", lambda x: x["c"] > a["l"], lambda t: (lambda x: x["c"] < t)
        else:
            continue
        j = next((j for j in range(i + 1, n) if broke(bars[j])), None)
        if j is None or j < n - recent:
            continue
        reclaimed = back(top if flip == "bear" else bot)
        if not any(reclaimed(bars[m]) for m in range(j + 1, n)):
            out.append({"side": flip, "top": top, "bot": bot, "i": j})
    return out


def smt(bars: list, other: list, long_: bool, k: int = 3, recent: int = 25) -> dict | None:
    """Last two confirmed swing lows (highs for a short): one market makes a new extreme and its partner doesn't."""
    if not other:
        return None
    theirs = {b["t"]: b for b in other}
    index = [i for i, b in enumerate(bars) if b["t"] in theirs]
    if len(index) < 30:
        return None
    a = [bars[i] for i in index]
    b = [theirs[x["t"]] for x in a]
    key, pick = ("l", min) if long_ else ("h", max)
    n = len(a)
    swings = [i for i in range(k, n - k) if sum(x[key] == pick(y[key] for y in a[i - k:i + k + 1]) for x in a[i - k:i + k + 1]) == 1 and pick(x[key] for x in a[i - k:i + k + 1]) == a[i][key]]
    if len(swings) < 2 or swings[-1] < n - recent:
        return None
    i1, i2 = swings[-2], swings[-1]
    near = lambda i: pick(x[key] for x in b[max(0, i - k):i + k + 1])
    new_a = a[i2][key] < a[i1][key] if long_ else a[i2][key] > a[i1][key]
    new_b = near(i2) < near(i1) if long_ else near(i2) > near(i1)
    if new_a == new_b:
        return None
    return {"i1": index[i1], "p1": a[i1][key], "i2": index[i2], "p2": a[i2][key], "held": "this market" if new_b else "the partner"}


def _targets(entry: float, risk: float, long_: bool, pools: list, eq: float) -> tuple:
    """(T1, T2): the draw is the nearest resting liquidity at least MIN_DRAW_R away; T1 is equilibrium or nearer liquidity if 1R or more away."""
    r = lambda p: (p - entry) / risk if long_ else (entry - p) / risk
    order = sorted([p for p in pools if r(p) > 0], key=r)
    draw = next((p for p in order if r(p) >= MIN_DRAW_R), None)
    if draw is None:
        return None, None
    near = [p for p in order + [eq] if MIN_T1_R <= r(p) < r(draw)]
    return (min(near, key=r), draw) if near else (draw, None)


def evaluate(card: dict, bars: list, partner: list | None = None, partner_name: str | None = None) -> dict:
    """Run every check on this card's side. 'ok' is True only if all the required ones pass."""
    plan0 = card.get("plan") or {}
    side = plan0.get("side") or card.get("side")
    if side not in ("long", "short") or len(bars) < 60:
        return {"ok": False, "required": [("Bias and enough bars", False, "no clear side or too little data")], "preferred": []}
    long_ = side == "long"
    want = "bull" if long_ else "bear"
    z = smc.detect(bars)
    A, n, px = z["atr"], len(bars), bars[-1]["c"]
    req, pref = [], []

    k, d = stoch_rsi([b["c"] for b in bars])
    fmt = lambda x: "n/a" if x is None else f"{x:.0f}"
    req.append(("Stochastic RSI", stoch_turn(k, d, long_), f"%K {fmt(k[-1])} / %D {fmt(d[-1])}, needs a turn {'up from oversold' if long_ else 'down from overbought'}"))

    vol = sum(b.get("v") or 0 for b in bars[-FLOW_BARS:])
    dl = delta(bars)
    flow = sum(dl[-FLOW_BARS:]) / vol if vol else None
    flow_ok = flow is not None and (flow if long_ else -flow) >= MIN_FLOW
    req.append(("Order flow (estimated)", flow_ok, f"{flow * 100:+.0f}% net over the last {FLOW_BARS} bars" if flow is not None else "no volume on this feed"))

    candidates = [m for m in z["sweeps"] if m["side"] == want and m["i"] >= n - SWEEP_BARS and
                  not any((b["c"] < m["p"]) if long_ else (b["c"] > m["p"]) for b in bars[m["i"] + 1:])]
    sweep = max(candidates, key=lambda m: m["i"]) if candidates else None
    req.append(("Liquidity sweep", bool(sweep), f"{'lows' if long_ else 'highs'} at {sweep['p']:,.2f} swept and reclaimed, {n - 1 - sweep['i']} bars ago" if sweep else f"no {'sell-side' if long_ else 'buy-side'} sweep held in the last {SWEEP_BARS} bars"))

    rvol = None
    if sweep:
        prior = [b.get("v") or 0 for b in bars[max(0, sweep["i"] - 20):sweep["i"]]]
        avg = sum(prior) / len(prior) if prior else 0
        rvol = (bars[sweep["i"]].get("v") or 0) / avg if avg else None
    req.append(("Volume on the sweep", rvol is not None and rvol >= MIN_SWEEP_RVOL, f"{rvol:.1f}x the prior 20 bars" if rvol is not None else "no sweep, or no volume on this feed"))

    inv = [g for g in inversions(bars) if g["side"] == want]
    dist = lambda g: (px - g["top"] if px > g["top"] else 0) if long_ else (g["bot"] - px if px < g["bot"] else 0)
    usable = lambda g: (px >= g["bot"] if long_ else px <= g["top"]) and dist(g) <= ZONE_ATR * A
    zones = [{**g, "kind": "FVG"} for g in z["fvg"] if g["side"] == want and usable(g)] + [{**g, "kind": "IFVG"} for g in inv if usable(g)]
    zone = min(zones, key=dist) if zones else None
    req.append(("FVG or IFVG to enter from", bool(zone), f"{zone['kind']} {zone['bot']:,.2f} to {zone['top']:,.2f}" if zone else f"none within {ZONE_ATR} ATR on the trade's side"))

    w = bars[-RANGE_BARS:]
    rhi, rlo = max(b["h"] for b in w), min(b["l"] for b in w)
    eq = (rhi + rlo) / 2
    plan, t1, draw = None, None, None
    entry = None
    if zone and sweep:
        entry = (min(px, zone["top"]) if long_ else max(px, zone["bot"]))
        wick = bars[sweep["i"]]["l"] if long_ else bars[sweep["i"]]["h"]
        stop = min(wick, zone["bot"]) - STOP_PAD_ATR * A if long_ else max(wick, zone["top"]) + STOP_PAD_ATR * A
        risk = abs(entry - stop)
        pools = [l["p"] for l in z["liq"] if l["side"] == ("buy" if long_ else "sell")]
        t1, draw = _targets(entry, risk, long_, pools, eq)
        if t1 is not None:
            sgn = 1 if long_ else -1
            rr = lambda p: round(sgn * (p - entry) / risk, 2) if p is not None else None
            plan = {"side": side, "entry": entry, "stop": stop, "tp1": t1, "tp2": draw, "rr_tp1": rr(t1), "rr_tp2": rr(draw), "risk_points": risk, "atr": A,
                    "entry_note": ("Now: price is inside the zone" if entry == px else f"Limit order at the {zone['kind']} edge")}
    final = draw if draw is not None else t1
    req.append(("Draw on liquidity", plan is not None, f"resting {'buy-side' if long_ else 'sell-side'} liquidity at {final:,.2f}" if plan else f"no untaken liquidity {MIN_DRAW_R:.0f}R or more away"))

    s = smt(bars, partner, long_) if partner else None
    pref.append(("SMT divergence", bool(s), f"against {partner_name}: {s['held']} held its {'low' if long_ else 'high'}" if s else (f"none against {partner_name}" if partner else "no partner data on this timeframe")))
    ok_eq = entry is not None and (entry < eq if long_ else entry > eq)
    pref.append(("Equilibrium", ok_eq, f"{'discount' if long_ else 'premium'} entry; range midpoint {eq:,.2f}" if ok_eq else f"entry isn't in {'discount' if long_ else 'premium'} (midpoint {eq:,.2f})"))
    ob = next((g for g in z["ob"] if g["side"] == want and entry is not None and g["bot"] - A * .25 <= entry <= g["top"] + A * .25), None)
    pref.append(("Order block", bool(ob), f"at {ob['bot']:,.2f} to {ob['top']:,.2f}" if ob else "none at the entry"))

    return {"ok": all(r[1] for r in req) and plan is not None, "required": req, "preferred": pref, "plan": plan, "side": side, "z": z,
            "overlay": {"stoch": (k, d), "delta": dl, "ifvg": inv, "eq": eq, "smt": s, "partner": partner_name, "sweep": sweep, "zone": zone, "draw": final}}


def passed(res: dict) -> int:
    return sum(1 for r in res["required"] if r[1])


def bonus(res: dict) -> int:
    return sum(1 for r in res["preferred"] if r[1])

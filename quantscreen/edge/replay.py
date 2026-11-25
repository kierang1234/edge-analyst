"""Replay the live engine bar by bar and simulate every call it would have made.

At each decision point (every closed 15m bar of the US session for trade mode) the SAME code path as the live site runs:
engine.snapshot.build_snapshot(..., as_of=t, bars=...) then engine.decision.decide(). The snapshot's look-ahead guard
raises if a bar from after t ever gets in. Every card is recorded, WAIT and AVOID included.

Fills (simulate): market = next bar's open; stop entry = the first bar trading through it within the entry window,
at the worse of the trigger and the open (gaps); limit = the first bar trading into the zone. Stop first on a bar that
touches both the stop and a target; a gap through the stop fills at the open. Half off at target 1 and the stop to
breakeven, the rest at target 2. The time stop exits at the next bar's open. Costs: the cost table's round trip
(spread + slippage + commission) in points, plus overnight funding if a position is held past the session.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from ..data.costs import overnight, round_trip
from ..engine.decision import decide, load_params
from ..engine.snapshot import WINDOW, build_snapshot

ET = "America/New_York"


def decision_times(t15: pd.DataFrame, start: pd.Timestamp | None, end: pd.Timestamp | None) -> list:
    """Close times of 15m bars from 09:45 to 15:30 ET on weekdays (the US session, before the time stop)."""
    et = t15.index.tz_convert(ET)
    m = et.hour * 60 + et.minute
    close = t15.index + pd.Timedelta(minutes=15)
    ok = (et.dayofweek < 5) & (m >= 9 * 60 + 30) & (m <= 15 * 60 + 15)
    out = close[ok]
    if start is not None:
        out = out[out >= start]
    if end is not None:
        out = out[out <= end]
    return list(out)


def _window(df: pd.DataFrame, t: pd.Timestamp, n: int, tf_min: int) -> pd.DataFrame:
    i = int(df.index.searchsorted(t - pd.Timedelta(minutes=tf_min), side="right"))
    return df.iloc[max(0, i - n - 2):i + 1]


def simulate(card: dict, after: pd.DataFrame, symbol: str, p: dict, fills: dict | None = None, financing: dict | None = None) -> dict:
    """after: the trigger bars from the first bar after the decision. Returns the trade's outcome in R after costs.
    fills (config/objective.json): market_delay_bars (a market entry fills that many bars late: retail reaction time; no trade
    if price has passed the stop or target 1 by then) and stop_slippage_atr (stop-market fills, entry and exit, slip this many
    15m ATRs). financing: CFD overnight estimate when data/costs.csv has none."""
    if fills is None or financing is None:
        from .objective import load_objective
        cfg = load_objective()
        fills = cfg["fills"] if fills is None else fills
        financing = cfg["financing"] if financing is None else financing
    delay = int(fills.get("market_delay_bars", 0))
    slip = float(fills.get("stop_slippage_atr", 0.0)) * float((card.get("volatility") or {}).get("atr") or 0.0)
    side = 1 if card["side"] == "long" else -1
    e, stop = card["entry"]["price"], card["stop"]["price"]
    t1 = card["targets"][0]["price"]
    t2 = card["targets"][1]["price"] if len(card["targets"]) > 1 else t1  # invest cards have one target (NVDA, 20 Nov 2026)
    risk = abs(e - stop)
    ts = pd.Timestamp(card["time_stop_utc"])
    valid = p["setups"]["entry_valid_bars"]
    o, h, l, c = (after[k].to_numpy(float) for k in ("Open", "High", "Low", "Close"))
    idx = after.index
    fill_i, fill = None, None
    if card["entry"]["type"] == "market":
        if delay >= len(after):
            return {"filled": False, "why": "no bar to fill on"}
        # price may run through the stop or target 1 while the trader reacts: that trade doesn't happen
        for j in range(delay):
            if (side > 0 and (l[j] <= stop or h[j] >= t1)) or (side < 0 and (h[j] >= stop or l[j] <= t1)):
                return {"filled": False, "why": "stop or target 1 reached before a delayed market fill"}
        if (o[delay] - stop) * side <= 0 or (t1 - o[delay]) * side <= 0:
            return {"filled": False, "why": "opened beyond the stop or target 1 before a delayed market fill"}
        fill_i, fill = delay, o[delay]
    for i in range(min(valid, len(after)) if fill_i is None else 0):
        if card["entry"]["type"] == "stop":
            if (side > 0 and h[i] >= e) or (side < 0 and l[i] <= e):
                fill_i, fill = i, (max(e, o[i]) if side > 0 else min(e, o[i])) + side * slip
                break
        else:  # limit
            lo, hi = card["entry"]["zone"]
            if (side > 0 and l[i] <= hi) or (side < 0 and h[i] >= lo):
                fill_i, fill = i, (min(o[i], hi) if side > 0 else max(o[i], lo))
                break
    if fill_i is None:
        return {"filled": False}
    if idx[fill_i] >= ts:  # a late signal plus the retail delay would fill at the time stop: no time left, no trade
        return {"filled": False, "why": "would fill at or after the time stop"}
    risk = abs(fill - stop) or risk
    legs, cur_stop, half_done, reason = [], stop, False, None
    mfe = mae = 0.0
    exit_i = None
    for i in range(fill_i, len(after)):
        if idx[i] >= ts and i > fill_i:  # time stop: out at this bar's open
            legs += [(o[i], 0.5 if half_done else 1.0)]
            exit_i, reason = i, "time stop"
            break
        fav = (h[i] - fill) / risk if side > 0 else (fill - l[i]) / risk   # best price reached, in R
        adv = (l[i] - fill) / risk if side > 0 else (fill - h[i]) / risk   # worst price reached, in R
        mfe, mae = max(mfe, fav), min(mae, adv)
        hit_stop = (side > 0 and l[i] <= cur_stop) or (side < 0 and h[i] >= cur_stop)
        if hit_stop:  # stop first; a gap through it fills at the open; a stop-market order slips
            px = ((min(cur_stop, o[i]) if side > 0 else max(cur_stop, o[i])) if i > fill_i else cur_stop) - side * slip
            legs += [(px, 0.5 if half_done else 1.0)]
            exit_i, reason = i, "breakeven stop" if half_done else "stop"
            break
        if not half_done and ((side > 0 and h[i] >= t1) or (side < 0 and l[i] <= t1)):
            legs.append((t1, 0.5))
            half_done, cur_stop = True, fill  # stop to breakeven
        if half_done and ((side > 0 and h[i] >= t2) or (side < 0 and l[i] <= t2)):
            legs.append((t2, 0.5))
            exit_i, reason = i, "target 2"
            break
    if exit_i is None:  # data ran out: mark at the last close
        legs.append((c[-1], 0.5 if half_done else 1.0))
        exit_i, reason = len(after) - 1, "open (marked at the last close)"
    gross = sum(side * (px - fill) * w for px, w in legs)
    cost = float(round_trip(symbol, fill))
    nights = max(0, (idx[exit_i].tz_convert(ET).normalize() - idx[fill_i].tz_convert(ET).normalize()).days)
    fin = 0.0
    if nights:
        fin = overnight(symbol, fill, nights, "long" if side > 0 else "short")
        if fin is None:  # no figure in data/costs.csv: the CFD financing estimate (config/objective.json)
            b, mk = financing.get("benchmark_pct_yr", 0.0), financing.get("markup_pct_yr", 0.0)
            rate = (b + mk) if side > 0 else max(0.0, mk - b)
            fin = fill * rate / 100 / 365 * nights
        cost += fin
    return {"filled": True, "fill": fill, "fill_utc": idx[fill_i].isoformat(), "exit_utc": idx[exit_i].isoformat(),
            "gross_r": gross / risk, "net_r": (gross - cost) / risk, "cost_r": cost / risk, "mfe_r": mfe, "mae_r": mae,
            "hold_bars": exit_i - fill_i + 1, "risk_points": risk, "exit_reason": reason, "financing_r": fin / risk if risk else 0.0,
            "fill_delay_bars": delay if card["entry"]["type"] == "market" else 0}


def forward_returns(t15: pd.DataFrame, at: pd.Timestamp, px: float, atr: float) -> dict:
    """Price change after the decision in ATRs: +1h, +4h, end of the session, +5 sessions (directional accuracy)."""
    i = int(t15.index.searchsorted(at))
    out = {}
    for name, k in (("1h", 4), ("4h", 16)):
        out[name] = (float(t15["Close"].iloc[i + k - 1]) - px) / atr if i + k - 1 < len(t15) else None
    day = t15.index.tz_convert(ET).date
    same = np.nonzero(day == (at - pd.Timedelta(minutes=1)).tz_convert(ET).date())[0]
    out["eod"] = (float(t15["Close"].iloc[same[-1]]) - px) / atr if len(same) and same[-1] >= i else None
    days = pd.unique(day[i:])
    if len(days) > 5:
        j = np.nonzero(day == days[5])[0][-1]
        out["5d"] = (float(t15["Close"].iloc[j]) - px) / atr
    else:
        out["5d"] = None
    return out


def replay_symbol(symbol: str, bars: dict, ctx: dict, events: list, start=None, end=None, params: dict | None = None) -> dict:
    """Every Decision Card for one market over the period, and the trades they'd have produced (one at a time)."""
    p = params or load_params()
    t15, h1, d1 = bars["15m"], bars["1h"], bars["1d"]
    cards, trades = [], []
    busy_until = None
    for at in decision_times(t15, start, end):
        snapbars = {"15m": _window(t15, at, WINDOW["15m"], 15), "1h": _window(h1, at, WINDOW["1h"], 60),
                    "1d": d1[d1.index < at.tz_convert(ET).normalize()].iloc[-WINDOW["1d"] - 2:]}
        ctxb = {k: v[v.index < at.tz_convert(ET).normalize()].iloc[-WINDOW["ctx"] - 2:] for k, v in ctx.items()}
        try:
            snap = build_snapshot(symbol, "trade", as_of=at, bars=snapbars, ctx_bars=ctxb, events=events, basis=0.0)
            card = decide(snap, p, edge={"setups": {}}, assume_edge=True)
        except Exception as ex:
            cards.append({"as_of": at.isoformat(), "symbol": symbol, "action": "ERROR", "error": f"{type(ex).__name__}: {ex}"[:160]})
            continue
        from ..engine.decision import time_stop
        row = {"as_of": at.isoformat(), "symbol": symbol, "action": card["action"], "setup_id": card.get("setup_id"), "side": card.get("side"),
               "conviction": card.get("conviction"), "group_total": card.get("group_total"), "aligned": len(card.get("aligned_groups") or []),
               "regime_1h": (card.get("regime") or {}).get("1h", {}).get("regime"), "regime_1d": (card.get("regime") or {}).get("1d", {}).get("regime"),
               "rr_t1": card.get("risk_reward_t1"), "wait": "; ".join(card.get("wait_reasons") or []), "avoid": "; ".join(card.get("avoid_reasons") or []),
               "hour_et": (at - pd.Timedelta(minutes=15)).tz_convert(ET).hour, "dow": (at - pd.Timedelta(minutes=15)).tz_convert(ET).dayofweek,
               "vix": (card.get("groups") or {}).get("context", {}).get("parts", {}).get("VIX change"),
               "qqq_trend": (card.get("groups") or {}).get("context", {}).get("parts", {}).get("QQQ trend (EMA 20 vs 50)"),
               "in_position": busy_until is not None and at < busy_until}
        px = card.get("price")
        atr = (card.get("volatility") or {}).get("atr")
        if px and atr:
            row.update({f"fwd_{k}": v for k, v in forward_returns(t15, at, px, atr).items()})
        if card["action"] in ("LONG", "SHORT") and not row["in_position"]:
            card["time_stop_utc"] = time_stop(snap, p)["at_utc"]
            after = t15[t15.index >= at]
            res = simulate(card, after, symbol, p)
            perfect = simulate(card, after, symbol, p, fills={"market_delay_bars": 0, "stop_slippage_atr": 0.0})
            row["filled"] = res["filled"]
            if not res["filled"] and perfect.get("filled"):
                row["missed_by_delay"] = True
            if res["filled"]:
                trades.append({**{k: row[k] for k in ("as_of", "symbol", "setup_id", "side", "conviction", "aligned", "regime_1h", "regime_1d",
                                                       "hour_et", "dow", "vix", "qqq_trend", "rr_t1")}, **res,
                               "entry": card["entry"]["price"], "stop": card["stop"]["price"], "t1": card["targets"][0]["price"],
                               "t2": card["targets"][1]["price"], "counter_trend": bool(card.get("counter_trend")),
                               "net_r_perfect_fill": perfect.get("net_r") if perfect.get("filled") else None})
                busy_until = pd.Timestamp(res["exit_utc"]) + pd.Timedelta(minutes=15)
        cards.append(row)
    return {"symbol": symbol, "cards": cards, "trades": trades, "random": random_baseline(symbol, t15, trades, cards, p)}


def random_baseline(symbol: str, t15: pd.DataFrame, trades: list, cards: list, p: dict, seed: int = 3) -> list:
    """For each real trade: a random decision time from the same market and period, a random side, a market entry, and the
    same stop distance and target multiples. The engine has an edge only if it beats this out of sample."""
    rng = np.random.default_rng(seed + sum(map(ord, symbol)))
    times = [pd.Timestamp(c["as_of"]) for c in cards if c.get("action") != "ERROR"]
    out = []
    for tr in trades:
        if not times:
            break
        at = times[int(rng.integers(0, len(times)))]
        side = 1 if rng.random() < 0.5 else -1
        after = t15[t15.index >= at]
        if len(after) < 2:
            continue
        e = float(after["Open"].iloc[0])
        r = tr["risk_points"]
        m1 = abs(tr["t1"] - tr["entry"]) / abs(tr["entry"] - tr["stop"])
        m2 = abs(tr["t2"] - tr["entry"]) / abs(tr["entry"] - tr["stop"])
        ts = (at.tz_convert(ET).normalize() + pd.Timedelta(hours=15, minutes=45)).tz_convert("UTC")
        card = {"side": "long" if side > 0 else "short", "entry": {"type": "market", "price": e, "zone": [e, e]}, "stop": {"price": e - side * r},
                "targets": [{"price": e + side * m1 * r}, {"price": e + side * m2 * r}], "time_stop_utc": ts.isoformat()}
        res = simulate(card, after, symbol, p)
        if res.get("filled"):
            out.append({"as_of": at.isoformat(), "symbol": symbol, "net_r": res["net_r"], "fill_utc": res["fill_utc"], "exit_utc": res["exit_utc"]})
    return out

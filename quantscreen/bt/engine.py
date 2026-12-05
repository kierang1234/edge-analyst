"""Fill and manage orders bar by bar (same rules as the journal's settlement):

- market orders fill at the next bar's open; stop orders on the first bar that trades through the
  entry (at the entry, or the open if it gapped through); "oco" = stop orders both ways, and a bar
  that would trigger both is skipped (the order of the two touches is unknowable).
- a bar touching both the stop and a target counts as stopped; a gap through the stop fills at the
  open (worse), a gap through a target at the open (better).
- R is measured against the planned risk |entry - stop| (the fill price for market orders).
- partial targets: each target closes its share; what's left exits at the stop, or at the close of
  the last bar (exit_by / max_bars / end of data). The stop is never moved.
- one trade at a time: an order signalled before the previous trade's exit bar is ignored.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from .costs import trade_cost


def _min_stop(order, ref, sgn):
    st = order["stop"]
    if order.get("min_dist"):
        st = min(st, ref - order["min_dist"]) if sgn > 0 else max(st, ref + order["min_dist"])
    return st


def _fill(order, o, h, l, n):
    """-> (fill bar, side, fill price, entry reference, stop) or None."""
    i, last = order["i"], min(order["valid_until"], n - 1)
    t = order["type"]
    for j in range(i + 1, last + 1):
        if t == "market":
            sgn, fill = order["side"], o[j]
            if "stop" in order and order["stop"] is not None:
                stop = order["stop"]
            else:
                stop = fill - sgn * order["stop_dist"]
            if order.get("max_dist"):
                stop = max(stop, fill - order["max_dist"]) if sgn > 0 else min(stop, fill + order["max_dist"])
            if order.get("min_dist"):  # S24-S39: a stop never closer than this to the fill (a stop a few cents away makes R meaningless)
                stop = min(stop, fill - order["min_dist"]) if sgn > 0 else max(stop, fill + order["min_dist"])
            return (j, sgn, fill, fill, stop) if sgn * (fill - stop) > 0 else None
        if t == "stop":
            sgn, e = order["side"], order["entry"]
            if (h[j] >= e) if sgn > 0 else (l[j] <= e):
                return j, sgn, (max(e, o[j]) if sgn > 0 else min(e, o[j])), e, _min_stop(order, e, sgn)
        if t == "limit":
            sgn, e = order["side"], order["entry"]
            if (l[j] <= e) if sgn > 0 else (h[j] >= e):
                return j, sgn, (min(e, o[j]) if sgn > 0 else max(e, o[j])), e, _min_stop(order, e, sgn)
        if t == "oco":
            up, dn = h[j] >= order["entry_long"], l[j] <= order["entry_short"]
            if up and dn:  # both triggered in one bar: assume the worst (filled, then stopped on the other side)
                return ("both", j)
            if up:
                return j, 1, max(order["entry_long"], o[j]), order["entry_long"], order["stop_long"]
            if dn:
                return j, -1, min(order["entry_short"], o[j]), order["entry_short"], order["stop_short"]
    return None


def run_orders(df: pd.DataFrame, orders: list, targets: list, symbol: str = "", setup: str = "",
               profiles: tuple = ("shares",), daily: bool = False, delay: int = 0) -> list:
    """delay: treat every signal as `delay` bars later (stress test: a slower entry)."""
    if delay:
        orders = [{**od, "i": od["i"] + delay, "valid_until": od["valid_until"] + delay} for od in orders]
    o, h, l, c = (df[k].to_numpy(float) for k in ("Open", "High", "Low", "Close"))
    n = len(df)
    idx = df.index
    dates = np.asarray(idx.tz_convert("America/New_York").date) if idx.tz is not None else np.asarray(idx.date)
    trades, busy_until = [], -1
    for od in sorted(orders, key=lambda x: x["i"]):
        if od["i"] <= busy_until or od["i"] >= n - 1:
            continue
        f = _fill(od, o, h, l, n)
        if f is None:
            continue
        if f[0] == "both":
            j = f[1]
            risk = abs(od["entry_long"] - od["stop_long"])
            fill = od["entry_long"]
            rec = {"symbol": symbol, "setup": setup, "side": "long", "signal_time": idx[od["i"]], "fill_time": idx[j],
                   "exit_time": idx[j], "signal_i": od["i"], "fill_i": j, "exit_i": j, "entry_ref": fill, "fill": fill,
                   "stop": od["stop_long"], "risk": risk, "risk_atr": risk / od["atr"] if od.get("atr") else None,
                   "exit_reason": "oco_both_sides", "nights": 0, "gross_r": -1.0, "mfe_r": 0.0, "mae_r": 1.0, "legs": "both sides in one bar"}
            for p in profiles:
                rec[f"net_r_{p}"] = -1.0 - trade_cost(p, symbol, fill, 0, 1, idx[j]) / risk
            trades.append(rec)
            busy_until = j
            continue
        j, sgn, fill, ref, stop = f
        risk = abs(ref - stop)
        if risk <= 0 or sgn * (ref - stop) <= 0:
            continue
        end = n - 1
        if od.get("exit_by") is not None:
            end = min(end, od["exit_by"])
        if od.get("max_bars"):
            end = min(end, j + od["max_bars"] - 1)
        if end < j:
            continue
        tps = [(ref + sgn * t["r"] * risk, t["size"], t["r"]) for t in targets]
        if od.get("target_px") is not None:  # one price target set by the rule (e.g. a liquidity level); replaces the R targets
            if sgn * (od["target_px"] - ref) <= 0:
                continue
            tps = [(float(od["target_px"]), 1.0, (od["target_px"] - ref) * sgn / risk)]
            if od.get("scale_r"):  # half off at scale_r R first, the rest at the price target
                tps = [(ref + sgn * od["scale_r"] * risk, 0.5, od["scale_r"]), (float(od["target_px"]), 0.5, tps[0][2])]
        hit = [False] * len(tps)
        remaining, gross, mfe, mae = 1.0, 0.0, 0.0, 0.0
        reason, exit_bar = None, end
        legs = []
        trail = od.get("trail")  # optional trailing distance (price units): uses the best price of EARLIER bars only
        best = sgn * fill
        for b in range(j, end + 1):
            if od.get("exit_open") is not None and b == od["exit_open"] and b > j:
                # search round 19: the rule's exit signal was seen on the previous close; sold at this bar's open
                gross += remaining * sgn * (o[b] - fill) / risk
                legs.append(("signal", b, o[b], remaining))
                remaining, reason, exit_bar = 0.0, "signal_exit", b
                break
            first = o[b] if b > j else fill
            fav, adv = (h[b], l[b]) if sgn > 0 else (-l[b], -h[b])
            mfe = max(mfe, (fav - sgn * fill) / risk)
            mae = max(mae, (sgn * fill - adv) / risk)
            if trail and b > j:
                stop = sgn * max(sgn * stop, best - trail)
            if adv <= sgn * stop:  # stop first
                px = min(sgn * stop, sgn * first) * sgn
                gross += remaining * sgn * (px - fill) / risk
                legs.append(("stop", b, px, remaining))
                remaining, reason, exit_bar = 0.0, "stop", b
                break
            for k, (tp, size, rr) in enumerate(tps):
                if not hit[k] and fav >= sgn * tp:
                    px = max(sgn * tp, sgn * first) * sgn
                    take = min(size, remaining)
                    gross += take * sgn * (px - fill) / risk
                    legs.append((f"tp{k + 1}", b, px, take))
                    remaining -= take
                    hit[k] = True
            if remaining <= 1e-9:
                reason, exit_bar = f"tp{len(tps)}", b
                break
            if od.get("cut_bars") and b == j + od["cut_bars"] - 1 and b < end and sgn * (c[b] - fill) <= 0:
                # search round 17 (the user's management): not in profit at the close of the cut_bars-th bar -> out at that close
                gross += remaining * sgn * (c[b] - fill) / risk
                legs.append(("cut", b, c[b], remaining))
                remaining, reason, exit_bar = 0.0, "cut", b
                break
            best = max(best, fav)
        if remaining > 1e-9:
            gross += remaining * sgn * (c[end] - fill) / risk
            legs.append(("time", end, c[end], remaining))
            if od.get("exit_by") == end:
                reason = "session_close"
            elif od.get("max_bars") and end == j + od["max_bars"] - 1:
                reason = "time"
            else:
                reason = "end_of_data"
            if any(hit):
                reason = "tp1+" + reason
            exit_bar = end
        nights = int((dates[exit_bar] - dates[j]).days)
        rec = {"symbol": symbol, "setup": setup, "side": "long" if sgn > 0 else "short",
               "signal_time": idx[od["i"]], "fill_time": idx[j], "exit_time": idx[exit_bar],
               "signal_i": od["i"], "fill_i": j, "exit_i": exit_bar, "entry_ref": ref, "fill": fill, "stop": stop,
               "risk": risk, "risk_atr": risk / od["atr"] if od.get("atr") else None, "exit_reason": reason, "nights": nights,
               "gross_r": gross, "mfe_r": mfe, "mae_r": mae,
               "legs": ";".join(f"{a}@{px:.4f}x{sz:g}" for a, _, px, sz in legs)}
        for p in profiles:
            rec[f"net_r_{p}"] = gross - trade_cost(p, symbol, fill, nights, sgn, idx[j]) / risk
        trades.append(rec)
        busy_until = exit_bar
    return trades

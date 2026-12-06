"""Bar-by-bar fills for the harness. Same semantics as bt.engine (and so the journal's settlement), plus the pieces the brief needs:

- entries: "market" fills at the open of bar i + 1 + delay (i = the completed signal bar); "at" fills at the open of a scheduled bar
  (known in advance, no delay); "oco" = buy-stop / sell-stop from bar i + 1 to valid_until (a bar triggering both = a full loss).
  No trade if the fill is already beyond the stop.
- stop first: a bar touching the stop and a target is stopped. A gap through the stop fills at the open (worse); a target gapped
  through fills at the open (better). Stop exits pay `stop_slip_atr` x ATR extra (validation_v3).
- exits: targets in R (partials), a trailing distance (best price of EARLIER bars), `exit_close_at` (close of that bar: a time stop
  or a session close), `exit_open_at` (open of that bar: a condition seen on the previous close), max_bars.
- one position at a time per market and variant.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from . import costs as C

STOP_SLIP_ATR = 0.05


def run(df: pd.DataFrame, orders: list, symbol: str, delay: int = 0, flip: bool = False, atr_col: str = "atr_bar",
        stop_slip_atr: float = STOP_SLIP_ATR) -> list:
    o, h, l, c = (df[k].to_numpy(float) for k in ("Open", "High", "Low", "Close"))
    a = df[atr_col].to_numpy(float) if atr_col in df else np.full(len(df), np.nan)
    idx = df.index
    n = len(df)
    nyd = np.asarray(idx.tz_convert("America/New_York").date) if idx.tz is not None else np.asarray(idx.date)
    out, busy = [], -1
    for od in sorted(orders, key=lambda x: x["i"]):
        i = od["i"]
        # a signal on the bar a trade exits at its close may fill on the next bar only when the order says so (opt-in: back-to-back
        # day trades, backtest lab batch 2); every other order keeps the old, stricter rule
        if (i < busy or (i == busy and not od.get("after_exit_ok"))) or i >= n - 1:
            continue
        typ = od.get("type", "market")
        if typ == "limit":  # rulebook U2/U3: a resting limit at e, from bar i+1 to valid_until; cancelled if price reaches
            if flip:           # `cancel_px` (T1 first) or a bar CLOSES beyond `cancel_close` (zone invalid) before the fill
                continue
            f = _limit(od, o, h, l, c, n)
            if f is None:
                continue
            j, sgn, fill, ref, stop = f
        elif typ == "oco":
            if flip:
                continue
            f = _oco(od, o, h, l, n)
            if f is None:
                continue
            if f[0] == "both":
                j = f[1]
                out.append(_rec(symbol, od, idx, i, j, j, 1, od["entry_long"], od["stop_long"], abs(od["entry_long"] - od["stop_long"]),
                                -1.0, "oco_both_sides", 0.0, 1.0, 0, a[i]))
                busy = j
                continue
            j, sgn, fill, ref, stop = f
        else:
            j = od["at"] if typ == "at" else i + 1 + delay
            if j >= n:
                continue
            sgn = od["side"] * (-1 if flip else 1)
            fill = ref = o[j]
            if od.get("stop_dist") is not None:
                stop = fill - sgn * od["stop_dist"]
            else:
                stop = od["stop"]
                if flip:
                    stop = 2 * fill - stop if np.isfinite(stop) else stop
        risk = abs(ref - stop)
        if not np.isfinite(risk) or risk <= 0 or sgn * (fill - stop) <= 0:
            continue
        end = n - 1
        if od.get("exit_close_at") is not None:
            end = min(end, od["exit_close_at"])
        if od.get("max_bars"):
            end = min(end, j + od["max_bars"] - 1)
        open_exit = od.get("exit_open_at")
        if open_exit is not None and open_exit <= j:
            continue
        if end < j:
            continue
        tps = [(ref + sgn * r * risk, size) for r, size in (od.get("targets") or [])]
        if od.get("target_prices"):  # liquidity targets as prices, e.g. [(T1, 0.5), (T2, 0.5)]
            tps = [(float(px), float(sz)) for px, sz in od["target_prices"] if sgn * (px - ref) > 0]
            if not tps:
                continue
        if od.get("target_px") is not None:
            tp = od["target_px"] if not flip else 2 * fill - od["target_px"]
            if sgn * (tp - ref) <= 0:
                continue
            tps = [(tp, 1.0)]
        hit = [False] * len(tps)
        be_from = 10 ** 12
        rem, gross, mfe, mae, reason, xb = 1.0, 0.0, 0.0, 0.0, None, end
        trail = od.get("trail")
        best = sgn * fill
        for b in range(j, end + 1):
            if open_exit is not None and b == open_exit:
                gross += rem * sgn * (o[b] - fill) / risk
                rem, reason, xb = 0.0, "signal_exit", b
                break
            first = o[b] if b > j else fill
            fav, adv = (h[b], l[b]) if sgn > 0 else (-l[b], -h[b])
            mfe = max(mfe, (fav - sgn * fill) / risk)
            mae = max(mae, (sgn * fill - adv) / risk)
            if trail and b > j:
                stop = sgn * max(sgn * stop, best - trail)
            if od.get("be_after_t1") and hit and hit[0] and b > be_from:  # T1 taken on an EARLIER bar: stop to breakeven
                stop = sgn * max(sgn * stop, sgn * fill)
            if adv <= sgn * stop:
                px = min(sgn * stop, sgn * first) * sgn
                gross += rem * sgn * (px - fill) / risk
                gross -= rem * stop_slip_atr * (a[i] if np.isfinite(a[i]) else 0.0) / risk
                rem, reason, xb = 0.0, "stop", b
                break
            for k, (tp, size) in enumerate(tps):
                if not hit[k] and fav >= sgn * tp:
                    px = max(sgn * tp, sgn * first) * sgn
                    take = min(size, rem)
                    if k == 0:
                        be_from = b
                    gross += take * sgn * (px - fill) / risk
                    rem -= take
                    hit[k] = True
            if rem <= 1e-9:
                reason, xb = f"tp{len(tps)}", b
                break
            best = max(best, fav)
        if rem > 1e-9:
            gross += rem * sgn * (c[end] - fill) / risk
            reason = ("tp1+" if any(hit) else "") + ("time" if (od.get("exit_close_at") == end or od.get("max_bars")) else "end_of_data")
            xb = end
        nights = int((nyd[xb] - nyd[j]).days)
        out.append(_rec(symbol, od, idx, i, j, xb, sgn, fill, stop, risk, gross, reason, mfe, mae, nights, a[i]))
        busy = xb
    return out


def _limit(od, o, h, l, c, n):
    sgn, e = od["side"], od["entry"]
    cp, cc = od.get("cancel_px"), od.get("cancel_close")
    for j in range(od["i"] + 1, min(od["valid_until"], n - 1) + 1):
        if cp is not None and ((h[j] >= cp) if sgn > 0 else (l[j] <= cp)) and not ((l[j] <= e) if sgn > 0 else (h[j] >= e)):
            return None  # target reached before the fill: cancelled
        if (l[j] <= e) if sgn > 0 else (h[j] >= e):
            stop = od["stop"] if od.get("stop") is not None else e - sgn * od["stop_dist"]
            return j, sgn, (min(e, o[j]) if sgn > 0 else max(e, o[j])), e, stop
        if cc is not None and ((c[j] < cc) if sgn > 0 else (c[j] > cc)):
            return None  # zone closed through before the fill: invalid
    return None


def _oco(od, o, h, l, n):
    for j in range(od["i"] + 1, min(od["valid_until"], n - 1) + 1):
        up, dn = h[j] >= od["entry_long"], l[j] <= od["entry_short"]
        if up and dn:
            return ("both", j)
        if up:
            return j, 1, max(od["entry_long"], o[j]), od["entry_long"], od["stop_long"]
        if dn:
            return j, -1, min(od["entry_short"], o[j]), od["entry_short"], od["stop_short"]
    return None


def _rec(symbol, od, idx, i, j, xb, sgn, fill, stop, risk, gross, reason, mfe, mae, nights, atr_i):
    return {"symbol": symbol, "side": int(sgn), "signal_i": i, "fill_i": j, "exit_i": xb, "signal_time": idx[i], "fill_time": idx[j],
            "exit_time": idx[xb], "fill": float(fill), "stop": float(stop), "risk": float(risk), "gross_r": float(gross),
            "exit_reason": reason, "mfe_r": float(mfe), "mae_r": float(mae), "nights": nights, "hold_bars": int(xb - j + 1),
            "atr": float(atr_i) if np.isfinite(atr_i) else None, **{k: od[k] for k in od.get("keep", ())}}


def add_costs(t: pd.DataFrame, mult: float = 1.0, fin_mult: float = 1.0, col: str = "net_r") -> pd.DataFrame:
    """Charge the CFD cost model in R: spread + slippage, and financing for every night held."""
    if t.empty:
        t[col] = []
        return t
    cost = [C.cost_price(s, f, n, sd, mult, fin_mult) for s, f, n, sd in zip(t["symbol"], t["fill"], t["nights"], t["side"])]
    t[col] = t["gross_r"].to_numpy(float) - np.asarray(cost) / t["risk"].to_numpy(float)
    return t

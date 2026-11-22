"""The user's short-term rule (22 Nov 2026, from their US100 chart): a break of structure on heavy volume in the break's direction,
traded to the next liquidity level. Registered before any run (strategy search round 5). Completed regular-session bars only.

Long (shorts are the mirror image: prices negated):
1. Structure: the last CONFIRMED swing high (a pivot with 2 lower highs each side, known only 2 bars after it).
2. Break of structure: a bar closes above it (the bar before closed at or below it), between 09:30 and 15:00 New York.
3. Volume: that bar closes up (close > open) on 1.5x or more the usual volume for that time of day (previous 20 sessions).
4. Target: the nearest liquidity above the break bar's close that is at least 1R away: the previous session's high, or a
   confirmed swing high from the last 5 sessions. No such level: no trade.
5. Entry at the next bar's open; stop 0.1 ATR beyond the last confirmed swing low (at most 4 ATR away); whole position out at
   the target, the stop, or the New York close.
Menu flags: htf_bias (4H EMA 21 > EMA 50 in the trade's direction), killzone (the break by 11:00), strong_close (the break bar
closes in the top quarter of its range)."""
from __future__ import annotations

import numpy as np
import pandas as pd

from .ict import BARS_PER_4H, _pivots
from .rules import _hm, atr, day_info


def _pivot_points(x: np.ndarray, n: int) -> list:
    """(confirmed_at, value) for every swing high of x (a pivot at p is confirmed at p + n)."""
    out = []
    for p in range(n, len(x) - n):
        w = x[p - n:p + n + 1]
        if x[p] == w.max() and (w == x[p]).sum() == 1:
            out.append((p + n, x[p]))
    return out


def _long(o, h, l, c, rv, d, a, ema_f, ema_s, cfg) -> list:
    e = cfg["entry"]
    n = e.get("swing_n", 2)
    w0, w1 = _hm(e.get("window", ["09:30", "15:00"])[0]), _hm(e.get("window", ["09:30", "15:00"])[1])
    sh, sl = _pivots(h, n, False), _pivots(l, n, True)
    piv = _pivot_points(h, n)
    pconf = np.array([p for p, _ in piv]) if piv else np.array([], int)
    pval = np.array([v for _, v in piv]) if piv else np.array([])
    m = len(c)
    pdh = np.full(m, np.nan)
    for s, t in zip(d["starts"][1:], d["ends"][1:]):
        pdh[s:t + 1] = h[d["first"][s - 1]:s].max()
    starts = d["starts"]
    out = []
    for b in range(1, m - 1):
        lvl = sh[b - 1]
        if np.isnan(lvl) or not (c[b - 1] <= lvl < c[b]) or not (w0 <= d["mins"][b] <= w1):
            continue
        if not (c[b] > o[b]) or np.nan_to_num(rv[b], nan=0) < e.get("rvol", 1.5) or np.isnan(a[b]) or np.isnan(sl[b]):
            continue
        stop = sl[b] - 0.1 * a[b]
        risk = c[b] - stop
        if risk <= 0 or risk > 4 * a[b]:
            continue
        k = int(np.searchsorted(starts, d["first"][b]))  # this session's number
        since = starts[max(0, k - 5)]
        cand = [pdh[b]] + [v for p, v in zip(pconf, pval) if since <= p - n and p <= b]
        cand = [x for x in cand if not np.isnan(x) and x >= c[b] + risk]
        if not cand:
            continue
        rng = h[b] - l[b]
        out.append({"i": b, "side": 1, "type": "market", "stop": float(stop), "target_px": float(min(cand)), "valid_until": b + 1,
                    "exit_by": int(d["last"][b]), "max_bars": None, "atr": float(a[b]),
                    "flags": {"htf_bias": bool(ema_f[b] > ema_s[b]), "killzone": bool(d["mins"][b] <= _hm("11:00")),
                              "strong_close": bool(rng > 0 and (c[b] - l[b]) / rng >= 0.75)}})
    return out


def orders(df: pd.DataFrame, cfg: dict) -> list:
    from ..book.filters import rvol
    if len(df) < 300:
        return []
    d = day_info(df)
    rv = rvol(df, intraday=True)
    per = BARS_PER_4H.get(cfg["timeframe"], 4)
    out = []
    for sgn in (1, -1):
        o, h, l, c = (sgn * df[x].to_numpy(float) for x in ("Open", "High", "Low", "Close"))
        if sgn < 0:
            h, l = l, h
        cs = pd.Series(c)
        ema_f, ema_s = cs.ewm(span=21 * per, adjust=False).mean().to_numpy(), cs.ewm(span=50 * per, adjust=False).mean().to_numpy()
        a = atr(pd.DataFrame({"High": h, "Low": l, "Close": c}, index=df.index))
        for od in _long(o, h, l, c, rv, d, a, ema_f, ema_s, cfg):
            if sgn < 0:
                od.update(side=-1, stop=-od["stop"], target_px=-od["target_px"])
            out.append(od)
    return sorted(out, key=lambda x: x["i"])

"""ICT / smart-money intraday model (strategy book S24-S29), on completed regular-session bars only.

Long (shorts are the mirror image: prices negated, same code):
1. Liquidity: the last CONFIRMED swing low (a pivot with `swing_n` higher lows each side; known only `swing_n` bars after it) and
   the previous session's low. A sweep bar trades below one of them and closes back above it.
2. Break of structure: within `bos_within` bars of the sweep (same session), a close above the last confirmed swing high.
3. Entry zone on the break bar, one per strategy: `fvg` (the latest bullish fair-value gap between sweep and break: low[j] > high[j-2];
   entry at its 50% point), `ifvg` (the latest bearish gap in the 6 bars before the sweep up to the break that price has closed
   above: an inverted FVG; entry at its top), `ob` (the last down-close candle from the sweep to the break: an order block; entry
   at its high). A limit order rests until `valid_bars` bars or 15:00 New York, whichever is first.
4. Stop: the sweep's extreme minus `stop_atr_buffer` ATR. Targets from the setup (1R / 2R). Everything is closed at the session's
   last bar (no overnight).
Confluence flags (the walk-forward menu): stoch_rsi (Stochastic RSI K under 20 between sweep and break), volume (sweep or break
bar at 1.5x the usual volume for that time of day), order_flow (estimated delta from sweep to break above 0), discount (entry at or
below the 50% equilibrium of the sweep-to-break range), htf_bias (the 4H trend agrees: EMA 21 > EMA 50 of 4H closes, built here
as the base timeframe's EMA of 21x / 50x the 4H bar length, using completed bars only).

Options added for S40-S44 (22 Nov 2026; defaults keep S24-S29 unchanged): `levels` (which liquidity counts: "swing", "pdl" = the
previous session's low, "or" = the opening range's low, known only once the range has closed, `or_minutes` after 09:30); zone
`ote` (a limit at the 70.5% retracement of the sweep-to-break leg); two more flags: killzone (break bar starts by 11:00 New York)
and draw_2r (the previous session's high, the opposite liquidity, is at least 2R above the entry)."""
from __future__ import annotations

import numpy as np
import pandas as pd

from .rules import _hm, atr, day_info, stoch_rsi_k

BARS_PER_4H = {"5m": 48, "15m": 16, "1h": 4, "4h": 1}


def _pivots(x: np.ndarray, n: int, low: bool) -> np.ndarray:
    """Last confirmed pivot value as of each bar (a pivot at p is confirmed at p + n)."""
    m = len(x)
    out = np.full(m, np.nan)
    last = np.nan
    for i in range(m):
        p = i - n
        if p - n >= 0:
            w = x[p - n:p + n + 1]
            if (low and x[p] == w.min() and (w == x[p]).sum() == 1) or (not low and x[p] == w.max() and (w == x[p]).sum() == 1):
                last = x[p]
        out[i] = last
    return out


def _long_orders(o, h, l, c, v, rv, d, a, k, cfg, ema_f, ema_s) -> list:
    e = cfg["entry"]
    n, K = e.get("swing_n", 2), e.get("bos_within", 8)
    zone, valid = e["zone"], e.get("valid_bars", 8)
    w0, w1 = _hm(e.get("window", ["09:30", "15:00"])[0]), _hm(e.get("window", ["09:30", "15:00"])[1])
    levels = e.get("levels", ["swing", "pdl"])
    sl, sh = _pivots(l, n, True), _pivots(h, n, False)
    m = len(c)
    # previous session's low and high, per bar
    pdl, pdh = np.full(m, np.nan), np.full(m, np.nan)
    for s, t in zip(d["starts"][1:], d["ends"][1:]):
        prev_s = d["first"][s - 1]
        pdl[s:t + 1] = l[prev_s:s].min()
        pdh[s:t + 1] = h[prev_s:s].max()
    orl = np.full(m, np.nan)  # opening-range low: usable from the first bar after the range closes
    if "or" in levels:
        or_end = _hm("09:30") + e.get("or_minutes", 30)
        for s, t in zip(d["starts"], d["ends"]):
            rng = [j for j in range(s, t + 1) if d["mins"][j] < or_end]
            if rng and rng[-1] < t:
                orl[rng[-1] + 1:t + 1] = l[rng[0]:rng[-1] + 1].min()
    delta = np.where(h > l, v * (2 * c - h - l) / np.where(h > l, h - l, 1), 0.0)
    out, i = [], 1
    while i < m - 1:
        lev = [x for name, x in (("swing", sl[i - 1]), ("pdl", pdl[i]), ("or", orl[i])) if name in levels and not np.isnan(x)]
        swept = [x for x in lev if l[i] < x < c[i]]
        if not swept or d["mins"][i] < w0 - 30 or d["mins"][i] > w1 or np.isnan(sh[i]) or np.isnan(a[i]):
            i += 1
            continue
        s, low_s, last = i, l[i], d["last"][i]
        b = None
        for j in range(s + 1, min(s + K, last) + 1):
            low_s = min(low_s, l[j])
            if c[j] > sh[j] and sh[j] > c[s]:
                b = j
                break
        if b is None or d["mins"][b] > w1:
            i += 1
            continue
        entry = None
        if zone == "fvg":
            for j in range(b, s + 1, -1):
                if l[j] > h[j - 2]:  # fvg_level (search round 8): how deep into the gap; 0.5 = its middle (default), 1 = its far edge
                    entry = l[j] - e.get("fvg_level", 0.5) * (l[j] - h[j - 2])
                    break
        elif zone == "ifvg":
            for j in range(b - 1, max(s - 6, 2) - 1, -1):
                top = l[j - 2]
                if h[j] < top and (c[j + 1:b + 1] > top).any():
                    entry = top
                    break
        elif zone == "ote":
            entry = h[s:b + 1].max() - e.get("ote_level", 0.705) * (h[s:b + 1].max() - low_s)  # ote_level: search round 7 option
        elif zone == "ob":
            for j in range(b - 1, s - 1, -1):
                if c[j] < o[j]:
                    entry = h[j]
                    break
        if entry is None or not (low_s < entry < c[b]) or np.isnan(a[b]):
            i = b + 1
            continue
        stop = low_s - e.get("stop_atr_buffer", 0.1) * a[b]
        if e.get("min_risk_atr") and entry - stop < e["min_risk_atr"] * a[b]:  # search round 10: skip small-stop setups (default off)
            i = b + 1
            continue
        rng_hi = h[s:b + 1].max()
        flags = {"stoch_rsi": bool(np.nanmin(k[s:b + 1]) < 20) if not np.all(np.isnan(k[s:b + 1])) else False,
                 "volume": bool(np.nan_to_num(np.nanmax(rv[[s, b]]), nan=0) >= 1.5),
                 "order_flow": bool(delta[s:b + 1].sum() > 0),
                 "discount": bool(entry <= (low_s + rng_hi) / 2),
                 "htf_bias": bool(ema_f[b] > ema_s[b]),
                 "killzone": bool(d["mins"][b] <= _hm("11:00")),
                 "draw_2r": bool(not np.isnan(pdh[b]) and pdh[b] >= entry + 2 * (entry - stop))}
        # fvg_eq_ahead (search round 12, the user's idea; used only by the search runner's `fvg_eq` exit, nothing else reads it):
        # the 50% level of the nearest bearish fair-value gap ABOVE the break close (h[j] < l[j-2], formed in this or the previous
        # session up to the break bar, never traded back to its middle since). Bars up to the break only: known at the signal bar.
        eq_ahead = None
        j0 = max(2, d["first"][d["first"][b] - 1] if d["first"][b] > 0 else d["first"][b])  # start of the previous session
        for j in range(b, j0 - 1, -1):
            if h[j] < l[j - 2] and h[j] > c[b]:
                mid = (h[j] + l[j - 2]) / 2
                if j == b or h[j + 1:b + 1].max() < mid:
                    eq_ahead = mid if eq_ahead is None else min(eq_ahead, mid)
        last_entry_bar = min(b + valid, last)
        while last_entry_bar > b and d["mins"][last_entry_bar] > w1:
            last_entry_bar -= 1
        out.append({"i": b, "side": 1, "type": "limit", "entry": float(entry), "stop": float(stop), "valid_until": int(max(last_entry_bar, b + 1)),
                    "exit_by": int(last), "max_bars": None, "atr": float(a[b]), "flags": flags,
                    "fvg_eq_ahead": None if eq_ahead is None else float(eq_ahead)})
        i = b + 1
    return out


def orders(df: pd.DataFrame, cfg: dict) -> list:
    """Limit orders (long and short) for the ICT model on regular-session bars."""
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
            h, l = l, h  # mirrored: the negated low is the new high
        cs = pd.Series(c)
        ema_f, ema_s = cs.ewm(span=21 * per, adjust=False).mean().to_numpy(), cs.ewm(span=50 * per, adjust=False).mean().to_numpy()
        mdf = pd.DataFrame({"High": h, "Low": l, "Close": c}, index=df.index)
        a = atr(mdf)
        k = stoch_rsi_k(cs)
        for od in _long_orders(o, h, l, c, df["Volume"].to_numpy(float), rv, d, a, k, cfg, ema_f, ema_s):
            if sgn < 0:
                od.update(side=-1, entry=-od["entry"], stop=-od["stop"],
                          fvg_eq_ahead=None if od["fvg_eq_ahead"] is None else -od["fvg_eq_ahead"])
            out.append(od)
    return sorted(out, key=lambda x: x["i"])

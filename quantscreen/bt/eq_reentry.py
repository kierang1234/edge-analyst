"""Missed-move re-entry (strategy search round 31, X3101; registered before any run in setups/search/X3101_v1.json).

The user's idea (8 Dec 2026): a setup marked 'stay away' because price already ran often comes back. Long side (shorts mirrored):
1. Move: a bar inside `window` (New York) CLOSES above the most recent confirmed swing high; L = lowest low from the latest confirmed
   swing low (same session) to that bar.
2. Missed: price trades >= run_atr ATR above the break close and H - L >= min_leg_atr ATR (H = highest high before the retrace).
3. Retrace: within retrace_bars a bar's low reaches EQ = (H + L) / 2; any low below L first cancels the leg.
4. Confirmation within conf_bars after the touch (a low below L cancels): a CLOSE above the latest confirmed swing high formed after H
   (else the touch bar's high) AND a bullish FVG completed on that bar or the one before (gap >= fvg_min_atr ATR), or a close above the
   top of a bearish FVG formed during the retrace (IFVG reclaimed: flag ifvg). Flag deep = the retrace reached L + deep_frac (H - L).
5. Market entry at the next bar's open (signal by entry_until), stop stop_atr_buffer ATR under the lowest low since the touch (the book's
   min_stop_atr floor applies), liq_px = H (skipped if under min_r_to_liq R from the signal close), flat by the session close.
Completed bars only: every decision at bar j uses bars <= j; swings are confirmed (pivot + n bars closed)."""
from __future__ import annotations

import numpy as np
import pandas as pd

from ..engine.smc.blocks import confirmed_swings
from .archetypes import _mirror
from .rules import _hm, atr, day_info


def _long(df: pd.DataFrame, cfg: dict) -> list:
    e = cfg["entry"]
    d = day_info(df)
    h, l, c = (df[x].to_numpy(float) for x in ("High", "Low", "Close"))
    a = atr(df)
    n = int(e.get("swing_n", 2))
    sw = confirmed_swings(h, l, n)
    sh, sh_i, sl_i = sw["sh"], sw["sh_i"], sw["sl_i"]
    mins = d["mins"]
    w0, w1, until = _hm(e["window"][0]), _hm(e["window"][1]), _hm(e["entry_until"])
    out = []
    for s, t in zip(d["starts"], d["ends"]):
        i = s + 1
        while i <= t:
            lvl = sh[i - 1]  # the swing confirmed by the previous close (each break counted at its first close above)
            if not (w0 <= mins[i] <= w1) or np.isnan(lvl) or np.isnan(a[i]) or not (c[i] > lvl >= c[i - 1]):
                i += 1
                continue
            p0 = int(sl_i[i]) if sl_i[i] >= s else s
            L = float(l[p0:i + 1].min())
            res = _follow(i, t, L, h, l, c, a, sh, sh_i, mins, until, e)
            if res is not None:
                out.append(res)
                i = res["_end"] + 1
            else:
                i += 1
    for od in out:
        od.pop("_end", None)
    return out


def _follow(i, t, L, h, l, c, a, sh, sh_i, mins, until, e):
    """Walk forward from the break bar i using completed bars only. Returns an order or None."""
    H, h_idx, k = h[i], i, None
    ran = False
    for b in range(i + 1, min(t, i + int(e["retrace_bars"])) + 1):
        if l[b] < L:
            return None
        eq = (H + L) / 2
        if ran and H - L >= e["min_leg_atr"] * a[i] and l[b] <= eq:
            k = b
            break
        if h[b] > H:
            H, h_idx = h[b], b
        if H >= c[i] + e["run_atr"] * a[i]:
            ran = True
    if k is None:
        return None
    deep = bool(l[k] <= L + e["deep_frac"] * (H - L))
    plow = l[k]
    bear_fvgs = []  # bearish FVGs formed during the retrace: (born bar, top)
    for m in range(h_idx + 2, k + 1):
        if h[m] < l[m - 2] and l[m - 2] - h[m] >= e["fvg_min_atr"] * a[m]:
            bear_fvgs.append((m, l[m - 2]))
    for j in range(k + 1, min(t, k + int(e["conf_bars"])) + 1):
        if mins[j] > until:
            return None
        if l[j] < L:
            return None
        plow = min(plow, l[j])
        deep = deep or bool(l[j] <= L + e["deep_frac"] * (H - L))
        if h[j] < l[j - 2] and l[j - 2] - h[j] >= e["fvg_min_atr"] * a[j]:
            bear_fvgs.append((j, l[j - 2]))
        m_lvl = sh[j - 1] if sh_i[j - 1] > h_idx else np.nan  # a lower high confirmed after H, known by the previous close
        if np.isnan(m_lvl):
            m_lvl = h[k]
        if not c[j] > m_lvl or np.isnan(a[j]):
            continue
        fvg = any(h[x - 2] < l[x] and l[x] - h[x - 2] >= e["fvg_min_atr"] * a[x] for x in (j, j - 1) if x >= 2)
        ifvg = any(c[j] > top for born, top in bear_fvgs if born < j)
        if not (fvg or ifvg):
            continue
        stop = plow - e["stop_atr_buffer"] * a[j]
        risk = max(c[j] - stop, 0.5 * a[j])
        if H - c[j] < e["min_r_to_liq"] * risk:
            return None
        return {"i": int(j), "type": "market", "side": 1, "stop": float(stop), "valid_until": int(j) + 1, "exit_by": int(t),
                "max_bars": None, "atr": float(a[j]), "liq_px": float(H), "flags": {"ifvg": bool(ifvg), "deep": deep}, "_end": j}
    return None


def orders(df: pd.DataFrame, cfg: dict) -> list:
    out = []
    sides = {"long": (1,), "short": (-1,)}.get(cfg.get("direction"), (1, -1))
    for sgn in sides:
        for od in _long(_mirror(df, sgn), cfg):
            if sgn < 0:
                od.update(side=-1, stop=-od["stop"], liq_px=-od["liq_px"])
            out.append(od)
    return sorted(out, key=lambda x: x["i"])

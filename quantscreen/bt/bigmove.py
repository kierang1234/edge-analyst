"""Big moves of the day (strategy search round 17, 1 Dec 2026; rules in setups/intraday/bigmove_*.json, registered before any run).

Built from the root-cause study (research/rootcause.py): trade only with the daily trend, a stop well outside 15-minute noise
(>= `min_stop_datr` daily ATR from the signal close), and hold to the close or trail so a big day pays for the small losses.
Long side written once; archetypes._both mirrors the bars for shorts (a mirrored up trend is a down trend).

- opening_drive: opening range 09:30-`or_end` New York. Up trend (prior close above its 20-day average): the first bar between
  `window` that CLOSES above the range high signals (a close below the range low first cancels the day); buy at the next bar's open.
  Stop: the range midpoint, never closer than min_stop_datr daily ATR below the signal close.
- midday_trend: the bar that closes at `signal_close`. Up trend AND close >= open + min_move_datr daily ATR AND in the top
  `top_frac` of the day's range so far AND above the session VWAP: buy at the next bar's open. Stop: the midpoint of the day's
  range so far, never closer than min_stop_datr daily ATR.
Every order carries `trail_px` (trail_datr daily ATR, used by the `trail` exit) and flags for the menu (all known by the signal bar):
rvol_open (09:30-10:00 volume >= 1.5x its average over the previous 20 sessions), compression (the prior session was an NR7 or
an inside day), wide_or (the 09:30-10:00 range >= 0.35 daily ATR). Completed bars only; flat by the session's last bar.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from .archetypes import _both
from .rules import _hm, day_info, session_vwap
from .wide import _sessions


def _day_flags(df: pd.DataFrame, d: dict, or_end: int) -> dict:
    """Per session: opening range high/low/volume and the menu flags."""
    h, l, v = (df[x].to_numpy(float) for x in ("High", "Low", "Volume"))
    mins = d["mins"]
    n = len(d["starts"])
    orh, orl, orv, orlast = (np.full(n, np.nan) for _ in range(4))
    sh = np.array([h[s:e + 1].max() for s, e in zip(d["starts"], d["ends"])])
    sl = np.array([l[s:e + 1].min() for s, e in zip(d["starts"], d["ends"])])
    for j, (s, e) in enumerate(zip(d["starts"], d["ends"])):
        k = [i for i in range(s, e + 1) if mins[i] < or_end]
        step = int(mins[s + 1] - mins[s]) if e > s else 15
        if k and mins[k[-1]] + step >= or_end and mins[k[0]] <= _hm("09:30"):
            orh[j], orl[j] = h[k[0]:k[-1] + 1].max(), l[k[0]:k[-1] + 1].min()
            orv[j], orlast[j] = v[k[0]:k[-1] + 1].sum(), k[-1]
    rvol = orv / pd.Series(orv).rolling(20, min_periods=10).mean().shift(1).to_numpy()
    rng = sh - sl
    nr7 = np.r_[False, (pd.Series(rng).rolling(7).min().to_numpy() >= rng)[:-1]]  # PRIOR session was the narrowest of its last 7
    inside = np.r_[False, False, ((sh[1:-1] <= sh[:-2]) & (sl[1:-1] >= sl[:-2]))]  # PRIOR session inside the one before it
    return {"orh": orh, "orl": orl, "orlast": orlast, "rvol_open": np.nan_to_num(rvol, nan=0.0) >= 1.5, "compression": nr7 | inside}


def _long(df: pd.DataFrame, cfg: dict) -> list:
    e = cfg["entry"]
    d = day_info(df)
    S = _sessions(df, d)
    F = _day_flags(df, d, _hm(e.get("or_end", "10:00")))
    o, h, l, c = (df[x].to_numpy(float) for x in ("Open", "High", "Low", "Close"))
    mins = d["mins"]
    vw = session_vwap(df, d) if e["kind"] == "midday_trend" else None
    k_stop, k_trail = float(e["min_stop_datr"]), float(e["trail_datr"])
    out = []
    for j, (s, t) in enumerate(zip(d["starts"], d["ends"])):
        da, pdc, ma = S["datr"][j], S["pdc"][j], S["sma20"][j]
        if np.isnan(da) or np.isnan(pdc) or np.isnan(ma) or not pdc > ma or np.isnan(F["orh"][j]):
            continue  # long side: up trend only (the mirror gives the short side in a down trend)
        flags = {"rvol_open": bool(F["rvol_open"][j]), "compression": bool(F["compression"][j]),
                 "wide_or": bool(F["orh"][j] - F["orl"][j] >= 0.35 * da)}
        sig = None
        if e["kind"] == "opening_drive":
            w0, w1 = _hm(e["window"][0]), _hm(e["window"][1])
            for i in range(int(F["orlast"][j]) + 1, t):
                if c[i] < F["orl"][j]:
                    break  # the day went the other way first
                if c[i] > F["orh"][j]:
                    if w0 <= mins[i] + 15 <= w1:  # bar closes inside the window
                        sig = (i, min((F["orh"][j] + F["orl"][j]) / 2, c[i] - k_stop * da))
                    break
        elif e["kind"] == "midday_trend":
            want = _hm(e["signal_close"])
            i = next((i for i in range(s, t) if mins[i] + 15 == want), None)
            if i is not None:
                hi, lo = h[s:i + 1].max(), l[s:i + 1].min()
                if c[i] - o[s] >= e["min_move_datr"] * da and c[i] >= hi - e["top_frac"] * (hi - lo) and c[i] > vw[i]:
                    sig = (i, min((hi + lo) / 2, c[i] - k_stop * da))
        if sig is None:
            continue
        i, stop = sig
        out.append({"i": int(i), "type": "market", "valid_until": int(i) + 1, "side": 1, "stop": float(stop), "exit_by": int(t),
                    "max_bars": None, "trail_px": float(k_trail * da), "flags": flags})
    return out


def orders(df: pd.DataFrame, cfg: dict) -> list:
    return _both(df, cfg, _long)

"""E19 Noise-boundary momentum (brief S19; Zarattini, Aziz & Barbon 2024). Rules: research/registry.md.

Own simulator: the trailing stop is checked only at check-bar closes and exits at the next bar's open (as in the paper).
Flipped baseline = the same entries and exit times, other side.
"""
from __future__ import annotations

from itertools import product

import numpy as np
import pandas as pd

from research.harness.helpers import CLOSE_OUT_TOD, trend_side

META = {"id": "E19", "name": "Noise-boundary momentum", "brief": "S19", "tier": 1, "tf": "15m", "groups": ["indices", "commod_etf"],
        "max_days": 0}


def grid():
    return [{"id": f"L{L}_{k}m_{t}", "L": L, "every": k, "trend": t} for L, k, t in product((14, 20), (30, 60), ("off", "on"))]


def sigma(df: pd.DataFrame, L: int) -> np.ndarray:
    mv = (df["Close"] / df["day_open"] - 1).abs()
    pv = pd.DataFrame({"d": df["date"], "t": df["tod"], "m": mv}).pivot_table(index="d", columns="t", values="m")
    sg = pv.rolling(L, min_periods=L).mean().shift(1)  # previous L sessions only
    st = sg.stack()
    return pd.Series(list(zip(df["date"], df["tod"]))).map(st.to_dict()).to_numpy(float)


def simulate(df, v, symbol, delay=1, flip=False):
    sg = sigma(df, v["L"])
    o, c = df["Open"].to_numpy(float), df["Close"].to_numpy(float)
    up = np.maximum(df["day_open"], df["prev_close"]).to_numpy(float) * (1 + sg)
    lo = np.minimum(df["day_open"], df["prev_close"]).to_numpy(float) * (1 - sg)
    vw, A = df["vwap"].to_numpy(float), df["atr_bar"].to_numpy(float)
    tod = df["tod"].to_numpy()
    close_t = tod + 15
    check = (close_t >= 600) & (close_t <= 930) & (close_t % v["every"] == 0)
    tr = trend_side(df)
    day = df["date"].to_numpy()
    idx = df.index
    out = []
    n = len(df)
    i = 0
    pos = None
    while i < n:
        if pos is None:
            if check[i] and np.isfinite(up[i]) and np.isfinite(vw[i]):
                s = 1 if (c[i] > up[i] and c[i] > vw[i]) else -1 if (c[i] < lo[i] and c[i] < vw[i]) else 0
                if s and v["trend"] == "on" and tr[i] != s:
                    s = 0
                j = i + 1 + delay
                if s and j < n and day[j] == day[i] and tod[j] <= CLOSE_OUT_TOD:
                    lvl = max(up[i], vw[i]) if s > 0 else min(lo[i], vw[i])
                    risk = s * (o[j] - lvl)
                    if risk > 0.1 * A[i]:
                        pos = {"s": s, "i": i, "j": j, "risk": risk, "fill": o[j]}
                        i = j
                        continue
            i += 1
            continue
        s, j = pos["s"], pos["j"]
        last = (i + 1 >= n) or day[i + 1] != day[i] or tod[i] >= CLOSE_OUT_TOD
        exit_px = None
        if check[i] and i >= j:
            lvl = max(up[i], vw[i]) if s > 0 else min(lo[i], vw[i])
            if np.isfinite(lvl) and s * (c[i] - lvl) < 0 and not last:
                exit_px, xi, why = o[i + 1], i + 1, "trailing_stop"
        if exit_px is None and last:
            exit_px, xi, why = c[i], i, "time"
        if exit_px is not None:
            g = s * (exit_px - pos["fill"]) / pos["risk"]
            sd = -s if flip else s
            out.append({"symbol": symbol, "side": sd, "signal_i": pos["i"], "fill_i": j, "exit_i": xi, "signal_time": idx[pos["i"]],
                        "fill_time": idx[j], "exit_time": idx[xi], "fill": pos["fill"], "stop": pos["fill"] - sd * pos["risk"],
                        "risk": pos["risk"], "gross_r": -g if flip else g, "exit_reason": why, "mfe_r": np.nan, "mae_r": np.nan,
                        "nights": 0, "hold_bars": int(xi - j + 1), "atr": A[pos["i"]]})
            pos = None
            i = xi + 1 if xi == i + 1 else i + 1
            continue
        i += 1
    return out

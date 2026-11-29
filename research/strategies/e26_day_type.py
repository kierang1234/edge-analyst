"""E26 Day-type switch (brief S26): momentum on trend days, opening-range fades on range days. Rules: research/registry.md."""
from __future__ import annotations

from itertools import product

import numpy as np

from research.harness.helpers import bar_at, session_exit, trend_side

META = {"id": "E26", "name": "Day-type switch", "brief": "S26", "tier": 2, "tf": "15m", "groups": ["indices", "commod_etf"], "max_days": 0}


def grid():
    return [{"id": f"th{t}_{f}", "theta": t, "trend": f} for t, f in product((0.25, 0.4), ("off", "on"))]


def signals(df, v, symbol):
    o, h, l, c = (df[k].to_numpy(float) for k in ("Open", "High", "Low", "Close"))
    vw, da = df["vwap"].to_numpy(float), df["datr"].to_numpy(float)
    b1015, b0945 = bar_at(df, 10 * 60 + 15), bar_at(df, 9 * 60 + 45)
    ex = session_exit(df)
    tr = trend_side(df)
    first = np.flatnonzero(np.r_[True, df["date"].to_numpy()[1:] != df["date"].to_numpy()[:-1]])
    out = []
    for d0 in first:
        i, k10 = b1015[d0], b0945[d0]
        if i < 0 or k10 < 0 or not np.isfinite(da[i]) or not np.isfinite(vw[i]):
            continue
        orh, orl = h[d0:i + 1].max(), l[d0:i + 1].min()
        move = c[i] - o[d0]
        trend_day = abs(move) >= v["theta"] * da[i] and np.sign(vw[i] - vw[k10]) == np.sign(move)
        if trend_day:
            s = int(np.sign(move))
            if v["trend"] == "on" and tr[i] != s:
                continue
            stop = min(orl, c[i] - 0.25 * da[i]) if s > 0 else max(orh, c[i] + 0.25 * da[i])
            out.append({"i": int(i), "side": s, "stop": float(stop), "_x": int(ex[i]), "_tp": None})
            continue
        for k in range(i + 1, ex[i]):
            if h[k] > orh and c[k] < orh:
                s, stop, tp = -1, h[i + 1:k + 1].max() + 0.1 * da[i], orl
            elif l[k] < orl and c[k] > orl:
                s, stop, tp = 1, l[i + 1:k + 1].min() - 0.1 * da[i], orh
            else:
                continue
            if v["trend"] == "on" and tr[k] != s:
                break
            out.append({"i": int(k), "side": s, "stop": float(stop), "_x": int(ex[i]), "_tp": float(tp)})
            break
    return out


def stops_targets(df, sg, v):
    tp = sg.pop("_tp")
    return {"targets": []} if tp is None else {"targets": [], "target_px": tp}


def exits(df, sg, v):
    return {"exit_close_at": sg.pop("_x")}

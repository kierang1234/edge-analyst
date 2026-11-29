"""E27 Prior-day high/low stop-run reversal on 1h (brief S27). Rules: research/registry.md."""
from __future__ import annotations

from itertools import product

import numpy as np

from research.harness.helpers import session_exit, trend_side

META = {"id": "E27", "name": "Prior-day high/low stop-run reversal (1h)", "brief": "S27", "tier": 2, "tf": "1h",
        "groups": ["indices", "commod_etf"], "max_days": 0}


def grid():
    return [{"id": f"{t}_{f}", "target": t, "trend": f} for t, f in product(("opposite", "r2"), ("off", "on"))]


def signals(df, v, symbol):
    h, l, c = (df[k].to_numpy(float) for k in ("High", "Low", "Close"))
    pdh, pdl, a = df["pdh"].to_numpy(float), df["pdl"].to_numpy(float), df["atr_bar"].to_numpy(float)
    ex = session_exit(df, tod=14 * 60 + 30)  # the 14:30 1h bar closes 15:30, inside the 15:45 time stop
    tr = trend_side(df)
    out = []
    for i in range(len(df)):
        if not (np.isfinite(pdh[i]) and np.isfinite(a[i])) or ex[i] <= i:
            continue
        if h[i] > pdh[i] and c[i] < pdh[i]:
            s, stop, tp = -1, h[i] + 0.1 * a[i], pdl[i]
        elif l[i] < pdl[i] and c[i] > pdl[i]:
            s, stop, tp = 1, l[i] - 0.1 * a[i], pdh[i]
        else:
            continue
        if v["trend"] == "on" and tr[i] == -s:
            continue
        out.append({"i": i, "side": s, "stop": float(stop), "_tp": float(tp), "_x": int(ex[i])})
    return out


def stops_targets(df, sg, v):
    tp = sg.pop("_tp")
    return {"targets": [], "target_px": tp} if v["target"] == "opposite" else {"targets": [(2.0, 1.0)]}


def exits(df, sg, v):
    return {"exit_close_at": sg.pop("_x")}

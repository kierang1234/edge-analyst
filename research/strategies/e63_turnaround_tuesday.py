"""N3 Turnaround Tuesday (registry amendment 5). Own simulator: the Monday-close entry fills at the close (a manual order)."""
from __future__ import annotations

from itertools import product

import numpy as np

META = {"id": "N3", "name": "Turnaround Tuesday", "brief": "new", "tier": 2, "tf": "1d", "groups": ["indices"], "max_days": 1}


def grid():
    return [{"id": f"{t}_{e}", "trigger": t, "entry": e} for t, e in product(("down", "down_1pct"), ("mon_close", "tue_open"))]


def simulate(df, v, symbol, delay=0, flip=False):
    o, h, l, c, a = (df[k].to_numpy(float) for k in ("Open", "High", "Low", "Close", "atr"))
    dow = df.index.dayofweek
    sgn = -1 if flip else 1
    out = []
    for i in range(1, len(df) - 1):
        if dow[i] != 0 or dow[i + 1] != 1 or not np.isfinite(a[i]):
            continue
        ch = c[i] / c[i - 1] - 1
        if ch >= 0 or (v["trigger"] == "down_1pct" and ch > -0.01):
            continue
        j = i + 1
        fill = c[i] if v["entry"] == "mon_close" else o[j]
        risk = 3 * a[i]
        stop = fill - sgn * risk
        nights = 1 if v["entry"] == "mon_close" else 0
        adv = l[j] if sgn > 0 else h[j]
        if (adv <= stop) if sgn > 0 else (adv >= stop):
            first = o[j]
            px, why = (min(stop, first) if sgn > 0 else max(stop, first)), "stop"
        else:
            px, why = c[j], "time"
        out.append({"symbol": symbol, "side": sgn, "signal_i": i, "fill_i": i if v["entry"] == "mon_close" else j, "exit_i": j,
                    "signal_time": df.index[i], "fill_time": df.index[i if v["entry"] == "mon_close" else j], "exit_time": df.index[j],
                    "fill": fill, "stop": stop, "risk": risk, "gross_r": sgn * (px - fill) / risk, "exit_reason": why, "mfe_r": np.nan,
                    "mae_r": np.nan, "nights": nights, "hold_bars": 1, "atr": a[i]})
    return out

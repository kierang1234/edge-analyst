"""E32 Overnight hold vs the day session (brief S32): QQQ / SPY, long. Bought at the close by hand, sold at the next open."""
from __future__ import annotations

import numpy as np

META = {"id": "E32", "name": "Overnight hold vs day session", "brief": "S32", "tier": 2, "tf": "1d", "groups": ["spy_qqq"], "max_days": 1}


def grid():
    return [{"id": "overnight"}, {"id": "day_session"}]


def simulate(df, v, symbol, delay=0, flip=False):
    o, c, a = (df[k].to_numpy(float) for k in ("Open", "Close", "atr"))
    sgn = -1 if flip else 1
    out = []
    for i in range(201, len(df) - 1):
        if not np.isfinite(a[i]):
            continue
        risk = 3 * a[i]
        if v["id"] == "overnight":
            fill, px, fi, xi, nights = c[i], o[i + 1], i, i + 1, int((df.index[i + 1] - df.index[i]).days)
        else:
            fill, px, fi, xi, nights = o[i + 1], c[i + 1], i + 1, i + 1, 0
        out.append({"symbol": symbol, "side": sgn, "signal_i": i, "fill_i": fi, "exit_i": xi, "signal_time": df.index[i],
                    "fill_time": df.index[fi], "exit_time": df.index[xi], "fill": fill, "stop": fill - sgn * risk, "risk": risk,
                    "gross_r": sgn * (px - fill) / risk, "exit_reason": "time", "mfe_r": 0.0, "mae_r": 0.0, "nights": nights,
                    "hold_bars": 1, "atr": a[i]})
    return out

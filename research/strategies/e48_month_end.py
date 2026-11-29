"""E48 Month-end rebalancing (brief S48): against the month's stock-vs-bond lead, last 3 trading days."""
from __future__ import annotations

import numpy as np
import pandas as pd

from research.harness import data as D
from research.harness.helpers import month_positions

from ._daily import complete_months

META = {"id": "E48", "name": "Month-end rebalancing", "brief": "S48", "tier": 2, "tf": "1d", "groups": ["spy_qqq"], "max_days": 3}


def grid():
    return [{"id": "m0", "m": 0.0}, {"id": "m2", "m": 0.02}]


def signals(df, v, symbol):
    spy, tlt = D.daily("SPY")["Close"], D.daily("TLT")["Close"]
    first, left = month_positions(df.index)
    ok = complete_months(df)
    mstart = pd.Series(df.index.to_period("M"), index=df.index)
    out = []
    for i in np.flatnonzero((left == 5) & ok):
        d = df.index[i]
        m0 = d.to_period("M").start_time.tz_localize(d.tz)
        prev = spy[spy.index < m0]
        prevt = tlt[tlt.index < m0]
        if len(prev) == 0 or len(prevt) == 0 or d not in spy.index or d not in tlt.index:
            continue
        diff = (spy[d] / prev.iloc[-1] - 1) - (tlt[d] / prevt.iloc[-1] - 1)
        side = -1 if diff > v["m"] else 1 if diff < -v["m"] else 0
        if side and i + 4 < len(df):
            out.append({"i": int(i + 1), "side": side, "type": "at", "at": int(i + 2)})  # signal seen at day -5's close; enter day -3
    return out


def stops_targets(df, sg, v):
    a = df["atr"].to_numpy(float)[sg["i"]]
    return None if not np.isfinite(a) else {"stop_dist": 2 * a, "targets": []}


def exits(df, sg, v):
    return {"exit_close_at": sg["at"] + 2}

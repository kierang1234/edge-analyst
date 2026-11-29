"""E30 London Asian-range breakout on gold futures (brief S30). Yahoo 1h from mid-2024 only: a probe, too short to pass."""
from __future__ import annotations

import numpy as np
import pandas as pd

META = {"id": "E30", "name": "London Asian-range breakout (gold)", "brief": "S30", "tier": 2, "tf": "1h_yahoo", "groups": ["gold_fut"],
        "max_days": 0, "folds": "short", "data_label": "Yahoo 1h futures (delayed data), mid-2024 on"}
BIG = 1e18


def grid():
    return [{"id": "t1", "t": 1.0}, {"id": "t2", "t": 2.0}, {"id": "time", "t": None}]


def signals(df, v, symbol):
    ldn = df.index.tz_convert("Europe/London")
    hr = ldn.hour
    day = np.asarray(ldn.date)
    h, l, a = df["High"].to_numpy(float), df["Low"].to_numpy(float), df["atr_bar"].to_numpy(float)
    out = []
    for d in pd.unique(day):
        k = np.flatnonzero(day == d)
        asia = k[(hr[k] >= 0) & (hr[k] <= 6)]
        sig = k[hr[k] == 7]
        last_entry = k[hr[k] == 12]
        xb = k[hr[k] == 13]
        if len(asia) < 5 or not len(sig) or not len(last_entry) or not len(xb):
            continue
        i = int(sig[0])
        if not np.isfinite(a[i]):
            continue
        hi, lo = h[asia].max(), l[asia].min()
        out.append({"i": i, "side": 0, "type": "oco", "entry_long": float(hi), "entry_short": float(lo),
                    "stop_long": float(max(lo, hi - 1.5 * a[i])), "stop_short": float(min(hi, lo + 1.5 * a[i])),
                    "valid_until": int(last_entry[0]), "_x": int(xb[0])})
    return out


def stops_targets(df, sg, v):
    return {"targets": [] if v["t"] is None else [(v["t"], 1.0)]}


def exits(df, sg, v):
    return {"exit_close_at": sg.pop("_x")}

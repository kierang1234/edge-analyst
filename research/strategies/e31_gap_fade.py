"""E31 Gap fade by size (brief S31). Rules: research/registry.md."""
from __future__ import annotations

import numpy as np

from research.harness.helpers import session_exit

META = {"id": "E31", "name": "Gap fade by size", "brief": "S31", "tier": 2, "tf": "15m", "groups": ["indices"], "max_days": 0}


def grid():
    return [{"id": "fade0.3", "mode": "fade", "s": 0.3}, {"id": "fade0.5", "mode": "fade", "s": 0.5}, {"id": "go1.0", "mode": "go", "s": 1.0}]


def signals(df, v, symbol):
    o = df["Open"].to_numpy(float)
    pc, da = df["prev_close"].to_numpy(float), df["datr"].to_numpy(float)
    ex = session_exit(df)
    out = []
    for d0 in np.flatnonzero(np.r_[True, df["date"].to_numpy()[1:] != df["date"].to_numpy()[:-1]]):
        if not (np.isfinite(pc[d0]) and np.isfinite(da[d0]) and da[d0] > 0):
            continue
        gap = o[d0] - pc[d0]
        g = abs(gap) / da[d0]
        if gap == 0:
            continue
        if v["mode"] == "fade" and g < v["s"]:
            s = -int(np.sign(gap))
            stop = o[d0] + np.sign(gap) * max(abs(gap), 0.1 * da[d0])
            out.append({"i": int(d0), "side": s, "stop": float(stop), "target_px": float(pc[d0]), "_x": int(ex[d0])})
        elif v["mode"] == "go" and g > v["s"]:
            out.append({"i": int(d0), "side": int(np.sign(gap)), "stop": float(pc[d0]), "_x": int(ex[d0])})
    return out


def stops_targets(df, sg, v):
    return {"targets": []}


def exits(df, sg, v):
    return {"exit_close_at": sg.pop("_x")}

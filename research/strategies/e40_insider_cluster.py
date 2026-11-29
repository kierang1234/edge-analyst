"""E40 Insider cluster buys (brief S40): 3+ distinct insiders buying in the open market within 30 days, by PUBLIC filing date."""
from __future__ import annotations

import numpy as np
import pandas as pd

from research.harness.filters import insider_buys

META = {"id": "E40", "name": "Insider cluster buys", "brief": "S40", "tier": 2, "tf": "1d", "groups": ["stocks"], "max_days": 5,
        "caveat": "Form 4s are filed up to 2 business days after the trade; entries use the filing date. Today's members (survivorship)."}


def grid():
    return [{"id": "same_day", "hold": 1}, {"id": "d5", "hold": 5}]


def _clusters(symbol):
    import sqlite3
    from research.harness.filters import ROOT
    con = sqlite3.connect(ROOT / "data" / "altdata.db")
    t = pd.read_sql("select filing_date, owner from insider where code='P' and symbol=?", con, params=(symbol,))
    con.close()
    if t.empty:
        return []
    t["filing_date"] = pd.to_datetime(t["filing_date"])
    t = t.sort_values("filing_date")
    out, last = [], None
    for d in t["filing_date"].unique():
        w = t[(t["filing_date"] <= d) & (t["filing_date"] > d - pd.Timedelta(days=30))]
        if w["owner"].nunique() >= 3 and (last is None or d - last > pd.Timedelta(days=30)):
            out.append(pd.Timestamp(d))
            last = pd.Timestamp(d)
    return out


def signals(df, v, symbol):
    idx = df.index.tz_localize(None) if df.index.tz is not None else df.index
    out = []
    for d in _clusters(symbol):
        k = np.searchsorted(idx.values, np.datetime64(d), side="right") - 1  # the filing day's session (or the last before it)
        if 0 <= k < len(df) - 1:
            out.append({"i": int(k), "side": 1})
    return out


def stops_targets(df, sg, v):
    a = df["atr"].to_numpy(float)[sg["i"]]
    return None if not np.isfinite(a) else {"stop_dist": 2 * a, "targets": []}


def exits(df, sg, v):
    return {"exit_close_at": sg["i"] + v["hold"]}

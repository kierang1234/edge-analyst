"""Virtual trades for forward_more_v1 (research/forward_more.json): 52-week high, sector rotation, options-expiry week, pre-holiday.
python -m research.forward_more [refresh] -> backtests/research/more_forward.json (+ frozen closed trades). Same code as the backtests."""
from __future__ import annotations

import json
import sys
import warnings
from pathlib import Path

import numpy as np
import pandas as pd

warnings.filterwarnings("ignore")

from research.batch2 import opex_week, pre_holiday  # noqa: E402
from research.batch3 import SECTORS, high52, monthly_hold  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
PRE = json.loads((ROOT / "research" / "forward_more.json").read_text())
START = pd.Timestamp(PRE["start"], tz="UTC")
OUT = ROOT / "backtests" / "research" / "more_forward.json"
FROZEN = ROOT / "backtests" / "research" / "forward" / "more_frozen.csv.gz"
IDX = {"^GSPC": "US500", "^NDX": "US100", "^DJI": "US30", "^RUT": "US2000", "^GDAXI": "DE40", "^FTSE": "UK100", "^N225": "JP225", "^STOXX50E": "EU50"}
NAMES = {"C2": "52-week-high momentum", "C3": "Sector rotation (Invest shares)", "B2": "Options-expiry week", "B1": "Pre-holiday (2 days)"}
KEY = ["strategy", "market", "signal_time"]


def refresh():
    import time
    from quantscreen.data.store import BarStore
    from quantscreen.data.yahoo import YahooBars
    st, y = BarStore(), YahooBars()
    for s in list(IDX) + SECTORS + ["SPY"]:
        try:
            st.update(s, "1d", y)
        except Exception:  # noqa: BLE001
            pass
        time.sleep(0.6)


def run(log=print) -> dict:
    parts = [high52(s).assign(strategy="C2") for s in IDX]
    parts.append(monthly_hold(SECTORS, lambda cl, t: cl.loc[t] / cl.shift(126).loc[t] - 1, 3, "C3"))
    parts += [opex_week(s, False).assign(strategy="B2") for s in IDX]
    parts += [pre_holiday(s, "2d", "SPY").assign(strategy="B1") for s in ("^GSPC", "^NDX", "^DJI", "^RUT")]
    cur = pd.concat([p for p in parts if len(p)], ignore_index=True)
    cur = cur[pd.to_datetime(cur["fill_time"], utc=True) >= START].copy()
    if "C3" in set(cur["strategy"]):  # sector rotation is an Invest (shares) trade: no overnight financing
        m = cur["strategy"] == "C3"
        cur.loc[m, "net_r"] = cur.loc[m, "net_r_shares"]
    for k in ("signal_time", "fill_time", "exit_time"):
        cur[k] = pd.to_datetime(cur[k], utc=True).astype(str)
    old = pd.read_csv(FROZEN) if FROZEN.exists() else pd.DataFrame()
    if len(old) and len(cur):
        seen = set(map(tuple, old[KEY].astype(str).to_numpy()))
        cur = cur[[tuple(x) not in seen for x in cur[KEY].astype(str).to_numpy()]]
    allt = pd.concat([old, cur.drop(columns=[c for c in cur.columns if c.endswith("_i")], errors="ignore")], ignore_index=True) if len(old) else cur
    if len(allt):
        FROZEN.parent.mkdir(parents=True, exist_ok=True)
        allt.to_csv(FROZEN, index=False)
    cells = []
    for sid in ("C2", "C3", "B2", "B1"):
        g = allt[allt["strategy"] == sid] if len(allt) else allt
        r = g["net_r"].to_numpy(float) if len(g) else np.array([])
        cells.append({"id": sid, "name": NAMES[sid], "closed": int(len(r)), "win_pct": round(float((r > 0).mean() * 100), 1) if len(r) else None,
                      "avg_r": round(float(r.mean()), 4) if len(r) else None, "status": "TESTING"})
    vt = [{"strategy": x["strategy"], "group": "more", "name": NAMES.get(x["strategy"]), "symbol": IDX.get(x["market"], x["market"]), "side": int(x["side"]),
           "signal_time": str(x["signal_time"]), "fill_time": str(x["fill_time"]), "exit_time": str(x["exit_time"]), "fill": float(x["fill"]),
           "stop": float(x["stop"]), "net_r": float(x["net_r"]), "gross_r": float(x["gross_r"]), "exit_reason": x["exit_reason"],
           "timeframe": "1d", "prefix": "more"} for _, x in allt.iterrows()] if len(allt) else []
    out = {"built": str(pd.Timestamp.now(tz="UTC"))[:16], "prereg": "research/forward_more.json", "start": PRE["start"], "cells": cells, "virtual_trades": vt}
    OUT.write_text(json.dumps(out, indent=1, default=str))
    log(f"more forward: {len(allt)} closed virtual trades")
    return out


if __name__ == "__main__":
    if "refresh" in sys.argv:
        refresh()
    run()

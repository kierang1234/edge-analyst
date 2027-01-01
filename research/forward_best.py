"""Virtual trades for forward_best_v1 (research/forward_best.json): Turnaround Tuesday, Halloween and the index momentum rotation, frozen.
python -m research.forward_best -> backtests/research/best_forward.json (+ frozen closed trades). Nightly in book.yml. Virtual only."""
from __future__ import annotations

import json
import warnings
from pathlib import Path

import numpy as np
import pandas as pd

warnings.filterwarnings("ignore")

from research.batch2 import rotation, rotation_state  # noqa: E402
from research.harness import costs as C  # noqa: E402
from research.harness import data as D  # noqa: E402
from research.harness import sim as S  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
PRE = json.loads((ROOT / "research" / "forward_best.json").read_text())
START = pd.Timestamp(PRE["start"], tz="UTC")
OUT = ROOT / "backtests" / "research" / "best_forward.json"
FROZEN = ROOT / "backtests" / "research" / "forward" / "best_frozen.csv.gz"
KEY = ["strategy", "market", "signal_time"]
NAMES = {"N3": "Turnaround Tuesday", "N4": "Halloween (Nov-Apr)", "B3": "Index momentum rotation (top 3)"}


def _sim(sid, sym):
    import importlib
    mod_name, var = {"N3": ("e63_turnaround_tuesday", "down_1pct_mon_close"), "N4": ("e64_halloween", "always")}[sid]
    mod = importlib.import_module(f"research.strategies.{mod_name}")
    v = next(x for x in mod.grid() if x["id"] == var)
    df = D.daily(sym)
    if df.empty:
        return pd.DataFrame()
    if hasattr(mod, "simulate"):
        rows = mod.simulate(df, v, sym)
    else:
        orders = []
        for sg in mod.signals(df, v, sym):
            st = mod.stops_targets(df, dict(sg), v)
            ex = mod.exits(df, dict(sg), v) if st else None
            if st:
                if ex is None:  # Halloween season still running: open position
                    ex = {}
                orders.append({**sg, **st, **ex})
        rows = S.run(df, orders, sym, atr_col="atr")
    t = pd.DataFrame(rows)
    return S.add_costs(t).assign(strategy=sid, market=sym) if len(t) else t


def run(log=print) -> dict:
    parts = [_sim(sid, s) for sid in ("N3", "N4") for s in PRE["markets"]]
    b3 = rotation(3, keep_open=True)
    if len(b3):
        parts.append(b3.assign(strategy="B3"))
    cur = pd.concat([p for p in parts if len(p)], ignore_index=True)
    cur = cur[pd.to_datetime(cur["signal_time"], utc=True) >= START - pd.Timedelta(days=1)]  # the 30 Nov month-end signal fills on 1 Dec
    cur = cur[pd.to_datetime(cur["fill_time"], utc=True) >= START]
    opn = cur[cur["exit_reason"] == "end_of_data"]
    closed = cur[cur["exit_reason"] != "end_of_data"].copy()
    for k in ("signal_time", "fill_time", "exit_time"):
        closed[k] = pd.to_datetime(closed[k], utc=True).astype(str)
    old = pd.read_csv(FROZEN) if FROZEN.exists() else pd.DataFrame()
    if len(old) and len(closed):
        seen = set(map(tuple, old[KEY].astype(str).to_numpy()))
        closed = closed[[tuple(x) not in seen for x in closed[KEY].astype(str).to_numpy()]]
    allt = pd.concat([old, closed.drop(columns=[c for c in closed.columns if c.endswith("_i")], errors="ignore")], ignore_index=True) if len(old) else closed
    if len(allt):
        FROZEN.parent.mkdir(parents=True, exist_ok=True)
        allt.to_csv(FROZEN, index=False)
    cells = []
    for sid in ("N3", "N4", "B3"):
        g = allt[allt["strategy"] == sid] if len(allt) else allt
        r = g["net_r"].to_numpy(float) if len(g) else np.array([])
        cells.append({"id": sid, "name": NAMES[sid], "closed": int(len(r)), "open": int((opn["strategy"] == sid).sum()) if len(opn) else 0,
                      "win_pct": round(float((r > 0).mean() * 100), 1) if len(r) else None, "avg_r": round(float(r.mean()), 4) if len(r) else None,
                      "status": "TESTING", "hold": "1 day" if sid == "N3" else "Long hold (months)"})
    open_rows = []
    for _, x in opn.iterrows():
        last = float(D.daily(x["market"])["Close"].iloc[-1])
        fin = C.financing_price(x["market"], x["fill"], int(x["nights"]), 1)
        open_rows.append({"strategy": x["strategy"], "market": PRE["markets"].get(x["market"], x["market"]), "fill_time": str(x["fill_time"])[:10],
                          "fill": round(float(x["fill"]), 2), "stop": round(float(x["stop"]), 2), "mark_r": round(float((last - x["fill"]) / x["risk"]), 3),
                          "nights": int(x["nights"]), "financing_r": round(float(fin / x["risk"]), 4)})
    st = rotation_state(3)
    st["hold_cfd"] = [PRE["markets"].get(s, s) for s in st["hold"]]
    st["levels"] = {}  # 1 Jan 2027, for the monthly shortlist e-mail: the month-end close and the frozen rule's 5 ATR stop from it
    for s in st["hold"]:
        d = D.daily(s).loc[:pd.Timestamp(st["month_end"], tz="UTC") + pd.Timedelta(hours=23)].iloc[-1]
        st["levels"][PRE["markets"].get(s, s)] = {"close": round(float(d["Close"]), 2), "stop": round(float(d["Close"] - 5 * d["atr"]), 2), "gain_1y": st["ranking"].get(s)}
    vt = [{"strategy": x["strategy"], "group": "best", "name": NAMES.get(x["strategy"]), "symbol": PRE["markets"].get(x["market"], x["market"]),
           "side": int(x["side"]), "signal_time": str(x["signal_time"]), "fill_time": str(x["fill_time"]), "exit_time": str(x["exit_time"]),
           "fill": float(x["fill"]), "stop": float(x["stop"]), "net_r": float(x["net_r"]), "gross_r": float(x["gross_r"]),
           "exit_reason": x["exit_reason"], "timeframe": "1d", "prefix": "best"} for _, x in allt.iterrows()] if len(allt) else []
    out = {"built": str(pd.Timestamp.now(tz="UTC"))[:16], "prereg": "research/forward_best.json", "start": PRE["start"], "cells": cells,
           "open": open_rows, "rotation": st, "virtual_trades": vt}
    OUT.write_text(json.dumps(out, indent=1, default=str))
    log(f"best forward: {len(allt)} closed, {len(opn)} open; rotation after {st['month_end']}: {', '.join(st['hold_cfd'])}")
    return out


if __name__ == "__main__":
    run()

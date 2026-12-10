"""One-look replication of X3204 (research/replicate_x3204.json): the frozen rule on DIA, IWM, SLV, UNG, development years only.

python -m research.replicate_x3204   -> backtests/research/replicate_x3204.json. Refuses to run twice (one look)."""
from __future__ import annotations

import json
import warnings
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd

warnings.filterwarnings("ignore")

ROOT = Path(__file__).resolve().parents[1]
PLAN = json.loads((ROOT / "research" / "replicate_x3204.json").read_text())
OUT = ROOT / "backtests" / "research" / "replicate_x3204.json"


def market(symbol: str) -> pd.DataFrame:
    import research.rulebook.ctx as RC
    from research.harness import data as D
    from research.harness import sim as SIM
    from research.search import user_ict as U
    start = pd.Timestamp(PLAN["markets"][symbol])
    RC.START = pd.Timestamp(start, tz="UTC")
    ctx = RC.Ctx(symbol, "5m")
    ctx.df["atr_bar"] = ctx.a
    fomc = {pd.Timestamp(x) for x in pd.read_csv(ROOT / "research" / "lab" / "fomc_dates.csv")["decision_date"]}
    aux = U.aux_readings(ctx.df, D.daily(symbol), fomc, U._skip_days(symbol, ctx.date))
    out = []
    for vid, v in U.VARIANTS_X3204.items():
        rows = SIM.run(ctx.df, U.orders(ctx, aux, v, start=start, end=U.DEV_END), symbol, delay=0, atr_col="atr_bar")
        if rows:
            t = SIM.add_costs(pd.DataFrame(rows))
            out.append(t[t["exit_reason"] != "end_of_data"].assign(variant=vid, group="replication"))
    print(symbol, sum(len(x) for x in out), "trades", flush=True)
    return pd.concat(out, ignore_index=True) if out else pd.DataFrame()


def main():
    from research.harness.protocol import day_ci
    from research.search import user_ict as U
    if OUT.exists():
        raise SystemExit(f"{OUT.name} exists: one look only (research/replicate_x3204.json)")
    with ProcessPoolExecutor(4) as ex:
        t = pd.concat([f for f in ex.map(market, list(PLAN["markets"])) if len(f)], ignore_index=True)
    t["fill_time"] = pd.to_datetime(t["fill_time"], utc=True)
    t["exit_time"] = pd.to_datetime(t["exit_time"], utc=True)
    t = t[t["signal_time"] < pd.Timestamp(U.DEV_END, tz="UTC")]
    t = U.daily_stop(t)
    cells = {}
    for vid, x in t.groupby("variant"):
        r = x["net_r"].to_numpy(float)
        days = x["fill_time"].dt.tz_convert("America/New_York").dt.date.astype(str).to_numpy()
        lo, hi = day_ci(r, days)
        avg = float(r.mean())
        verdict = "FAILS" if avg <= 0 else ("REPLICATES" if lo is not None and lo > 0 else "CONSISTENT")
        cells[vid] = {"trades": int(len(r)), "avg_net_r": round(avg, 4), "avg_gross_r": round(float(x["gross_r"].mean()), 4),
                      "won_pct": round(100 * float((r > 0).mean()), 1), "ci95": [lo, hi], "verdict": verdict,
                      "by_market": {m: [int(len(y)), round(float(y["net_r"].mean()), 3)] for m, y in x.groupby("symbol")},
                      "by_year": {str(k): [int(len(y)), round(float(y["net_r"].mean()), 3)] for k, y in x.groupby(x["fill_time"].dt.year)},
                      "exit_reasons": x["exit_reason"].value_counts().to_dict()}
    out = {"plan": "research/replicate_x3204.json", "built": str(pd.Timestamp.now(tz="UTC"))[:16], "cells": cells,
           "note": "One look at markets the ICT rounds never used, development years only (signals before 2024-01-01). Never re-run."}
    OUT.write_text(json.dumps(out, indent=1, default=str))
    for k, v in cells.items():
        print(k, {kk: v[kk] for kk in ("trades", "avg_net_r", "avg_gross_r", "won_pct", "ci95", "verdict", "by_market")})


if __name__ == "__main__":
    main()

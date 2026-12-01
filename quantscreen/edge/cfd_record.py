"""The engine's record on the CFD markets only (user's point, 1 Dec 2026: "the costs are negligible").

The full-history replay (reports/<run>/trades.csv, on the Mac) is 96% single stocks, whose 0.27% CFD spread costs ~0.15R a trade; on the
index / commodity / FX CFDs the cost is ~0.04R. config/edge.json pools both, which understates the setups on the markets the user trades.
This writes, per setup, the record on the non-stock markets only, before and after costs, with a day-blocked 95% interval:

    python -m quantscreen.edge.cfd_record [RUN_ID]   -> backtests/edge/cfd_record.json (committed; read by quantscreen/setuplist.py)

Out-of-sample replay of the live engine, same as config/edge.json; only the market filter differs. Re-run after each full engine run.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "backtests" / "edge" / "cfd_record.json"
CFD = {"US100", "US500", "US30", "US2000", "DE40", "UK100", "JP225", "GOLD", "SILVER", "OIL", "EURUSD", "GBPUSD", "USDJPY", "BTCUSD", "ETHUSD",
       "QQQ", "SPY", "DIA", "IWM", "GLD", "SLV", "USO", "UNG"}


def _rec(g: pd.DataFrame) -> dict:
    from research.harness.protocol import day_ci
    r = g["net_r"].to_numpy(float)
    days = pd.to_datetime(g["fill_utc"], utc=True, errors="coerce").dt.date.to_numpy()
    lo, hi = day_ci(r, days)
    d = pd.to_datetime(g["fill_utc"], utc=True, errors="coerce")
    return {"trades": int(len(g)), "won_pct": round(float((r > 0).mean() * 100), 1), "gross_r": round(float(g["gross_r"].mean()), 4),
            "cost_r": round(float(g["cost_r"].mean()), 4), "avg_r": round(float(r.mean()), 4),
            "ci95": [None if lo is None else round(lo, 4), None if hi is None else round(hi, 4)],
            "from": str(d.min().date()), "to": str(d.max().date()), "markets": sorted(g["symbol"].unique().tolist()),
            # steadiness (1 Dec 2026): an edge that came from one year or one market is not the same as a steady one
            "by_year": {int(y): {"trades": int(len(x)), "avg_r": round(float(x["net_r"].mean()), 3)} for y, x in g.groupby(d.dt.year)},
            "by_market": {str(m): {"trades": int(len(x)), "avg_r": round(float(x["net_r"].mean()), 3), "won_pct": round(float((x["net_r"] > 0).mean() * 100), 1)}
                          for m, x in g.groupby("symbol")},
            "positive_years": f"{sum(1 for _, x in g.groupby(d.dt.year) if x['net_r'].mean() > 0)} of {d.dt.year.nunique()}"}


def build(run_id: str | None = None, extra: list | None = None) -> dict:
    """run_id: the replay to read (default the latest). extra: more runs pooled in (e.g. the long CFD-proxy replay with the full run)."""
    runs = sorted((ROOT / "reports").glob("*/trades.csv"))
    f = (ROOT / "reports" / run_id / "trades.csv") if run_id else runs[-1]
    t = pd.concat([pd.read_csv(f)] + [pd.read_csv(ROOT / "reports" / r / "trades.csv") for r in (extra or [])], ignore_index=True)
    if extra and "as_of" in t.columns:  # the same decision in two pooled runs counts once
        t = t.drop_duplicates(subset=["as_of", "symbol", "setup_id", "side"])
    t = t[t["filled"].astype(str) == "True"]
    ct = t["counter_trend"].astype(str).isin(["True", "true", "1"]) if "counter_trend" in t else False
    t = t.assign(key=t["setup_id"].astype(str) + np.where(ct, "_ct", ""))  # the engine keys counter-trend setups as <id>_ct
    c = t[t["symbol"].isin(CFD)]
    stocks = t[~t["symbol"].isin(CFD)]
    out = {"run_id": f.parent.name, "built": str(pd.Timestamp.now(tz="UTC"))[:16],
           "sample": "out-of-sample replay of the live engine, index / commodity / FX markets only",
           "overall": _rec(c), "stocks_overall": _rec(stocks),
           "setups": {k: _rec(g) for k, g in c.groupby("key")},
           "note": "Same replay as config/edge.json with single stocks left out (their 0.27% CFD spread costs ~0.15R a trade). "
                   "Mostly QQQ (US100 proxy); small samples: under 30 trades is too few to judge."}
    OUT.write_text(json.dumps(out, indent=1))
    return out


if __name__ == "__main__":
    o = build(sys.argv[1] if len(sys.argv) > 1 else None)
    print(f"cfd record ({o['run_id']}): {o['overall']['trades']} CFD-market trades, {o['overall']['avg_r']:+.3f}R after costs "
          f"(cost {o['overall']['cost_r']:.3f}R); {len(o['setups'])} setups")

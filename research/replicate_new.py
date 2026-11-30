"""research/replicate_new.json: N1-N4 frozen at their current picks, ONE look on US indices 1962-1992 and the 15 international indices.
python -m research.replicate_new -> research/results/2026-11-30-new/REPLICATION_NEW.md, backtests/research/replication_new.json"""
from __future__ import annotations

import importlib
import json
import warnings
from pathlib import Path

import pandas as pd

warnings.filterwarnings("ignore")

from research import replicate as R  # noqa: E402
from research.harness import data as D  # noqa: E402
from research.harness import sim as S  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "research" / "results" / "2026-11-30-new"
FROZEN = {"N1": ("e61_ibs", "t0.15_ibs_high"), "N2": ("e62_double_seven", "s3.5"), "N3": ("e63_turnaround_tuesday", "down_1pct_mon_close"),
          "N4": ("e64_halloween", "always")}


def run_one(sid, sym):
    mod_name, var = FROZEN[sid]
    mod = importlib.import_module(f"research.strategies.{mod_name}")
    v = next(x for x in mod.grid() if x["id"] == var)
    df = D.daily(sym)
    if df.empty or len(df) < 300:
        return pd.DataFrame()
    if hasattr(mod, "simulate"):
        rows = mod.simulate(df, v, sym)
    else:
        orders = []
        for sg in mod.signals(df, v, sym):
            st = mod.stops_targets(df, dict(sg), v)
            ex = mod.exits(df, dict(sg), v) if st else None
            if st and ex:
                orders.append({**sg, **st, **ex})
        rows = S.run(df, orders, sym, atr_col="atr")
    t = pd.DataFrame(rows)
    if t.empty:
        return t
    t = t[t["exit_reason"] != "end_of_data"]
    t = S.add_costs(t)
    t = S.add_costs(t, 1.5, 1.5, "net_r_stress")
    t["net_r_shares"] = t["gross_r"] - [S.C.spread_price(s, f) / r for s, f, r in zip(t["symbol"], t["fill"], t["risk"])]
    return t.assign(strategy=sid, market=sym)


def main():
    rows = []
    for ds, syms in (("us_early", R.US_EARLY), ("international", {s: "1900-01-01" for s in R.INTL})):
        for sym, start in syms.items():
            end = "1993-01-01" if ds == "us_early" else "2100-01-01"
            for sid in FROZEN:
                t = R.window(run_one(sid, sym), start, end)
                if len(t):
                    rows.append(t.assign(dataset=ds))
    allt = pd.concat(rows, ignore_index=True)
    res = {}
    for (sid, ds), g in allt.groupby(["strategy", "dataset"]):
        res.setdefault(sid, {})[ds] = R.verdict(g)
        if sid == "N4":
            res[sid][ds + " (as shares)"] = R.verdict(g.assign(net_r=g["net_r_shares"]))
    allt["era"] = pd.to_datetime(allt["signal_time"], utc=True).dt.year.map(lambda y: "1960-89" if y < 1990 else "1990-99" if y < 2000 else "2000-09" if y < 2010 else "2010-19" if y < 2020 else "2020-26")
    era = {s: {e: {"trades": int(len(x)), "avg_r": round(float(x.net_r.mean()), 4)} for e, x in g.groupby("era")} for s, g in allt.groupby("strategy")}
    allt.drop(columns=[c for c in allt.columns if c.endswith("_i")], errors="ignore").to_csv(OUT / "replication_new_trades.csv.gz", index=False)
    (ROOT / "backtests" / "research" / "replication_new.json").write_text(json.dumps({"built": str(pd.Timestamp.now(tz="UTC"))[:16],
        "prereg": "research/replicate_new.json", "results": res, "by_era": era}, indent=1, default=str))
    L = ["# N1-N4 on unseen data (one look, research/replicate_new.json)", "", "| Strategy | Dataset | Trades | Won | Avg R | At 1.5x costs | 95% interval | Markets positive | Verdict |",
         "|---|---|---|---|---|---|---|---|---|"]
    for sid, d in res.items():
        for ds, x in d.items():
            st = "–" if x["avg_r_stress"] is None else f"{x['avg_r_stress']:+.3f}"
            mp = "–" if x["markets_positive"] is None else f"{x['markets_positive']:.0%}"
            L.append(f"| {sid} | {ds} | {x['trades']} | {x['win_pct']}% | {x['avg_r']:+.3f} | {st} | {x['ci95'][0]} to {x['ci95'][1]} | {mp} | **{x['verdict']}** |")
    L += ["", "## By era", ""] + [f"- {s}: " + ", ".join(f"{e} {v['avg_r']:+.3f} ({v['trades']})" for e, v in d.items()) for s, d in era.items()]
    (OUT / "REPLICATION_NEW.md").write_text("\n".join(L) + "\n")
    print("\n".join(L))


if __name__ == "__main__":
    main()

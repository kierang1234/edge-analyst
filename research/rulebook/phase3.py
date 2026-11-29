"""Rulebook Phase 3 (registry amendment 3): U17 v2 walk-forward menu and hybrids H1-H4, judged on walk-forward records.

python -m research.rulebook.phase3 [--out research/results/2026-11-29]
"""
from __future__ import annotations

import argparse
import json
import warnings
from concurrent.futures import ProcessPoolExecutor
from itertools import product
from pathlib import Path

import pandas as pd

warnings.filterwarnings("ignore")

from research.harness import protocol as P  # noqa: E402
from research.rulebook import core as K  # noqa: E402
from research.rulebook.ctx import Ctx  # noqa: E402
from research.rulebook.report import status  # noqa: E402
from research.rulebook.run import contexts, simulate  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
MENU = {"U17v2": (K.u17, [{"id": f"{e}_{s}", "exit": e, **({"stop17": "mid"} if s == "mid" else {"stop": s} if s.startswith("atr") else {})}
                          for e, s in product(("r2", "r3", "trail", "mine"), ("opposite", "mid", "atr2", "atr3"))]),
        "H1": (K.h1, [{"id": f"r2_{s}", "exit": "r2", **({"stop": s} if s != "opposite" else {})} for s in ("opposite", "atr3")]),
        "H2": (K.h2, [{"id": f"r2_{s}", "exit": "r2", "stop": s} for s in ("rule", "atr3")]),
        "H3": (K.h3, [{"id": f"r2_{s}", "exit": "r2", "stop": s} for s in ("rule", "atr3")]),
        "H4": (K.h4, [{"id": f"r2_{s}", "exit": "r2", "stop": s} for s in ("rule", "atr3")])}
MARKETS = {"H2": ("QQQ", "SPY", "GLD")}


def job(symbol):
    cx = contexts(symbol, need_1m=True)
    if "partner" in cx:
        p15 = Ctx(cx["partner"].symbol, "15m")
        p15.df["atr_bar"] = p15.a
        cx["partner15"] = p15
    rows = []
    for sid, (fn, grid) in MENU.items():
        if symbol not in MARKETS.get(sid, ("QQQ", "SPY")):
            continue
        for v in grid:
            t = simulate(cx, fn(cx, v), symbol)
            if len(t):
                rows.append(t.assign(strategy=sid, variant=v["id"], market=symbol))
    return pd.concat(rows, ignore_index=True) if rows else pd.DataFrame()


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(ROOT / "research" / "results" / "2026-11-29"))
    out = Path(ap.parse_args(argv).out)
    with ProcessPoolExecutor(3) as ex:
        t = pd.concat([x for x in ex.map(job, ["QQQ", "SPY", "GLD"]) if len(x)], ignore_index=True)
    t["meta"] = t["meta"].map(lambda m: json.dumps(m, default=float))
    t.drop(columns=[c for c in t.columns if c.endswith("_i")]).to_csv(out / "rulebook" / "phase3_trades.csv.gz", index=False)
    prior = json.loads((ROOT / "backtests" / "research" / "my_strategies.json").read_text())["trials"]
    trials = prior + sum(len(g) for _, g in MENU.values())
    res = []
    for sid, g in t.groupby("strategy"):
        fl = P.folds("intraday", g["signal_time"].min(), g["exit_time"].max() + pd.Timedelta(days=1))
        if sid == "H2":
            fl = P.folds("short", g["signal_time"].min(), g["exit_time"].max() + pd.Timedelta(days=1))
        rec, picks = P.walk(g, fl, 5)
        s = P.stats(rec) if len(rec) else {"trades": 0}
        if len(rec):
            s["dsr"] = P.deflated_sharpe(P.monthly(rec), trials)
        st, why = status(s)
        full = {v: {"trades": int(len(x)), "win_pct": round(float((x["net_r"] > 0).mean() * 100), 1), "avg_r": round(float(x["net_r"].mean()), 4)}
                for v, x in g.groupby("variant")}
        cp = P.current_pick(g, pd.Timestamp.now(tz="UTC"), 5)
        res.append({"id": sid, "name": K.NAMES.get(sid, "U17 v2 (exit x stop menu)"), "status": st, "why_not": why, "record": s,
                    "picks": picks, "current_pick": cp, "variants_whole_sample": full})
        if len(rec):
            rec.drop(columns=[c for c in rec.columns if c.endswith("_i")]).to_csv(out / "rulebook" / f"phase3_{sid}_record.csv.gz", index=False)
    j = ROOT / "backtests" / "research" / "my_strategies.json"
    d = json.loads(j.read_text())
    d["phase3"] = {"trials": trials, "results": res}
    j.write_text(json.dumps(d, indent=1, default=str))
    L = ["", "## Phase 3: improvements and hybrids (walk-forward, registry amendment 3)", "",
         "| Strategy | Walk-forward trades | Won | Avg R | At 1.5x costs | 95% interval | PF | Losing run | Today's pick | Status |", "|---|---|---|---|---|---|---|---|---|---|"]
    for r in res:
        s = r["record"]
        ci = s.get("ci95") or [None, None]
        L.append(f"| {r['id']} {r['name']} | {s.get('trades', 0)} | {s.get('win_pct', '–')}% | {s.get('avg_r', '–')} | {s.get('avg_r_stress', '–')} | "
                 f"{ci[0]} to {ci[1]} | {s.get('profit_factor', '–')} | {s.get('max_losing_run', '–')} | {r['current_pick'] or 'sits out'} | **{r['status']}** |")
    L += ["", "Whole-sample variant tables (in-sample, for sensitivity): `backtests/research/my_strategies.json` → phase3."]
    with open(out / "MY_STRATEGIES.md", "a") as fh:
        fh.write("\n".join(L) + "\n")
    print("\n".join(L))


if __name__ == "__main__":
    main()

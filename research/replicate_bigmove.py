"""One-look replication of X1701 compression|trail on 17 markets never used for it (plan: research/replicate_bigmove.json).

    .venv/bin/python -m research.replicate_bigmove  -> backtests/research/replicate_bigmove.json, research/results/2026-12-01-rootcause/REPLICATE_BIGMOVE.md
Refuses a second run (the json result exists) unless --force, which is recorded.
"""
from __future__ import annotations

import json
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
PLAN = json.loads((ROOT / "research" / "replicate_bigmove.json").read_text())
OUT = ROOT / "backtests" / "research" / "replicate_bigmove.json"
MD = ROOT / "research" / "results" / "2026-12-01-rootcause" / "REPLICATE_BIGMOVE.md"
DEV_END = pd.Timestamp("2024-01-01", tz="UTC")
VARIANT = "compression|trail"


def _spec() -> dict:
    s = json.loads((ROOT / "setups" / "search" / "X1701_v1.json").read_text())
    g = dict(s["groups"]["cfd_proxies"], markets=PLAN["markets"])
    return {**s, "groups": {"new": g}, "only_variant": VARIANT}


def _one(sym: str) -> list:
    from quantscreen.book.walkforward import simulate
    return simulate((_spec(), "new", sym))


def _rec(t: pd.DataFrame) -> dict:
    from research.harness.protocol import day_ci
    if not len(t):
        return {"trades": 0}
    r = t["net_r"].to_numpy(float)
    days = pd.to_datetime(t["signal_time"], utc=True).dt.date.to_numpy()
    lo, hi = day_ci(r, days)
    d = pd.to_datetime(t["signal_time"], utc=True)
    return {"trades": int(len(t)), "net_r": round(float(r.mean()), 4), "gross_r": round(float(t["gross_r"].mean()), 4),
            "won_pct": round(float((r > 0).mean() * 100), 1), "ci95": [None if lo is None else round(lo, 4), None if hi is None else round(hi, 4)],
            "from": str(d.min().date()), "to": str(d.max().date()),
            "positive_years": f"{sum(1 for _, x in t.groupby(d.dt.year) if x['net_r'].mean() > 0)} of {d.dt.year.nunique()}"}


def main(force: bool = False) -> dict:
    if OUT.exists() and not force:
        raise SystemExit(f"{OUT.name} exists: this replication is one look only (--force is recorded)")
    from quantscreen.book import walkforward as W
    with ProcessPoolExecutor(8, initializer=W._init, initargs=(DEV_END.isoformat(),)) as ex:
        rows = [r for rs in ex.map(_one, PLAN["markets"]) for r in rs]
    t = pd.DataFrame(rows)
    t = t[pd.to_datetime(t["signal_time"], utc=True) < DEV_END] if len(t) else t
    rec = _rec(t)
    ci = rec.get("ci95") or [None, None]
    verdict = ("fails" if not rec.get("trades") or rec["net_r"] <= 0 else
               "replicates" if ci[0] is not None and ci[0] > 0 else "consistent")
    out = {"plan": PLAN["id"], "variant": VARIANT, "run": str(pd.Timestamp.now(tz="UTC"))[:16], "forced": force,
           "overall": rec, "verdict": verdict,
           "by_market": {m: _rec(g) for m, g in t.groupby("symbol")} if len(t) else {},
           "by_side": {s: _rec(g) for s, g in t.groupby("side")} if len(t) else {}}
    OUT.write_text(json.dumps(out, indent=1))
    L = ["# Replication: X1701 compression|trail on 17 unseen markets", "",
         f"Plan `research/replicate_bigmove.json` (written before this run). Development years only (before 2024). Verdict: **{verdict}**.", "",
         f"Overall: {rec.get('trades', 0)} trades, {rec.get('net_r')}R net ({rec.get('gross_r')}R gross), won {rec.get('won_pct')}%, "
         f"95% interval {ci}, {rec.get('from')} to {rec.get('to')}, positive years {rec.get('positive_years')}.", "",
         "| Market | Trades | Net R | Gross R | Won % |", "|---|---|---|---|---|"]
    L += [f"| {m} | {x['trades']} | {x.get('net_r')} | {x.get('gross_r')} | {x.get('won_pct')} |" for m, x in out["by_market"].items()]
    L += ["", "| Side | Trades | Net R | Gross R |", "|---|---|---|---|"]
    L += [f"| {s} | {x['trades']} | {x.get('net_r')} | {x.get('gross_r')} |" for s, x in out["by_side"].items()]
    MD.write_text("\n".join(L) + "\n")
    return out


if __name__ == "__main__":
    o = main("--force" in sys.argv)
    print(open(MD).read())

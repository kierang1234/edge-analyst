"""Round 46 (21 Dec 2026): one-look replication of B3 (index momentum rotation, top 3), rule frozen, on 11 international indices it
never used. Pre-registration: research/replicate_b3.json (committed before this ran).
python -m research.replicate_b3 -> backtests/research/replicate_b3.json, research/results/2026-12-21-b3/REPLICATE_B3.md. Refuses a second run."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pandas as pd

from research import batch2 as B
from research import replicate as R

ROOT = Path(__file__).resolve().parents[1]
PRE = json.loads((ROOT / "research" / "replicate_b3.json").read_text())
OUT_JSON = ROOT / "backtests" / "research" / "replicate_b3.json"
OUT_DIR = ROOT / "research" / "results" / "2026-12-21-b3"
DS = "11 unseen international indices"


def run() -> dict:
    B.ROT = list(PRE["markets"])  # only the market list changes; batch2.rotation reads the module's ROT
    t = B.rotation(3)
    t = t[t["exit_reason"] != "end_of_data"] if len(t) else t
    yr = pd.to_datetime(t["signal_time"], utc=True).dt.year
    res = {DS: R.verdict(t), DS + " (as shares)": R.verdict(t.assign(net_r=t["net_r_shares"]))}
    era = {e: {"trades": int(len(x)), "avg_r": round(float(x.net_r.mean()), 4)} for e, x in t.groupby(yr.map(lambda y: "before 2010" if y < 2010 else "2010-on"))}
    return {"built": str(pd.Timestamp.now(tz="UTC"))[:16], "prereg": PRE["id"], "results": {"B3_top3": res}, "by_era": {"B3_top3": era}}, t


def main():
    if OUT_JSON.exists() and "--force" not in sys.argv:
        sys.exit(f"{OUT_JSON} exists: one look only (registered in research/replicate_b3.json). Not re-run.")
    out, t = run()
    OUT_JSON.write_text(json.dumps(out, indent=1, default=str))
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    t.drop(columns=[c for c in t.columns if c.endswith("_i")], errors="ignore").to_csv(OUT_DIR / "b3_trades.csv.gz", index=False)
    L = ["# B3 replication on 11 unseen international indices (round 46, one look)", "",
         "Rule frozen (research/batch2.py rotation, top 3); markets " + ", ".join(PRE["markets"]) + ". After Trading 212 CFD costs and financing.", "",
         "| Data | Trades | Won | Avg R | At 1.5x costs | 95% interval | Markets positive | Verdict |", "|---|---|---|---|---|---|---|---|"]
    for ds, x in out["results"]["B3_top3"].items():
        st = "-" if x["avg_r_stress"] is None else f"{x['avg_r_stress']:+.3f}"
        mp = "-" if x["markets_positive"] is None else f"{x['markets_positive']:.0%}"
        L.append(f"| {ds} | {x['trades']} | {x['win_pct']}% | {x['avg_r']:+.3f} | {st} | {x['ci95'][0]} to {x['ci95'][1]} | {mp} | **{x['verdict']}** |")
    L += ["", "By era: " + ", ".join(f"{e} {v['avg_r']:+.3f}R ({v['trades']})" for e, v in out["by_era"]["B3_top3"].items()), "",
          "Per market (descriptive only): " + ", ".join(f"{m} {v['avg_r']:+.3f}R ({v['trades']})" for m, v in out["results"]["B3_top3"][DS]["by_market"].items())]
    (OUT_DIR / "REPLICATE_B3.md").write_text("\n".join(L) + "\n")
    print("\n".join(L))


if __name__ == "__main__":
    main()

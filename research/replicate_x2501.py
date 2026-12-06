"""One-look replication of X2501 (base) on markets it never saw (plan: research/replicate_x2501.json).

    .venv/bin/python -m research.replicate_x2501  -> backtests/research/replicate_x2501.json, research/results/2026-12-06-x2501/REPLICATE_X2501.md
Refuses a second run (the json result exists) unless --force, which is recorded.
"""
from __future__ import annotations

import json
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
PLAN = json.loads((ROOT / "research" / "replicate_x2501.json").read_text())
OUT = ROOT / "backtests" / "research" / "replicate_x2501.json"
MD = ROOT / "research" / "results" / "2026-12-06-x2501" / "REPLICATE_X2501.md"
END = {"us_early": "2010-01-01"}
DEFAULT_END = "2026-11-21"


def spec(fam: str) -> dict:
    s = json.loads((ROOT / "setups" / "search" / "X2501_v1.json").read_text())
    g = {"markets": PLAN["families"][fam]["markets"], "cost": "shares", "filters": ["market_trend"]}
    return {**s, "groups": {fam: g}, "only_variant": "base", "random_match_holds": True}


def _one(a):
    from quantscreen.book.walkforward import simulate
    return simulate(a)


def rec(t: pd.DataFrame) -> dict:
    from quantscreen.book.proof import day_ci
    if not len(t):
        return {"trades": 0}
    r = t["net_r"].to_numpy(float)
    d = pd.to_datetime(t["signal_time"], utc=True)
    lo, hi = day_ci(r, d.dt.floor("D").to_numpy(), 0.95)
    yrs = t.groupby(d.dt.year)["net_r"].mean()
    return {"trades": int(len(t)), "net_r": round(float(r.mean()), 4), "gross_r": round(float(t["gross_r"].mean()), 4),
            "won_pct": round(float((r > 0).mean() * 100), 1), "ci95": [None if lo is None else round(lo, 4), None if hi is None else round(hi, 4)],
            "from": str(d.min().date()), "to": str(d.max().date()), "positive_years": f"{int((yrs > 0).sum())} of {len(yrs)}"}


def main(force: bool = False) -> dict:
    if OUT.exists() and not force:
        raise SystemExit(f"{OUT.name} exists: this replication is one look only (--force is recorded)")
    from quantscreen.book import walkforward as W
    from quantscreen.book.proof import random_pctl
    out = {"plan": PLAN["id"], "run_at": str(pd.Timestamp.now(tz="UTC"))[:16], "forced": force, "families": {}}
    for fam, f in PLAN["families"].items():
        end = pd.Timestamp(END.get(fam, DEFAULT_END), tz="UTC")
        sp = spec(fam)
        with ProcessPoolExecutor(8, initializer=W._init, initargs=(end.isoformat(),)) as ex:
            t = pd.DataFrame([r for rs in ex.map(_one, [(sp, fam, s) for s in f["markets"]]) for r in rs])
            if len(t):
                t = t[(t["variant"] == "base") & (pd.to_datetime(t["exit_time"], utc=True) < end)]
            pct = random_pctl(sp, fam, t, ex) if len(t) else None
        r = rec(t)
        ci = r.get("ci95") or [None, None]
        verdict = ("fails" if not r.get("trades") or r["net_r"] <= 0 else
                   "replicates" if ci[0] is not None and ci[0] > 0 and (pct or 0) > 50 else "consistent")
        st = pd.to_datetime(t["signal_time"], utc=True) if len(t) else pd.Series(dtype="datetime64[ns, UTC]")
        out["families"][fam] = {**r, "random_pctl": pct, "verdict": verdict,
                                "before_2010": rec(t[st < "2010-01-01"]) if len(t) else {}, "from_2010": rec(t[st >= "2010-01-01"]) if len(t) else {},
                                "by_market": {s: {"trades": int(len(g)), "net_r": round(float(g["net_r"].mean()), 3)} for s, g in t.groupby("symbol")} if len(t) else {}}
        print(fam, out["families"][fam]["trades"], out["families"][fam].get("net_r"), ci, pct, verdict, flush=True)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(out, indent=1))
    MD.parent.mkdir(parents=True, exist_ok=True)
    lines = ["# X2501 replication on unseen markets (one look)", "", f"Plan: research/replicate_x2501.json. Run {out['run_at']} UTC. Costs: shares 0.31% round trip.", "",
             "| Family | Trades | Dates | Net R | Gross R | Won % | 95% interval | Random pct | Positive years | Before 2010 | 2010 on | Verdict |",
             "|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for fam, x in out["families"].items():
        b, a = x.get("before_2010", {}), x.get("from_2010", {})
        lines.append(f"| {fam} | {x.get('trades')} | {x.get('from')} to {x.get('to')} | {x.get('net_r')} | {x.get('gross_r')} | {x.get('won_pct')} | {x.get('ci95')} | "
                     f"{x.get('random_pctl')} | {x.get('positive_years')} | {b.get('net_r')} ({b.get('trades')}) | {a.get('net_r')} ({a.get('trades')}) | {x['verdict']} |")
    lines += ["", "Per market (descriptive only):", ""]
    for fam, x in out["families"].items():
        lines.append(f"- {fam}: " + ", ".join(f"{s} {v['net_r']:+.2f}R/{v['trades']}" for s, v in sorted(x["by_market"].items(), key=lambda kv: -kv[1]["net_r"])))
    MD.write_text("\n".join(lines) + "\n")
    return out


if __name__ == "__main__":
    main("--force" in sys.argv)

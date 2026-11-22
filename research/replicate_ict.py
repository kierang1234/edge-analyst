"""Replication of the positive same-day ICT strategies on new markets (plan: research/replicate_ict.json, written before any run).
Writes backtests/replication/ict.json and REPLICATION.md. Evidence only: no book label changes."""
from __future__ import annotations

import json
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from quantscreen.book import walkforward as W  # noqa: E402
from quantscreen.book.proof import day_ci  # noqa: E402

END = pd.Timestamp("2026-11-21", tz="UTC")
OUT = ROOT / "backtests" / "replication"


def stats(t: pd.DataFrame) -> dict:
    if t.empty:
        return {"trades": 0}
    r = t["net_r"].to_numpy(float)
    days = pd.to_datetime(t["signal_time"], utc=True).dt.floor("D").to_numpy()
    lo, hi = day_ci(r, days, 0.95)
    rel = (t["fill"] / t["risk"]).to_numpy(float)
    return {"trades": int(len(t)), "from": str(t["signal_time"].min())[:10], "to": str(t["signal_time"].max())[:10],
            "net_r": round(float(r.mean()), 4), "gross_r": round(float(t["gross_r"].mean()), 4), "won_pct": round(float((r > 0).mean() * 100), 1),
            "ci95": [round(lo, 4), round(hi, 4)] if lo is not None else None,
            # the round-trip cost (% of price) at which the average trade breaks even
            "break_even_cost_pct": round(float(t["gross_r"].mean() / rel.mean() * 100), 4)}


def label(s: dict) -> str:
    if not s.get("trades") or s["net_r"] <= 0:
        return "fails"
    return "replicates" if s["trades"] >= 100 and s["ci95"] and s["ci95"][0] > 0 else "positive, not significant"


def _job(a):
    spec, gid, sym, variant = a
    return [r for r in W.simulate((spec, gid, sym)) if r["variant"] == variant]


def main(workers: int = 7):
    plan = json.loads((ROOT / "research" / "replicate_ict.json").read_text())
    book = {s["id"]: s for s in W.load_book()}
    out = {"plan": plan["id"], "built": str(pd.Timestamp.now(tz="UTC"))[:16], "data_end": "2026-11-20", "results": {}}
    with ProcessPoolExecutor(workers, initializer=W._init, initargs=(END.isoformat(),)) as ex:
        for sid, p in plan["strategies"].items():
            base = book[sid]
            W.base_cfg(base)  # raises if the rule changed after registration
            res, frames = {}, {}
            for gid, g in plan["markets"].items():
                grp = dict(base["groups"]["cfd_proxies"], markets=g["markets"], cost=g["cost"], provider="alpaca")
                spec = dict(base, groups={gid: grp})
                rows = [r for out_ in ex.map(_job, [(spec, gid, s, p["variant"]) for s in W.markets(grp)]) for r in out_]
                t = frames[gid] = pd.DataFrame(rows)
                res[gid] = {"all": stats(t), "label": label(stats(t)),
                            "by_market": {s: stats(x) for s, x in t.groupby("symbol")} if len(t) and gid != "stocks_nasdaq" else {}}
                print(sid, gid, res[gid]["label"], res[gid]["all"], flush=True)
            new = pd.concat([frames["indices_new"], frames["commodities_new"]])
            res["new_cfd_pooled"] = {"all": stats(new), "label": label(stats(new))}
            print(sid, "new CFD markets pooled", res["new_cfd_pooled"], flush=True)
            out["results"][sid] = res
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "ict.json").write_text(json.dumps(out, indent=1))
    lines = ["# Replication of the same-day ICT strategies on new markets", "",
             f"Plan `research/replicate_ict.json` (written before any run). Bars to {out['data_end']}. Fixed variants, no re-picking. "
             "Net R after Trading 212 spreads (estimates where the plan says so). Evidence only: no book label changes.", ""]
    for sid, res in out["results"].items():
        lines += [f"## {sid} ({plan['strategies'][sid]['variant']})", "", "| Markets | Trades | Dates | Win % | Gross R | Net R | 95% interval | Break-even cost | Verdict |", "|---|---|---|---|---|---|---|---|---|"]
        for gid in list(plan["markets"]) + ["new_cfd_pooled"]:
            s, lab = res[gid]["all"], res[gid]["label"]
            if not s.get("trades"):
                lines.append(f"| {gid} | 0 | | | | | | | {lab} |")
                continue
            lines.append(f"| {gid} | {s['trades']} | {s['from']} to {s['to']} | {s['won_pct']} | {s['gross_r']:+.3f} | {s['net_r']:+.3f} | "
                         f"{s['ci95'][0]:+.3f} to {s['ci95'][1]:+.3f} | {s['break_even_cost_pct']:.3f}% | {lab}{' (in-sample)' if gid == 'original_8' else ''} |")
        lines.append("")
    (ROOT / "REPLICATION.md").write_text("\n".join(lines))
    return out


if __name__ == "__main__":
    main()

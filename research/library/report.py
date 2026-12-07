"""python -m research.library.report [RESULTS_DIR]  ->  research/library/RESULTS.md (the Phase 2 results table, by asset class)."""
from __future__ import annotations

import json
import sys
from pathlib import Path

HERE = Path(__file__).parent

FLAGS = {
    "A": "survivorship (today's N100); guidance not tested",
    "B": "survivorship; market cap uses today's shares",
    "C": "survivorship; news = 8-K only (GDELT refused)",
    "D": "survivorship; news = 8-K only; no sentiment",
    "E": "survivorship; revisions and guidance not tested",
    "F": "survivorship; commodity leaders have no catalyst data",
    "G": "survivorship; % of float uses today's float",
    "H": "survivorship; date-only rating times",
    "I": "survivorship; debt / equity dropped",
    "J": "proxy surprise (first 5m move); CPI and central banks other than the Fed not tested; ETF proxies",
    "K": "survivorship (stocks); news = 8-K only",
    "L": "survivorship; 10b5-1 sales not excluded",
    "M": "proxy surprise (seasonal change); ETF proxies and their volume",
    "N": "ETF proxies; DE40 / EU50 not tested",
    "O": "ETF proxies (GLD, SLV, UUP)",
    "P": "ETF proxies; COT shutdown weeks skipped",
    "Q": "today's index weights",
    "R": "breadth from today's N100 (survivorship)",
    "S": "ETF proxies; seasonality from futures",
}
ORDER = ["stocks", "indices", "commodities", "cross-asset"]


def f(x, d=3):
    return "–" if x is None else (f"{x:+.{d}f}" if isinstance(x, (int, float)) else str(x))


def main(path: str | None = None):
    runs = sorted(p for p in (HERE / "results").glob("*") if (p / "results.json").exists() and not p.name.endswith("_TEST"))
    d = Path(path) if path else runs[-1]
    meta = json.loads((d / "results.json").read_text())
    res = meta["results"]
    counts = {}
    for x in res:
        counts[x["status"]] = counts.get(x["status"], 0) + 1
    L = [f"# Strategy library A-S: Phase 2 results ({meta['written']})", "",
         f"Pre-registration: `research/library/PREREG.md`. Criteria: `research/library/criteria.json`. Run: `{d.relative_to(HERE.parents[1])}` "
         f"(commit {meta['commit']}).", "",
         f"**{meta['n_trials']} variants** were run (menus plus ablations) over {len(res)} strategy x market cells. "
         "The bar for \"meets the criteria\" uses that N.", "",
         "Every number below is the stitched **out-of-sample walk-forward** record after costs. Each fold's variant was picked from "
         "earlier trades only. In-sample numbers are not shown, because they are not evidence.", "",
         "**Status counts:** " + ", ".join(f"{k} {v}" for k, v in sorted(counts.items())) + ".", "",
         "Status is not approval. Approval is your decision in `config/strategies.yaml`. Every strategy stays TESTING, and the answer for "
         "each is \"no trade\" unless you change it.", ""]
    for ac in ORDER:
        rows = [x for x in res if x["asset_class"] == ac]
        if not rows:
            continue
        L += [f"## {ac.capitalize()}", "",
              "| ID | Strategy | Markets | Status | OOS trades | Dates | Win % | Avg R net | Gross | x1.5 costs | Invest longs | PF | Max DD R | "
              "Strict lower | DSR | Random pctl |",
              "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
        for x in sorted(rows, key=lambda r: r["id"]):
            r = x.get("record") or {}
            dates = f"{r.get('from', '')[:7]} → {r.get('to', '')[:7]}" if r.get("trades") else "–"
            L.append(f"| {x['id']} | {x['name']} | {x['group'].split(': ', 1)[-1]} | **{x['status']}** | {r.get('trades', 0)} | {dates} | "
                     f"{r.get('win_pct', '–')} | {f(r.get('avg_r'))} | {f(r.get('avg_r_gross'))} | {f(r.get('avg_r_pessimistic'))} | "
                     f"{f(r.get('avg_r_invest_longs'))} | {r.get('profit_factor') or '–'} | {r.get('max_dd_r', '–')} | "
                     f"{f(x.get('lower_strict'))} | {x.get('dsr') if x.get('dsr') is not None else '–'} | "
                     f"{(x.get('random') or {}).get('pctl', '–')} |")
        L.append("")
    L += ["## Why each cell got its status, ablations and flags", ""]
    for x in sorted(res, key=lambda r: (ORDER.index(r["asset_class"]) if r["asset_class"] in ORDER else 9, r["id"])):
        r = x.get("record") or {}
        av = x.get("all_variants") or {}
        best = max(av.items(), key=lambda kv: kv[1]["avg_r"])[1] if av else None
        sat = sum(1 for p in x.get("picks", []) if p["variant"] is None)
        L.append(f"- **{x['id']} {x['name']} ({x['group']})**: {x['status']}.")
        L.append(f"  - Why: {x.get('why', '')}.")
        best_txt = "none" if not best else "{} trades, {:+.3f}R net, {:+.3f}R gross".format(best["trades"], best["avg_r"], best["avg_r_gross"])
        L.append(f"  - Walk-forward: sat out {sat} of {len(x.get('picks', []))} folds (training average 0 or below, or under 30 "
                 f"training trades). In-sample best variant (for reference only, not evidence): {best_txt}.")
        if x.get("ablation"):
            L.append("  - Ablation (filter forced off, out-of-sample): " + "; ".join(
                f"{k}: {v['trades']} trades {f(v['avg_r'])}R" for k, v in x["ablation"].items())
                + f" vs with filters {r.get('trades', 0)} trades {f(r.get('avg_r'))}R.")
        L.append(f"  - Data flags: {FLAGS.get(x['id'], '')}.")
    L += ["", "## What can't be tested with free data",
          "- guidance, estimate revisions",
          "- real-time news beyond SEC 8-Ks (GDELT refused this network)",
          "- historical index weights",
          "- macro consensus",
          "- European indices intraday",
          "- CPI and central-bank releases other than the Fed",
          "- point-in-time float",
          "- same-day pre-market analyst actions", ""]
    out = HERE / "RESULTS.md"
    out.write_text("\n".join(L))
    print(f"wrote {out}")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else None)

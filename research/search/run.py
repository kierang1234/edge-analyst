"""Strategy search runner (protocol: research/search/protocol.json). Development data only (bars before dev_end).

python research/search/run.py --round 1 [--only X101 X102]
Writes research/search/round<k>.json, appends every strategy x group to ledger.csv, rewrites SEARCH.md. Never reads the locked years."""
from __future__ import annotations

import argparse
import csv
import json
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from quantscreen.book import walkforward as W  # noqa: E402
from quantscreen.book.proof import day_ci, random_pctl  # noqa: E402

HERE = ROOT / "research" / "search"
PROTO = json.loads((HERE / "protocol.json").read_text())
DEV_END = pd.Timestamp(PROTO["dev_end"], tz="UTC")
LEDGER = HERE / "ledger.csv"


def specs(rnd: int, only=None) -> list:
    out = []
    for f in sorted((ROOT / "setups" / "search").glob("X*_v*.json")):
        s = json.loads(f.read_text())
        if s.get("runner"):  # a round with its own runner (e.g. X3201: research/search/user_ict.py)
            continue
        if s.get("round") == rnd and (not only or s["id"] in only):
            out.append(s)
    return out


def ledger_count() -> int:
    if not LEDGER.exists():
        return 0
    with LEDGER.open() as fh:
        return sum(1 for _ in csv.DictReader(fh))


def summary(t: pd.DataFrame, conf: float) -> dict:
    if t.empty:
        return {"trades": 0}
    r = t["net_r"].to_numpy(float)
    days = pd.to_datetime(t["signal_time"], utc=True).dt.floor("D").to_numpy()
    lo, hi = day_ci(r, days, 0.95)
    slo, shi = day_ci(r, days, conf)
    return {"trades": int(len(t)), "from": str(t["signal_time"].min())[:10], "to": str(t["signal_time"].max())[:10],
            "net_r": round(float(r.mean()), 4), "gross_r": round(float(t["gross_r"].mean()), 4), "won_pct": round(float((r > 0).mean() * 100), 1),
            "ci95": [round(lo, 4), round(hi, 4)] if lo is not None else None,
            "ci_strict": [round(slo, 4), round(shi, 4)] if slo is not None else None,
            "trades_per_month": round(len(t) / max(1, (pd.to_datetime(t["signal_time"], utc=True).max() - pd.to_datetime(t["signal_time"], utc=True).min()).days / 30.4), 2)}


def main(rnd: int, only=None, workers: int = 7, recheck: bool = False):
    todo = specs(rnd, only)
    n_cells = ledger_count() + (0 if recheck else sum(len(s["groups"]) for s in todo))  # a recheck re-scores cells already counted
    conf = 1 - 0.05 / n_cells
    res = {"round": rnd, "protocol": PROTO["id"], "dev_end": PROTO["dev_end"], "cells_in_search": n_cells, "strict_level": round(conf, 5),
           "built": str(pd.Timestamp.now(tz="UTC"))[:16], "cells": []}
    new_rows = []
    with ProcessPoolExecutor(workers, initializer=W._init, initargs=(DEV_END.isoformat(),)) as ex:
        for spec in todo:
            W.base_cfg(spec)  # raises if the rule changed after registration
            for gid, g in spec["groups"].items():
                names = W.markets(g)
                rows = [r for out in ex.map(W.simulate, [(spec, gid, s) for s in names], chunksize=4) for r in out]
                t = pd.DataFrame(rows)
                t = t[pd.to_datetime(t["exit_time"], utc=True) < DEV_END] if len(t) else t
                intraday = spec["base"]["timeframe"] != "1d"
                first = pd.to_datetime(t["signal_time"], utc=True).min() if len(t) else DEV_END
                fl = W.folds(intraday, first, DEV_END, spec.get("first_year", W.FIRST_YEAR))
                record, picks = W.walk(t, fl)
                s = summary(record, conf)
                daily = spec["base"]["timeframe"] == "1d"  # amendment 1: daily rules are compared with random trades of the same holding lengths
                pct = random_pctl(dict(spec, random_match_holds=daily), gid, record, ex) if len(record) else None
                fin = bool(s.get("trades", 0) >= 100 and s.get("ci_strict") and s["ci_strict"][0] > 0 and pct is not None and pct > 90)
                cell = {"id": spec["id"], "name": spec["name"], "group": gid, "timeframe": spec["base"]["timeframe"], "record": s, "random_pctl": pct,
                        "finalist": fin, "current_pick": W.current_pick(t, DEV_END) if len(t) else None,
                        "by_market": {m: summary(x, 0.95) for m, x in record.groupby("symbol")} if len(record) and record["symbol"].nunique() <= 20 else {},
                        "all_history_dev": {v: {"trades": int(len(x)), "net_r": round(float(x["net_r"].mean()), 4), "gross_r": round(float(x["gross_r"].mean()), 4)}
                                            for v, x in t.groupby("variant")} if len(t) else {}}
                res["cells"].append(cell)
                new_rows.append({"round": rnd, "id": spec["id"], "group": gid, "trades": s.get("trades", 0), "net_r": s.get("net_r"), "finalist": fin})
                print(spec["id"], gid, s, "pctl", pct, "FINALIST" if fin else "", flush=True)
    if recheck:  # keep the round's other cells; the ledger already counts these
        old = json.loads((HERE / f"round{rnd}.json").read_text())
        redo = {(c["id"], c["group"]) for c in res["cells"]}
        res["cells"] = [c for c in old["cells"] if (c["id"], c["group"]) not in redo] + res["cells"]
        res["cells_in_search"], res["strict_level"] = old["cells_in_search"], old["strict_level"]
        res["rechecked"] = sorted({c[0] for c in redo})
        (HERE / f"round{rnd}.json").write_text(json.dumps(res, indent=1, default=str))
        write_md()
        return res
    (HERE / f"round{rnd}.json").write_text(json.dumps(res, indent=1, default=str))
    exists = LEDGER.exists()
    with LEDGER.open("a", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=["round", "id", "group", "trades", "net_r", "finalist"])
        if not exists:
            w.writeheader()
        w.writerows(new_rows)
    write_md()
    return res


def write_md():
    lines = ["# Strategy search", "", PROTO["why"], "",
             f"Development data: bars before {PROTO['dev_end']}. Locked: {PROTO['holdout'][0]} to {PROTO['holdout'][1]} (one look per finalist).", ""]
    for f in sorted(HERE.glob("round*.json")):
        r = json.loads(f.read_text())
        lines += [f"## Round {r['round']} ({r['cells_in_search']} cells in the search so far; strict level {r['strict_level']})", "",
                  "| ID | Strategy | Markets | Trades | Win % | Gross R | Net R | 95% interval | Strict interval | Random pctl | Finalist |", "|---|---|---|---|---|---|---|---|---|---|---|"]
        for c in r["cells"]:
            s = c["record"]
            if not s.get("trades"):
                lines.append(f"| {c['id']} | {c['name']} | {c['group']} | 0 | | | | | | | no |")
                continue
            lines.append(f"| {c['id']} | {c['name']} | {c['group']} | {s['trades']} | {s['won_pct']} | {s['gross_r']:+.3f} | {s['net_r']:+.3f} | "
                         f"{s['ci95'][0]:+.3f} to {s['ci95'][1]:+.3f} | {s['ci_strict'][0]:+.3f} to {s['ci_strict'][1]:+.3f} | {c['random_pctl']} | {'YES' if c['finalist'] else 'no'} |")
        lines.append("")
    (ROOT / "SEARCH.md").write_text("\n".join(lines))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--round", type=int, required=True)
    ap.add_argument("--only", nargs="*")
    ap.add_argument("--workers", type=int, default=7)
    ap.add_argument("--recheck", action="store_true", help="re-score cells already in the ledger (protocol amendments); not counted again")
    a = ap.parse_args()
    main(a.round, a.only, a.workers, a.recheck)

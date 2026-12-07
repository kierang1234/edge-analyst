"""The Strategies page's "Strategy library: playbook" card (/api/research/library). Reads committed files only (no data fetch, no run):
the 19 strategies and their status (config/strategies.yaml: the user's decision; code never writes it), the latest Phase 2 backtest
(research/library/results/<run>/results.json), the live virtual test (backtests/research/library_forward.json), the adjustment rounds and
the live setups of tests that qualify (backtests/research/library_live.json). User's call (7 Dec 2026): keep every strategy in the
playbook; none is retired."""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).parent


def _latest_run() -> Path | None:
    runs = sorted(p for p in (HERE / "results").glob("*") if (p / "results.json").exists() and not p.name.endswith("_TEST"))
    return runs[-1] if runs else None


def payload() -> dict:
    from quantscreen.lib.strategy_config import load
    cfg = load()["strategies"]
    run = _latest_run()
    res = json.loads((run / "results.json").read_text()) if run else {"results": []}
    fwd_f = ROOT / "backtests" / "research" / "library_forward.json"
    fwd = json.loads(fwd_f.read_text()) if fwd_f.exists() else {}
    live_f = ROOT / "backtests" / "research" / "library_live.json"
    live = json.loads(live_f.read_text()) if live_f.exists() else {}
    rows_fwd = fwd.get("rows") or []
    strategies = []
    for sid, c in cfg.items():
        cells = []
        for x in res["results"]:
            if x["id"] != sid:
                continue
            r = x.get("record") or {}
            av = x.get("all_variants") or {}
            sat = sum(1 for p in x.get("picks", []) if p.get("variant") is None)
            fw = [f for f in rows_fwd if f["base"] == sid and f["group"] == x["group"]]
            cells.append({"group": x["group"], "status": x.get("status"), "why": x.get("why"),
                          "oos": {k: r.get(k) for k in ("trades", "win_pct", "avg_r", "avg_r_gross", "ci95", "from", "to")},
                          "folds_sat_out": sat, "folds": len(x.get("picks", [])),
                          "best_in_sample": max(av.values(), key=lambda v: v["avg_r"]) if av else None,
                          "live": {"tests": len(fw), "trades": sum(f["trades"] for f in fw),
                                   "best": max(fw, key=lambda f: f["avg_r"]) if fw else None}})
        adj = [f for f in rows_fwd if f["base"] == sid and f["test"] != sid]
        strategies.append({"id": sid, "name": c.get("name"), "family": c.get("family"), "horizon": c.get("horizon"),
                           "status": c.get("status"), "cells": cells,
                           "adjusted": [{k: f[k] for k in ("test", "group", "trades", "avg_r", "status", "label")} for f in adj]})
    rounds = []
    for r in (fwd.get("rounds") or []):
        rounds.append(r)
    try:
        from research.library.adjust import rounds as _rounds
        items = {i["id"]: {"base": i["base"], "group": i["group"], "tweaks": i["tweaks"], "why": i["why"], "start": r["start"]}
                 for r in _rounds() for i in r["items"]}
    except Exception:  # noqa: BLE001
        items = {}
    counts = {}
    for s in strategies:
        for c in s["cells"]:
            counts[c["status"]] = counts.get(c["status"], 0) + 1
    return {"run": run.name if run else None, "written": res.get("written"), "n_variants": res.get("n_trials"), "counts": counts,
            "strategies": strategies, "forward": {k: fwd.get(k) for k in ("built", "start", "trades", "counts", "n_tests", "code_changed")},
            "forward_top": [r for r in rows_fwd if r["trades"] >= 1][:15], "adjusted_versions": items, "rounds": rounds,
            "live": {"built": live.get("built"), "qualifying": live.get("qualifying") or [], "setups": len(live.get("setups") or [])},
            "note": "Every strategy stays in the playbook (your call, 7 Dec 2026) and stays TESTING until you change it in "
                    "config/strategies.yaml. The backtest numbers are the stitched out-of-sample walk-forward after costs. The live "
                    "virtual test counts trades from 8 Dec 2026 only: under 30 trades is too few to judge, under 100 is progress, not "
                    "evidence. Setups from a test that qualifies (backtest PROMISING, or 30+ live trades with the 95% range above 0) go "
                    "to the Scan page and alerts, labelled not proven. Paper only."}

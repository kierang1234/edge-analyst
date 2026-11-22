"""Forward test of the strategies with a positive record (validation/forward_book.json, written 22 Nov 2026 before any forward data).

Each cell is frozen: its rule (pinned by config hash) and today's variant. Trades count only when the signal bar opens on or after
forward_start; earlier bars are indicator warm-up. Before a cell reaches its trigger (100 trades) the output is progress only: trades
so far and an estimated judging date, never a win rate or expectancy (CLAUDE.md). At the trigger it is judged once against
config/objective.json. `run()` is called weekly from `python -m quantscreen.book signals --save` and stored in signals.json."""
from __future__ import annotations

import json
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
PREREG = ROOT / "validation" / "forward_book.json"
TRIGGER = 100
WARM = {"1d": 500, "15m": 60, "1h": 120, "5m": 30, "4h": 120}  # calendar days of bars before the start, for indicators


def _specs(cell: dict) -> list:
    files = cell["spec_file"] if isinstance(cell["spec_file"], list) else [cell["spec_file"]]
    out = []
    for f in files:
        s = json.loads((ROOT / f).read_text())
        gids = [g for g in s["groups"] if g in cell["group"].split("+")]
        out += [(s, g) for g in gids]
    return out


def _job(a):
    from . import walkforward as W
    spec, gid, sym = a
    return W.simulate((spec, gid, sym))


def cell_trades(cell: dict, start: pd.Timestamp, now: pd.Timestamp, ex) -> pd.DataFrame:
    from . import walkforward as W
    rows = []
    for spec, gid in _specs(cell):
        W.base_cfg(spec)  # raises if the rule changed after registration
        g = dict(spec["groups"][gid])
        if spec["base"]["timeframe"] != "1d":
            g["provider"] = "yahoo"  # the forward feed (prereg: the GitHub job has no Alpaca keys)
        tf = spec["base"]["timeframe"]
        sim = dict(spec, groups={gid: g}, only_variant=cell["variant"], bars_from=str((start - pd.Timedelta(days=WARM.get(tf, 500))).date()))
        rows += [r for out in ex.map(_job, [(sim, gid, s) for s in W.markets(g)], chunksize=8) for r in out]
    t = pd.DataFrame(rows)
    if t.empty:
        return t
    st = pd.to_datetime(t["signal_time"], utc=True)
    return t[(t["variant"] == cell["variant"]) & (st >= start) & (pd.to_datetime(t["exit_time"], utc=True) < now)].sort_values("signal_time")


def judge(t: pd.DataFrame, per_month: float) -> dict:
    from ..edge.objective import drawdown_p95, load_objective
    from .proof import day_ci
    obj = load_objective()
    r = t["net_r"].to_numpy(float)
    lo, hi = day_ci(r, pd.to_datetime(t["signal_time"], utc=True).dt.floor("D").to_numpy(), 0.95)
    dd = drawdown_p95(r, per_month, obj["risk_pct"])
    ok = len(r) >= obj["constraints"]["min_oos_trades"] and lo is not None and lo > 0 and (dd is None or dd * obj["risk_pct"] <= obj["constraints"]["max_drawdown_pct"])
    return {"trades": int(len(r)), "net_r": round(float(r.mean()), 4), "won_pct": round(float((r > 0).mean() * 100), 1), "ci95": [round(lo, 4), round(hi, 4)],
            "drawdown_12m_p95_r": dd, "pass": bool(ok)}


def run(now: pd.Timestamp | None = None, workers: int = 2, log=print) -> dict:
    from . import walkforward as W
    pre = json.loads(PREREG.read_text())
    start = pd.Timestamp(pre["forward_start"], tz="UTC")
    now = now or pd.Timestamp.now(tz="UTC")
    out = {"id": pre["id"], "forward_start": pre["forward_start"], "built": str(now)[:16], "trigger": TRIGGER, "cells": []}
    with ProcessPoolExecutor(workers, initializer=W._init, initargs=(now.isoformat(),)) as ex:
        for cell in pre["cells"]:
            try:
                t = cell_trades(cell, start, now, ex)
            except Exception as e:
                out["cells"].append({"strategy": cell["strategy"], "group": cell["group"], "error": f"{type(e).__name__}: {str(e)[:80]}"})
                continue
            per_m = cell["record_before"].get("trades_per_month") or 0
            n = int(len(t))
            row = {"strategy": cell["strategy"], "group": cell["group"], "variant": cell["variant"], "trades": n, "trigger": TRIGGER,
                   "last_signal": str(t["signal_time"].max())[:10] if n else None,
                   "estimated_judging_date": str((start + pd.Timedelta(days=30.4 * TRIGGER / per_m)).date()) if per_m else None}
            if n >= TRIGGER:
                row["verdict"] = judge(t, per_m)
            out["cells"].append(row)
            log(f"forward {cell['strategy']} {cell['group']}: {n} of {TRIGGER} trades")
    return out

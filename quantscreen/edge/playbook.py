"""Phase 5 (v2 upgrade): the regime playbook, exactly as pre-registered in validation/playbook.json.

Every engine trade (a saved run's trades, development period only) gets the market regime at its signal bar. The study maps
setup x regime, picks the playbook walk-forward by quarter (a cell is in for a quarter only if earlier quarters made money in it),
and judges the playbook's out-of-sample trades against the objective. `python -m quantscreen.edge playbook` writes
backtests/edge/playbook.json (read by the live card for expected R, P(target 1) and size by edge) and docs/PLAYBOOK.md.
"""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

import numpy as np
import pandas as pd

from . import objective as ob

ROOT = Path(__file__).resolve().parents[2]
SITE = ROOT / "backtests" / "edge" / "playbook.json"
DOC = ROOT / "docs" / "PLAYBOOK.md"
REGIMES = ["high volatility", "chop", "trend up", "trend down", "quiet / squeeze", "range"]
VIX_HIGH = 25.0
SQUEEZE_PCT = 20
MIN_CELL = 30
SHRINK = 50
SIZE = {"A+": 1.0, "A": 0.75, "B": 0.5}


def regime_of(vix, reg_1h, bb_pct) -> str:
    """The pre-registered rule (validation/playbook.json): first match."""
    if vix is not None and np.isfinite(vix) and vix >= VIX_HIGH:
        return "high volatility"
    if reg_1h == "high-volatility chop":
        return "chop"
    if reg_1h == "trending up":
        return "trend up"
    if reg_1h == "trending down":
        return "trend down"
    if bb_pct is not None and np.isfinite(bb_pct) and bb_pct <= SQUEEZE_PCT:
        return "quiet / squeeze"
    return "range"


def key(setup_id: str, counter_trend) -> str:
    return f"{setup_id}_ct" if str(counter_trend).lower() == "true" else setup_id


def shrunk(mean: float, n: int) -> float:
    return mean * n / (n + SHRINK)


def _cell(r: np.ndarray, reach: np.ndarray, base_reach: float) -> dict:
    from .factorlab import boot
    n = len(r)
    if not n:
        return {"n": 0}
    return {"n": int(n), "avg_r": round(float(r.mean()), 4), "won": round(float((r > 0).mean()), 3),
            "expected_r": round(shrunk(float(r.mean()), n), 4),
            "p_t1": round(float((reach.sum() + SHRINK * base_reach) / (n + SHRINK)), 3),
            "avg_win": round(float(r[r > 0].mean()), 3) if (r > 0).any() else None,
            "avg_loss": round(float(r[r <= 0].mean()), 3) if (r <= 0).any() else None}


def study(run_id: str | None = None, log=print) -> dict:
    from .factorlab import _days, boot, build_features, split
    run_id = run_id or json.loads((ROOT / "config" / "edge.json").read_text())["run_id"]
    allf = build_features(run_id, log=log)
    dev, _, hs = split(allf)
    dev = dev.copy()
    dev["regime"] = [regime_of(v, r, b) for v, r, b in zip(dev["context/VIX level"], dev["regime_1h"], dev["volatility/Bollinger width percentile 15m"])]
    dev["cell_setup"] = [key(s, c) for s, c in zip(dev["setup_id"], dev["counter_trend"])]
    t1r = (dev["t1"] - dev["fill"]).abs() / dev["risk_points"]
    dev["reach_t1"] = (dev["mfe_r"] >= t1r).astype(float)
    r_all = dev["net_r"].to_numpy(float)
    start, end = str(dev["fill_utc"].min())[:10], str(dev["exit_utc"].max())[:10]
    # 1. the whole table (in-sample description) and the live lookup
    cells, base_reach = {}, {}
    for s, g in dev.groupby("cell_setup"):
        base_reach[s] = float(g["reach_t1"].mean())
        cells[s] = {"all": _cell(g["net_r"].to_numpy(float), g["reach_t1"].to_numpy(float), base_reach[s])}
        for reg, gg in g.groupby("regime"):
            c = _cell(gg["net_r"].to_numpy(float), gg["reach_t1"].to_numpy(float), base_reach[s])
            b = boot(_days(gg["fill_utc"]), lambda i, x=gg["net_r"].to_numpy(float): float(x[i].mean()))
            c["ci95"] = b["ci95"]
            cells[s][reg] = c
    # 2. walk-forward selection by quarter
    q = pd.to_datetime(dev["fill_utc"], utc=True).dt.tz_convert("America/New_York").dt.tz_localize(None).dt.to_period("Q")
    exit_ = pd.to_datetime(dev["exit_utc"], utc=True)
    qs = sorted(q.unique())
    take = np.zeros(len(dev), bool)
    in_oos = np.zeros(len(dev), bool)
    picks = []
    for i, qq in enumerate(qs):
        if i < 2:
            continue
        qstart = pd.Timestamp(qq.start_time).tz_localize("America/New_York").tz_convert("UTC")
        tr = dev[(exit_ < qstart - pd.Timedelta(days=1)).to_numpy()]
        chosen = []
        for (s, reg), g in tr.groupby(["cell_setup", "regime"]):
            if len(g) >= MIN_CELL and shrunk(float(g["net_r"].mean()), len(g)) > 0:
                chosen.append((s, reg))
        te = (q == qq).to_numpy()
        in_oos |= te
        sel = te & np.array([(s, rg) in chosen for s, rg in zip(dev["cell_setup"], dev["regime"])])
        take |= sel
        picks.append({"quarter": str(qq), "cells": [f"{s} in {rg}" for s, rg in chosen], "trades": int(sel.sum()), "all_trades": int(te.sum())})
    oos = dev[in_oos]
    pb = dev[take]
    oos_start = str(oos["fill_utc"].min())[:10] if len(oos) else start
    ev_pb = ob.evaluate(pb, oos_start, end) if len(pb) else {"n": 0, "meets": False, "why_not": ["no cell qualified"]}
    ev_all = ob.evaluate(oos, oos_start, end)
    # 3. regime x setup table for the doc / page
    table = []
    for s, v in sorted(cells.items(), key=lambda kv: -kv[1]["all"]["n"]):
        row = {"setup": s, "all": v["all"]}
        for reg in REGIMES:
            row[reg] = v.get(reg, {"n": 0})
        table.append(row)
    positive = [(s, reg, c) for s, v in cells.items() for reg, c in v.items()
                if reg != "all" and c["n"] >= MIN_CELL and c.get("ci95") and c["ci95"][0] is not None and c["ci95"][0] > 0]
    out = {"run_id": run_id, "generated": str(pd.Timestamp.now(tz="UTC"))[:16], "rules": "validation/playbook.json",
           "development": {"n": int(len(dev)), "from": start, "to": end, "holdout_from": str(hs.date())},
           "regime_counts": dev["regime"].value_counts().to_dict(), "cells": cells, "table": table, "walk_forward": picks,
           "playbook_oos": ev_pb, "all_oos": ev_all, "positive_cells_in_sample": [f"{s} in {reg} ({c['n']} trades, {c['avg_r']:+.3f}R)" for s, reg, c in positive],
           "size": SIZE, "shrink": SHRINK, "min_cell": MIN_CELL}
    out["summary"] = _summary(out)
    SITE.write_text(json.dumps(out, indent=1, default=str))
    DOC.write_text(markdown(out))
    expected_table.cache_clear()
    for x in out["summary"]:
        log(x)
    return out


def _summary(a: dict) -> list:
    p, al = a["playbook_oos"], a["all_oos"]
    d = a["development"]
    L = [f"{d['n']} development trades from run {a['run_id']}, {d['from']} to {d['to']} (holdout from {d['holdout_from']} not read). Regimes: "
         + ", ".join(f"{k} {v}" for k, v in a["regime_counts"].items()) + "."]
    if p.get("n"):
        L.append(f"Walk-forward playbook (cells that made money in earlier quarters only): {p['n']} trades {p['from']} to {p['to']}, "
                 f"{p['expectancy_r']:+.3f}R a trade after costs (95% interval {p['ci95'][0]} to {p['ci95'][1]}), {p['r_per_month']:+.2f}R a month; "
                 f"every trade in the same quarters: {al['expectancy_r']:+.3f}R over {al['n']}. Meets the objective: {'yes' if p['meets'] else 'no'}.")
    else:
        L.append("Walk-forward playbook: no setup x regime cell made money in earlier quarters, so the playbook took no trades.")
    if a["positive_cells_in_sample"]:
        L.append("Cells with a 95% interval above zero over the whole development period (in-sample description, not a selection): "
                 + "; ".join(a["positive_cells_in_sample"]) + ".")
    else:
        L.append("No setup x regime cell has a 95% interval above zero, even in-sample.")
    L.append("So the playbook for every regime is currently: no tested intraday trade. The live card says which regime it is, the expected R "
             "for the setup there (shrunk, descriptive) and a size of 0 until a setup is proven.")
    return L


def markdown(a: dict) -> str:
    L = ["# Regime playbook (Phase 5)", "", f"Generated {a['generated']} UTC from engine run `{a['run_id']}` by `python -m quantscreen.edge playbook`. "
         f"Rules: `{a['rules']}` (written before the run).", "", "## Summary", ""] + [f"- {x}" for x in a["summary"]] + [""]
    L += ["## Setup x regime (development, in-sample description)", "",
          "Each cell: trades, average net R after costs, 95% day-blocked interval. Win rate is reported, never optimised.", "",
          "| Setup | All | " + " | ".join(REGIMES) + " |", "|---" * (len(REGIMES) + 2) + "|"]
    for row in a["table"]:
        def fmt(c):
            if not c.get("n"):
                return "–"
            ci = c.get("ci95") or [None, None]
            return f"{c['n']} · {c['avg_r']:+.3f}R · {c['won']:.0%}" + (f" ({ci[0]} to {ci[1]})" if ci[0] is not None else "")
        L.append(f"| {row['setup']} | {fmt(row['all'])} | " + " | ".join(fmt(row[r]) for r in REGIMES) + " |")
    L += ["", "## Walk-forward selection", "", "| Quarter | Cells in the playbook | Playbook trades | All trades |", "|---|---|---|---|"]
    for w in a["walk_forward"]:
        L.append(f"| {w['quarter']} | {', '.join(w['cells']) or 'none'} | {w['trades']} | {w['all_trades']} |")
    L += ["", "## What each regime gets", "",
          "- Trend up / trend down, range, quiet / squeeze, high volatility, chop: only setups whose cell is positive out of sample. None is yet; "
          "the card shows the regime, the armed if/then plans and the best trade elsewhere (none while nothing is proven).",
          "- High volatility: setups whose result holds there, at a smaller size; none qualifies.",
          "- Chop / no edge anywhere: say so. The swing setup `daily_pullback_uptrend` is in its forward test (validation/forward_pullback_wide.json).",
          "", "Size by edge: factor 0 when expected R <= 0 or the setup isn't proven; proven A+ 1.0, A 0.75, B 0.5 of the base risk.", ""]
    return "\n".join(L)


# ------------------------------------------------------------------------------------------------ live card helpers
@lru_cache(maxsize=1)
def expected_table() -> dict:
    return json.loads(SITE.read_text()).get("cells", {}) if SITE.exists() else {}


def for_card(setup_key: str | None, regime: str, conviction: str | None, is_proven: bool) -> dict:
    """Expected R, P(target 1) and the size factor for a setup in a regime (validation/playbook.json)."""
    out = {"regime": regime, "expected_r": None, "p_t1": None, "n": 0, "size_factor": 0.0}
    if not setup_key:
        out["why"] = "no setup"
        return out
    cells = expected_table().get(setup_key) or {}
    c = cells.get(regime) or {}
    if c.get("n"):
        out.update(expected_r=c["expected_r"], p_t1=c["p_t1"], n=c["n"], source="development trades in this regime, shrunk toward 0")
    elif (cells.get("all") or {}).get("n"):
        a = cells["all"]
        out.update(expected_r=a["expected_r"], p_t1=a["p_t1"], n=a["n"], source="no trades in this regime: the setup's overall figure, shrunk")
    if out["expected_r"] is None:
        out["why"] = "untested: no measured trades"
    elif out["expected_r"] <= 0:
        out["why"] = f"expected R {out['expected_r']:+.3f} <= 0: size 0"
    elif not is_proven:
        out["why"] = "not proven out of sample: size 0 (paper only)"
    else:
        out["size_factor"] = SIZE.get(conviction or "", 0.0)
        out["why"] = f"proven, {conviction}: {out['size_factor']:g} x base risk"
    return out

"""Phase 1 (v2 upgrade): the engine's objective.

    maximise  R per month = out-of-sample expectancy (R after costs) x trades per month
    subject to  >= min_oos_trades out-of-sample trades, the 95th-percentile Monte Carlo drawdown over 12 months
                <= max_drawdown_pct at risk_pct per trade, and a 95% interval on expectancy above zero.

Win rate is reported and never optimised: a 35% win rate with 2.5R winners beats a 65% one with 0.4R winners.
config/objective.json holds the numbers (risk, drawdown limit, fill delay, financing estimates).
"""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

import numpy as np
import pandas as pd

from . import metrics as m

ROOT = Path(__file__).resolve().parents[2]
OBJECTIVE = ROOT / "config" / "objective.json"
DAYS_PER_MONTH = 365.25 / 12


@lru_cache(maxsize=2)
def _load(path: str) -> dict:
    return json.loads(Path(path).read_text())


def load_objective(path: Path = OBJECTIVE) -> dict:
    return _load(str(path))


def months(start, end) -> float:
    a, b = pd.Timestamp(start), pd.Timestamp(end)
    return max((b - a).days / DAYS_PER_MONTH, 1e-9)


def drawdown_p95(r, trades_per_month: float, risk_pct: float, runs: int = 3000, seed: int = 5) -> float | None:
    """95th percentile of the max drawdown (in R) over 12 months of trades drawn from r, reshuffled."""
    r = np.asarray(r, float)
    n = int(round(12 * trades_per_month))
    if len(r) < 20 or n < 1:
        return None
    rng = np.random.default_rng(seed)
    x = rng.choice(r, (runs, n), replace=True).cumsum(axis=1)
    peak = np.maximum.accumulate(np.concatenate([np.zeros((runs, 1)), x], axis=1), axis=1)[:, 1:]
    dd = (peak - x).max(axis=1)
    return float(np.percentile(dd, 95))


def evaluate(trades: pd.DataFrame, period_start, period_end, cfg: dict | None = None) -> dict:
    """The objective for one set of out-of-sample trades over a test period (the whole period, including months with no
    trades, so trades per month isn't flattered)."""
    cfg = cfg or load_objective()
    c = cfg["constraints"]
    if trades is None or not len(trades):
        return {"n": 0, "r_per_month": 0.0, "meets": False, "why_not": ["no trades"]}
    mo = months(period_start, period_end)
    s = m.stats(trades["net_r"])
    lo, hi = m.bootstrap_ci(trades)
    tpm = s["n"] / mo
    rpm = s["expectancy_r"] * tpm
    dd_r = drawdown_p95(trades["net_r"], tpm, cfg["risk_pct"])
    dd_pct = None if dd_r is None else dd_r * cfg["risk_pct"]
    why = []
    if s["n"] < c["min_oos_trades"]:
        why.append(f"{s['n']} out-of-sample trades (needs {c['min_oos_trades']})")
    if c.get("ci_low_above_zero") and (lo is None or lo <= 0):
        why.append(f"95% interval on expectancy [{lo}, {hi}] includes zero or less")
    if dd_pct is not None and dd_pct > c["max_drawdown_pct"]:
        why.append(f"12-month drawdown (95th pct) {dd_pct:.1f}% at {cfg['risk_pct']}% risk is over the {c['max_drawdown_pct']}% limit")
    if rpm <= 0:
        why.append(f"{rpm:+.2f}R a month: loses after costs")
    return {"n": s["n"], "months": round(mo, 1), "trades_per_month": round(tpm, 2), "expectancy_r": s["expectancy_r"], "ci95": [lo, hi],
            "r_per_month": round(rpm, 3), "r_per_month_ci95": [None if lo is None else round(lo * tpm, 3), None if hi is None else round(hi * tpm, 3)],
            "pct_per_month_at_risk": round(rpm * cfg["risk_pct"], 2), "drawdown_12m_p95_r": None if dd_r is None else round(dd_r, 1),
            "drawdown_12m_p95_pct": None if dd_pct is None else round(dd_pct, 1), "win_rate_reported_not_optimised": s["win_rate"],
            "avg_win_r": s.get("avg_win_r"), "avg_loss_r": s.get("avg_loss_r"), "meets": not why, "why_not": why,
            "from": str(period_start)[:10], "to": str(period_end)[:10]}


def score(ev: dict) -> float:
    """What the improvement loop ranks by: R per month when every constraint is met, else minus infinity."""
    return ev["r_per_month"] if ev.get("meets") else float("-inf")

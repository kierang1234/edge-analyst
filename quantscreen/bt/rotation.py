"""Weekly momentum rotation: a portfolio test (no stops or targets).

Each completed week w: rank the stocks by their return over `lookback_weeks`, ending `skip_weeks`
before w's close. Buy the top N equal-weight at the next week's open, hold until the open after that.
Cost: the round-trip cost (data/costs.csv STOCK row) on the share of the portfolio that changes."""
from __future__ import annotations

import numpy as np
import pandas as pd

from ..data.costs import cost_row
from ..data.store import BarStore
from .run import save, universe
from .split import holdout_start, load_dev


def _metrics(r: np.ndarray) -> dict:
    r = np.asarray(r, float)
    if not len(r):
        return {}
    eq = np.cumprod(1 + r)
    dd = 1 - eq / np.maximum.accumulate(eq)
    return {"weeks": len(r), "cagr_pct": round(float(eq[-1] ** (52 / len(r)) - 1) * 100, 2),
            "vol_pct": round(float(r.std() * np.sqrt(52)) * 100, 2),
            "sharpe": round(float(r.mean() / r.std() * np.sqrt(52)), 2) if r.std() > 0 else None,
            "max_drawdown_pct": round(float(dd.max()) * 100, 1), "total_pct": round(float(eq[-1] - 1) * 100, 1)}


def rotation_weeks(cfg: dict, frames: dict, qqq: pd.DataFrame, reps: int = 0, seed: int = 7, delay: int = 0) -> tuple:
    """Weekly rows (week, picks, gross, net, qqq, turnover) for the strategy, and `reps` random-basket
    return series. frames: symbol -> weekly bars; qqq: QQQ weekly bars."""
    e = cfg["entry"]
    frames = {s: f for s, f in frames.items() if len(f) > e["lookback_weeks"] + 5}
    C = pd.DataFrame({s: f["Close"] for s, f in frames.items()}).sort_index()
    O = pd.DataFrame({s: f["Open"] for s, f in frames.items()}).reindex(C.index)
    qo = qqq["Open"].reindex(C.index)
    mom = C.shift(e["skip_weeks"]) / C.shift(e["skip_weeks"] + e["lookback_weeks"]) - 1
    rt = (cost_row("STOCK")["round_trip"] or 0) / 100  # % of value per round trip
    # bought at next week's open, sold at the open after (delay: buy `delay` weeks later still)
    fwd = O.shift(-2 - delay) / O.shift(-1 - delay) - 1
    qfwd = (qo.shift(-2 - delay) / qo.shift(-1 - delay) - 1)
    rows, prev = [], set()
    rng = np.random.default_rng(seed)
    rand = [[] for _ in range(reps)]
    for w in range(len(C) - 2):
        m = mom.iloc[w].dropna()
        f = fwd.iloc[w]
        m = m[f.reindex(m.index).notna()]
        if len(m) < e["top"] * 2 or pd.isna(qfwd.iloc[w]):
            continue
        pick = list(m.sort_values(ascending=False).index[: e["top"]])
        turnover = len(set(pick) - prev) / e["top"]
        gross = float(f[pick].mean())
        rows.append({"week": C.index[w], "picks": " ".join(pick), "gross": gross, "net": gross - turnover * rt,
                     "cost": turnover * rt, "qqq": float(qfwd.iloc[w]), "turnover": turnover})
        prev = set(pick)
        names = list(m.index)
        for k in range(reps):
            rp = rng.choice(names, e["top"], replace=False)
            rand[k].append(float(f[rp].mean()) - rt)  # a random basket changes almost completely each week
    return pd.DataFrame(rows), rand, len(frames)


def run_rotation(cfg: dict, store: BarStore | None = None, reps: int = 200, seed: int = 7) -> dict:
    store = store or BarStore()
    frames = {s: load_dev(s, "1w", store) for s in universe(cfg["universe"])}
    t, rand, nsym = rotation_weeks(cfg, frames, load_dev("QQQ", "1w", store), reps, seed)
    frames = range(nsym)
    res = {"setup": cfg["id"], "timeframe": "1w", "hypothesis": cfg["hypothesis"], "symbols": len(frames),
           "holdout_start": str(holdout_start("1w", store)), "kind": "portfolio",
           "data_from": str(t["week"].iloc[0]) if len(t) else None, "data_to": str(t["week"].iloc[-1]) if len(t) else None,
           "trades": int(len(t))}
    if len(t):
        res["strategy_gross"] = _metrics(t["gross"])
        res["strategy_net"] = _metrics(t["net"])
        res["qqq_buy_hold"] = _metrics(t["qqq"])
        rc = [_metrics(r)["cagr_pct"] for r in rand]
        res["random_baskets"] = {"reps": reps, "median_cagr_pct": round(float(np.median(rc)), 2),
                                 "p5_p95_cagr_pct": [round(float(np.percentile(rc, 5)), 2), round(float(np.percentile(rc, 95)), 2)],
                                 "pctl_strategy": round(float((np.asarray(rc) < res["strategy_net"]["cagr_pct"]).mean() * 100), 1)}
        res["beat_qqq_weeks_pct"] = round(float((t["net"] > t["qqq"]).mean() * 100), 1)
        res["avg_turnover"] = round(float(t["turnover"].mean()), 2)
        # % a week (not R), for the registry
        res["expectancy"] = {"gross": round(float(t["gross"].mean() * 100), 4), "shares": round(float(t["net"].mean() * 100), 4), "unit": "% per week"}
    return save(cfg, res, t)

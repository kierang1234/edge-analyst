"""Is a strategy x market group proven? (docs/STRATEGIES.md, "How a strategy is proven"; the user's call, 22 Nov 2026.)

Proven = the stitched walk-forward record has 100+ trades, a day-blocked interval above zero at the Bonferroni level for every cell
judged, the 12-month drawdown limit of config/objective.json, and a net mean better than 90% of random entries. Live results can
demote it (30+ live trades averaging below zero, or below the record's 5th percentile)."""
from __future__ import annotations

import numpy as np
import pandas as pd

def cells() -> int:
    """Strategy x market-group cells in the current book: the Bonferroni count (19 in v1, 25 with the v2 ETF groups)."""
    from .walkforward import load_book
    return sum(len(s["groups"]) for s in load_book())


CONF = 1 - 0.05 / cells()
MIN_TRADES = 100
MIN_LIVE = 30


def day_ci(r: np.ndarray, days: np.ndarray, conf: float, reps: int = 4000, seed: int = 11) -> tuple:
    g = pd.DataFrame({"r": r, "d": days}).groupby("d")["r"].agg(["sum", "count"])
    if len(g) < 2:
        return (None, None)
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, len(g), size=(reps, len(g)))
    m = g["sum"].to_numpy()[idx].sum(1) / g["count"].to_numpy()[idx].sum(1)
    a = (1 - conf) / 2
    return float(np.quantile(m, a)), float(np.quantile(m, 1 - a))


def judge(record: pd.DataFrame, fold_list: list, random_pctl: float | None = None) -> dict:
    from ..edge.objective import drawdown_p95, load_objective, months
    if record is None or not len(record):
        return {"record": {"trades": 0}, "status": "no trades", "why_not": ["no record trades"]}
    obj = load_objective()
    r = record["net_r"].to_numpy(float)
    st = pd.to_datetime(record["signal_time"], utc=True)
    days = st.dt.strftime("%Y-%m-%d").to_numpy()
    lo95, hi95 = day_ci(r, days, 0.95)
    lo, hi = day_ci(r, days, CONF)
    mo = months(fold_list[0][0], fold_list[-1][1])
    tpm = len(r) / mo
    dd = drawdown_p95(r, tpm, obj["risk_pct"])
    dd_pct = None if dd is None else dd * obj["risk_pct"]
    eq = np.cumsum(r)
    rec = {"trades": int(len(r)), "from": str(st.min().date()), "to": str(st.max().date()), "net_r": round(float(r.mean()), 4),
           "won_pct": round(float((r > 0).mean() * 100), 1), "ci95": [round(lo95, 4), round(hi95, 4)] if lo95 is not None else None,
           "ci_strict": [round(lo, 4), round(hi, 4)] if lo is not None else None, "strict_level": round(CONF, 4),
           "trades_per_month": round(tpm, 2), "r_per_month": round(float(r.mean()) * tpm, 3),
           "drawdown_12m_p95_pct": None if dd_pct is None else round(dd_pct, 1),
           "max_drawdown_r": round(float((np.maximum.accumulate(np.r_[0, eq]) - np.r_[0, eq]).max()), 2),
           "p5_r": round(float(np.percentile(r, 5)), 3), "long_pct": round(float((record["side"] == "long").mean() * 100), 1),
           "sample": "out-of-sample walk-forward (each fold's variant picked from earlier data only)"}
    why = []
    if len(r) < MIN_TRADES:
        why.append(f"{len(r)} record trades (needs {MIN_TRADES})")
    if lo is None or lo <= 0:
        why.append(f"strict interval ({CONF:.2%}) includes zero or less")
    if dd_pct is not None and dd_pct > obj["constraints"]["max_drawdown_pct"]:
        why.append(f"12-month drawdown (95th pct) {dd_pct:.1f}% over the {obj['constraints']['max_drawdown_pct']}% limit")
    status = "proven" if not why else ("against" if r.mean() <= 0 else "watch")
    return {"record": rec, "status": status, "why_not": why}


def with_random(cell: dict) -> dict:
    """Apply the random-entry rule after the baseline is known."""
    p = cell.get("random_pctl")
    if cell["status"] == "proven" and (p is None or p <= 90):
        cell["status"] = "watch"
        cell["why_not"] = cell.get("why_not", []) + [f"not better than 90% of random entries ({'n/a' if p is None else round(p, 1)})"]
    return cell


def demoted(record: dict, live: list) -> str | None:
    """Live results (net R, oldest first) -> reason to show WATCH only, or None."""
    if len(live) < MIN_LIVE:
        return None
    last = np.asarray(live[-MIN_LIVE:], float)
    if last.mean() < 0:
        return f"last {MIN_LIVE} live results average {last.mean():+.2f}R"
    if record.get("p5_r") is not None and last.mean() < record["p5_r"]:
        return f"last {MIN_LIVE} live results below the record's 5th percentile"
    return None


# ---------------------------------------------------------------- random-entry baseline (workers)
def _random_one(job: tuple) -> tuple:
    from ..bt.baselines import random_entries
    from .walkforward import _W, base_cfg, load_bars
    spec, gid, symbol, t, start, reps = job
    df = load_bars(symbol, spec["base"]["timeframe"], gid, provider=spec["groups"][gid].get("provider", "yahoo"))
    df = df[df.index >= start - pd.Timedelta(days=90)]
    if len(df) < 60:
        return None
    cfg = {**base_cfg(spec), "costs": [spec["groups"][gid]["cost"]]}
    if spec.get("day_trade"):  # random entries get the same one-day trade: fill at the open, out by the close
        cfg = {**cfg, "targets": spec["day_trade"]["targets"], "exit": {"max_bars": 1}}
    t = t.assign(**{f"net_r_{cfg['costs'][0]}": t["net_r"]})
    holds = None
    if spec.get("random_match_holds"):  # strategy search (protocol amendment 1): random trades held as long as the rule's own
        ix = df.index
        holds = np.maximum(1, ix.searchsorted(pd.to_datetime(t["exit_time"], utc=True)) - ix.searchsorted(pd.to_datetime(t["signal_time"], utc=True)))
    out = random_entries({symbol: df}, cfg, t, reps, holds=holds)
    dist = out.get(f"net_{cfg['costs'][0]}_dist")
    return (np.asarray(dist, float) * len(t), len(t)) if dist and len(dist) == reps else None


def random_pctl(spec: dict, gid: str, record: pd.DataFrame, ex, reps: int | None = None) -> float | None:
    """Percentile of the record's net mean among random-entry runs with the same markets, counts, sides and stop sizes."""
    reps = reps or (30 if record["symbol"].nunique() > 50 else 100)
    start = pd.to_datetime(record["signal_time"], utc=True).min()
    jobs = [(spec, gid, s, g[["symbol", "side", "risk_atr", "net_r", "signal_time", "exit_time"]].reset_index(drop=True), start, reps)
            for s, g in record.groupby("symbol")]
    sums, n = np.zeros(reps), 0
    for res in ex.map(_random_one, jobs, chunksize=4):
        if res is not None:
            sums += res[0]
            n += res[1]
    if not n:
        return None
    means = sums / n
    return round(float((means < record["net_r"].mean()).mean() * 100), 1)

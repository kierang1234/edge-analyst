"""Accuracy and edge metrics for a replay run. Code computes every number; R is after costs unless named gross."""
from __future__ import annotations

import numpy as np
import pandas as pd

ET = "America/New_York"
MIN_TRADES = 100


def stats(r, hold=None) -> dict:
    r = np.asarray([x for x in r if x is not None and not np.isnan(x)], float)
    if not len(r):
        return {"n": 0}
    eq = np.cumsum(r)
    dd = float((np.maximum.accumulate(np.r_[0, eq]) - np.r_[0, eq]).max())
    wins, losses = r[r > 0], r[r <= 0]
    streak = best = 0
    for x in r:
        streak = streak + 1 if x <= 0 else 0
        best = max(best, streak)
    sd, dn = r.std(ddof=1) if len(r) > 1 else 0.0, r[r < 0].std(ddof=1) if (r < 0).sum() > 1 else 0.0
    return {"n": int(len(r)), "win_rate": round(float((r > 0).mean()), 3), "avg_win_r": round(float(wins.mean()), 3) if len(wins) else None,
            "avg_loss_r": round(float(losses.mean()), 3) if len(losses) else None, "expectancy_r": round(float(r.mean()), 3),
            "total_r": round(float(r.sum()), 2), "profit_factor": round(float(wins.sum() / -losses.sum()), 2) if losses.sum() < 0 else None,
            "max_drawdown_r": round(dd, 2), "longest_losing_streak": int(best),
            "sharpe_per_trade": round(float(r.mean() / sd), 3) if sd else None, "sortino_per_trade": round(float(r.mean() / dn), 3) if dn else None,
            "avg_hold_bars": round(float(np.mean(hold)), 1) if hold is not None and len(hold) else None}


def bootstrap_ci(trades: pd.DataFrame, n: int = 3000, seed: int = 7) -> tuple:
    """95% interval on expectancy, resampling whole trading days (trades on one day aren't independent)."""
    if len(trades) < 10:
        return (None, None)
    day = pd.to_datetime(trades["fill_utc"], utc=True).dt.tz_convert(ET).dt.date
    groups = [g["net_r"].to_numpy() for _, g in trades.groupby(day)]
    rng = np.random.default_rng(seed)
    means = []
    for _ in range(n):
        pick = rng.integers(0, len(groups), len(groups))
        x = np.concatenate([groups[i] for i in pick])
        means.append(x.mean())
    return (round(float(np.percentile(means, 2.5)), 3), round(float(np.percentile(means, 97.5)), 3))


def table(trades: pd.DataFrame, by: str) -> list:
    if trades.empty or by not in trades:
        return []
    out = []
    for k, g in trades.groupby(by, dropna=False):
        s = stats(g["net_r"], g.get("hold_bars"))
        out.append({"key": str(k), **s})
    return sorted(out, key=lambda x: -(x.get("expectancy_r") or -9))


def heatmap(trades: pd.DataFrame, rows: str, cols: str) -> dict:
    if trades.empty:
        return {"rows": [], "cols": [], "cells": []}
    pv = trades.pivot_table(index=rows, columns=cols, values="net_r", aggfunc=["mean", "count"])
    r, c = [str(x) for x in pv.index], [str(x) for x in pv["mean"].columns]
    cells = [[{"avg": None if pd.isna(pv["mean"].iloc[i, j]) else round(float(pv["mean"].iloc[i, j]), 2),
               "n": int(pv["count"].iloc[i, j]) if not pd.isna(pv["count"].iloc[i, j]) else 0} for j in range(len(c))] for i in range(len(r))]
    return {"rows": r, "cols": c, "cells": cells}


def calibration(trades: pd.DataFrame) -> dict:
    """Do better grades win more? Grades are compared on the second half of the trades, with each grade's predicted
    win rate taken from the first half (so the Brier score isn't graded on the data that set the forecast)."""
    order = ["A+", "A", "B", "C"]
    if trades.empty:
        return {"grades": [], "monotonic": None, "brier": None}
    t = trades.sort_values("fill_utc")
    half = len(t) // 2
    first, second = t.iloc[:half], t.iloc[half:]
    rows, prev, mono = [], None, True
    pred = {g: float((first[first["conviction"] == g]["net_r"] > 0).mean()) for g in order if (first["conviction"] == g).any()}
    for g in order:
        x = t[t["conviction"] == g]
        if not len(x):
            continue
        s = stats(x["net_r"])
        rows.append({"grade": g, **s, "predicted_win_rate": round(pred[g], 3) if g in pred else None})
        if prev is not None and s["expectancy_r"] > prev:
            mono = False
        prev = s["expectancy_r"]
    brier = None
    s2 = second[second["conviction"].isin(pred)]
    if len(s2):
        p = s2["conviction"].map(pred).to_numpy(float)
        y = (s2["net_r"] > 0).to_numpy(float)
        brier = round(float(np.mean((p - y) ** 2)), 4)
    return {"grades": rows, "monotonic": mono if len(rows) > 1 else None, "brier": brier,
            "note": "Monotonic means each better grade had a higher expectancy than the next one down."}


def directional(cards: pd.DataFrame, thr: float = 0.15) -> dict:
    """How often the factor groups' lean pointed the right way, and whether waiting was right (no 1-ATR move either way
    by the end of the day)."""
    out = {}
    lean = np.sign(cards["group_total"].where(cards["group_total"].abs() >= thr))
    for h in ("1h", "4h", "eod", "5d"):
        col = f"fwd_{h}"
        if col not in cards:
            continue
        ok = lean.notna() & cards[col].notna()
        hit = (np.sign(cards.loc[ok, col]) == lean[ok])
        out[h] = {"n": int(ok.sum()), "accuracy": round(float(hit.mean()), 3) if ok.any() else None}
    w = cards[(cards["action"] == "WAIT") & cards.get("fwd_eod", pd.Series(dtype=float)).notna()] if "fwd_eod" in cards else cards.iloc[:0]
    out["wait_was_right"] = {"n": int(len(w)), "share": round(float((w["fwd_eod"].abs() < 1).mean()), 3) if len(w) else None,
                             "note": "WAIT counted right when price ended the day within 1 ATR of the decision price"}
    return out


def excursions(trades: pd.DataFrame) -> list:
    out = []
    for k, g in trades.groupby("setup_id"):
        losers, winners = g[g["net_r"] <= 0], g[g["net_r"] > 0]
        out.append({"setup": k, "n": len(g), "median_mfe_r": round(float(g["mfe_r"].median()), 2), "median_mae_r": round(float(g["mae_r"].median()), 2),
                    "losers_that_reached_1r": round(float((losers["mfe_r"] >= 1).mean()), 3) if len(losers) else None,
                    "winners_that_went_minus_0_8r": round(float((winners["mae_r"] <= -0.8).mean()), 3) if len(winners) else None})
    return out


def monte_carlo(r, risk_pct: float = 0.5, n_trades: int | None = None, runs: int = 5000, seed: int = 11) -> dict:
    r = np.asarray(r, float)
    if len(r) < 20:
        return {"runs": 0, "note": "fewer than 20 trades"}
    n_trades = n_trades or len(r)
    rng = np.random.default_rng(seed)
    dds, finals = [], []
    for _ in range(runs):
        x = rng.choice(r, n_trades, replace=True)
        eq = np.cumsum(x)
        dds.append(float((np.maximum.accumulate(np.r_[0, eq]) - np.r_[0, eq]).max()))
        finals.append(float(eq[-1]))
    pct = lambda a, q: round(float(np.percentile(a, q)), 2)
    return {"runs": runs, "trades_per_run": n_trades, "risk_pct": risk_pct,
            "max_drawdown_r": {"p5": pct(dds, 5), "p50": pct(dds, 50), "p95": pct(dds, 95)},
            "max_drawdown_pct": {k: round(v * risk_pct, 1) for k, v in {"p5": pct(dds, 5), "p50": pct(dds, 50), "p95": pct(dds, 95)}.items()},
            "final_r": {"p5": pct(finals, 5), "p50": pct(finals, 50), "p95": pct(finals, 95)}}


def folds(trades: pd.DataFrame, k: int = 4) -> list:
    """Sequential time slices. The engine's parameters were fixed before this data was read, so every slice is
    out-of-sample with respect to them; the slices show whether the result is stable through time."""
    if trades.empty:
        return []
    t = trades.sort_values("fill_utc").reset_index(drop=True)
    out = []
    for i, part in enumerate(np.array_split(t, k)):
        if len(part):
            out.append({"fold": i + 1, "from": str(part["fill_utc"].iloc[0])[:10], "to": str(part["fill_utc"].iloc[-1])[:10], **stats(part["net_r"])})
    return out


def edge_table(trades: pd.DataFrame, run_id: str, start=None, end=None) -> dict:
    """What the live engine reads (config/edge.json): per setup, out-of-sample results and a status. 'proven' needs the full
    Phase 1 objective (edge/objective.py): 100+ trades, CI above zero, positive R a month, drawdown inside the limit."""
    from .objective import evaluate
    out = {}
    if trades.empty:
        return out
    start = start if start is not None else pd.to_datetime(trades["fill_utc"], utc=True).min()
    end = end if end is not None else pd.to_datetime(trades["fill_utc"], utc=True).max()
    key = trades["setup_id"] + np.where(trades.get("counter_trend", False), "_ct", "")
    for k, g in trades.groupby(key):
        s = stats(g["net_r"])
        ev = evaluate(g, start, end)
        lo, hi = ev.get("ci95", [None, None])
        status = ("proven" if ev["meets"] else
                  "avoid" if s["n"] >= MIN_TRADES and (s["expectancy_r"] <= 0) else
                  "too few trades" if s["n"] < MIN_TRADES else "not significant")
        out[k] = {"oos_trades": s["n"], "oos_win_rate": s["win_rate"], "oos_avg_r": s["expectancy_r"], "oos_profit_factor": s.get("profit_factor"),
                  "oos_ci_low": lo, "oos_ci_high": hi, "oos_r_per_month": ev.get("r_per_month"), "oos_trades_per_month": ev.get("trades_per_month"),
                  "oos_drawdown_12m_p95_pct": ev.get("drawdown_12m_p95_pct"), "oos_from": ev.get("from"), "oos_to": ev.get("to"),
                  "why_not": ev.get("why_not"), "status": status, "run_id": run_id}
    return out

"""Do the agents' scores predict results? Reads the settled reviews and says so plainly.

Only reviews whose plan filled (triggered) count; their R is after estimated costs, settled from bars with the journal's rules.
Under 30 filled trades: too few to judge. From 30 on: the rank correlation between score and R with a 95% bootstrap interval, and the
average R of setups the gate would pass against those it would hold back. If the interval includes 0, the scores are not shown to
predict anything, and the report says so."""
from __future__ import annotations

import numpy as np
import pandas as pd

MIN_N = 30


def _boot(x: np.ndarray, y: np.ndarray, f, reps: int = 2000, seed: int = 7) -> tuple:
    rng = np.random.default_rng(seed)
    n = len(x)
    vals = []
    for _ in range(reps):
        i = rng.integers(0, n, n)
        v = f(x[i], y[i])
        if np.isfinite(v):
            vals.append(v)
    return (float(np.percentile(vals, 2.5)), float(np.percentile(vals, 97.5))) if vals else (np.nan, np.nan)


def _spearman(x, y) -> float:
    if len(set(x)) < 2 or len(set(y)) < 2:
        return np.nan
    return float(pd.Series(x).rank().corr(pd.Series(y).rank()))


def summarise(df: pd.DataFrame, min_score: float = 7.0, min_rr: float = 2.0) -> dict:
    out = {"reviews": int(len(df))}
    if df.empty:
        out["verdict"] = "No reviews yet."
        return out
    out["unreviewed"] = int((df["verdict"] == "UNREVIEWED").sum())
    s = df[df["settled_utc"].notna()]
    t = s[(s["triggered"] == 1) & s["result_r"].notna() & s["score"].notna()].copy()
    out.update({"settled": int(len(s)), "filled": int(len(t)), "not_filled": int((s["triggered"] == 0).sum())})
    if t.empty:
        out["verdict"] = "No filled trades settled yet: nothing to compare."
        return out
    t["won"] = t["result_r"] > 0
    out["by_verdict"] = {v: {"trades": int(len(g)), "won_pct": round(100 * g["won"].mean(), 1), "avg_r": round(g["result_r"].mean(), 3)}
                         for v, g in t.groupby("verdict")}
    bins = pd.cut(t["score"], [-0.1, 4.99, 6.99, 8.99, 10], labels=["0-4", "5-6", "7-8", "9-10"])
    out["by_score"] = {str(b): {"trades": int(len(g)), "won_pct": round(100 * g["won"].mean(), 1), "avg_r": round(g["result_r"].mean(), 3)}
                       for b, g in t.groupby(bins, observed=True)}
    gate = (t["score"] >= min_score) & (t["rr"].fillna(0) >= min_rr)
    out["gate"] = {"passed": {"trades": int(gate.sum()), "avg_r": round(float(t.loc[gate, "result_r"].mean()), 3) if gate.any() else None},
                   "held_back": {"trades": int((~gate).sum()), "avg_r": round(float(t.loc[~gate, "result_r"].mean()), 3) if (~gate).any() else None}}
    x, y = t["score"].to_numpy(float), t["result_r"].to_numpy(float)
    rho = _spearman(x, y)
    out["rank_corr"] = None if not np.isfinite(rho) else round(rho, 3)
    if len(t) < MIN_N:
        out["verdict"] = f"Too few to judge: {len(t)} filled trades of the {MIN_N} needed. Don't trust the scores yet."
        return out
    lo, hi = _boot(x, y, _spearman)
    out["rank_corr_ci95"] = [round(lo, 3), round(hi, 3)]
    if gate.any() and (~gate).any():
        g = gate.to_numpy()
        d = float(y[g].mean() - y[~g].mean())
        out["gate_difference_r"] = round(d, 3)
    if not np.isfinite(lo) or lo <= 0 <= hi:
        out["verdict"] = (f"The scores do NOT predict results so far: rank correlation {rho:+.2f}, 95% interval {lo:+.2f} to {hi:+.2f} "
                          f"includes zero ({len(t)} filled trades). Gating alerts on them would be guesswork.")
    elif lo > 0:
        out["verdict"] = (f"Higher scores have gone with better results in this sample: rank correlation {rho:+.2f} (95% interval "
                          f"{lo:+.2f} to {hi:+.2f}, {len(t)} filled trades). Still a sample, not a guarantee.")
    else:
        out["verdict"] = (f"Higher scores have gone with WORSE results: rank correlation {rho:+.2f} (95% interval {lo:+.2f} to {hi:+.2f}). "
                          "Don't gate on them.")
    mine = df[df["mine_r"].notna()]
    if len(mine):
        out["your_trades"] = {"trades": int(len(mine)), "avg_r": round(float(mine["mine_r"].mean()), 3)}
    return out


def text(rep: dict) -> str:
    lines = ["# Do the agent scores predict results?", "", rep.get("verdict", ""), "",
             f"Reviews {rep.get('reviews', 0)} · unreviewed {rep.get('unreviewed', 0)} · settled {rep.get('settled', 0)} · "
             f"filled {rep.get('filled', 0)} · not filled {rep.get('not_filled', 0)}"]
    for name in ("by_verdict", "by_score"):
        if rep.get(name):
            lines += ["", f"## {name.replace('_', ' ')}", "| group | trades | won % | avg R |", "|---|---|---|---|"]
            lines += [f"| {k} | {v['trades']} | {v['won_pct']} | {v['avg_r']:+.3f} |" for k, v in rep[name].items()]
    if rep.get("gate"):
        g = rep["gate"]
        lines += ["", f"Gate would pass {g['passed']['trades']} (avg {g['passed']['avg_r']}R) and hold back {g['held_back']['trades']} "
                      f"(avg {g['held_back']['avg_r']}R)."]
    lines += ["", "R is after estimated costs, settled from bars with the journal's rules. Scores are opinions from free models, not "
                  "probabilities."]
    return "\n".join(lines)

"""Statistics for validation: bootstrap intervals, Deflated Sharpe Ratio, Probability of Backtest
Overfitting (CSCV)."""
from __future__ import annotations

import itertools
import math
from statistics import NormalDist

import numpy as np

N01 = NormalDist()
EULER = 0.5772156649


def bootstrap_ci(r, reps: int = 10000, conf: float = 0.95, block: int = 1, seed: int = 11) -> tuple:
    """Percentile interval for the mean. block > 1: moving-block bootstrap (keeps runs of trades together)."""
    r = np.asarray(r, float)
    n = len(r)
    if n < 2:
        return (float("nan"), float("nan"))
    rng = np.random.default_rng(seed)
    if block <= 1:
        means = r[rng.integers(0, n, size=(reps, n))].mean(axis=1)
    else:
        k = math.ceil(n / block)
        starts = rng.integers(0, max(1, n - block + 1), size=(reps, k))
        idx = (starts[:, :, None] + np.arange(block)).reshape(reps, -1)[:, :n]
        means = r[np.minimum(idx, n - 1)].mean(axis=1)
    a = (1 - conf) / 2
    return float(np.quantile(means, a)), float(np.quantile(means, 1 - a))


def sharpe(r) -> float:
    r = np.asarray(r, float)
    return float(r.mean() / r.std(ddof=1)) if len(r) > 1 and r.std(ddof=1) > 0 else 0.0


def expected_max_sharpe(n_trials: int, var_trials: float) -> float:
    """SR0: the best Sharpe expected from n_trials strategies with no skill (Bailey & Lopez de Prado)."""
    if n_trials <= 1 or var_trials <= 0:
        return 0.0
    return math.sqrt(var_trials) * ((1 - EULER) * N01.inv_cdf(1 - 1 / n_trials) + EULER * N01.inv_cdf(1 - 1 / (n_trials * math.e)))


def deflated_sharpe(r, n_trials: int, var_trials: float) -> dict:
    """Probability the true Sharpe beats SR0, given the number of trials, skew and fat tails."""
    r = np.asarray(r, float)
    t = len(r)
    if t < 3:
        return {"dsr": None}
    sr = sharpe(r)
    z = (r - r.mean()) / r.std(ddof=0) if r.std(ddof=0) > 0 else r * 0
    skew, kurt = float((z ** 3).mean()), float((z ** 4).mean())
    sr0 = expected_max_sharpe(n_trials, var_trials)
    den = 1 - skew * sr + (kurt - 1) / 4 * sr ** 2
    dsr = N01.cdf((sr - sr0) * math.sqrt(t - 1) / math.sqrt(den)) if den > 0 else None
    return {"dsr": dsr, "sharpe": sr, "sr0": sr0, "skew": skew, "kurtosis": kurt, "n_trials": n_trials, "t": t}


def pbo_cscv(m: np.ndarray, blocks: int = 16) -> dict:
    """m: T periods x N variants of returns. Combinatorially symmetric cross-validation: for every way of
    picking half the blocks as in-sample, take the best in-sample variant and see where it ranks
    out-of-sample. PBO = share of splits where it ranks at or below the median (logit <= 0)."""
    m = np.asarray(m, float)
    T, N = m.shape
    if N < 2 or T < blocks:
        return {"pbo": None, "reason": f"need >= 2 variants and >= {blocks} periods (have {N}, {T})"}
    parts = np.array_split(np.arange(T), blocks)
    sums = np.array([m[p].sum(axis=0) for p in parts])  # blocks x N
    counts = np.array([len(p) for p in parts])
    logits = []
    for ins in itertools.combinations(range(blocks), blocks // 2):
        mask = np.zeros(blocks, bool)
        mask[list(ins)] = True
        is_perf = sums[mask].sum(axis=0) / counts[mask].sum()
        oos_perf = sums[~mask].sum(axis=0) / counts[~mask].sum()
        best = int(np.argmax(is_perf))
        rank = (oos_perf < oos_perf[best]).sum() + 0.5 * ((oos_perf == oos_perf[best]).sum() - 1) + 1  # 1..N
        w = rank / (N + 1)
        logits.append(math.log(w / (1 - w)))
    logits = np.asarray(logits)
    return {"pbo": float((logits <= 0).mean()), "splits": len(logits), "variants": N, "periods": T}


def cluster_bootstrap_ci(r, clusters, reps: int = 10000, conf: float = 0.95, seed: int = 11) -> tuple:
    """Interval for the mean per trade, resampling whole clusters (e.g. trading days) so trades that
    happen together, and so move together, aren't counted as independent evidence."""
    r = np.asarray(r, float)
    keys, inv = np.unique(np.asarray(clusters), return_inverse=True)
    if len(keys) < 2:
        return (float("nan"), float("nan"))
    sums = np.bincount(inv, weights=r)
    counts = np.bincount(inv).astype(float)
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, len(keys), size=(reps, len(keys)))
    means = sums[idx].sum(axis=1) / counts[idx].sum(axis=1)
    a = (1 - conf) / 2
    return float(np.quantile(means, a)), float(np.quantile(means, 1 - a))

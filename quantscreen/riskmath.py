# Ported from TradingAgents 1.0.1 (Tauric Research, https://github.com/TauricResearch/TradingAgents), src/compute/series.ts,
# correlation.ts, risk.ts, portfolio.ts and optimize.ts. Copyright 2026 Tauric Research; licensed under the Apache License 2.0
# (licenses/TradingAgents-LICENSE.txt). Changes: rewritten in Python / numpy, results as dicts; maximum-Sharpe and the efficient
# frontier left out (they rest on in-sample mean returns); minimum variance solved by projected gradient on the capped simplex
# instead of the active-set method; a correlation-adjusted risk for open trades (combined_trade_risk) added for Edge Analyst.
"""Return, risk and portfolio figures from dated closes (user's call, 4 Dec 2026: port TradingAgents' free parts, no Tauric key).

Conventions (as TradingAgents states them): simple daily returns between neighbouring closes on the dates every series shares;
volatility = sample standard deviation x sqrt(sessions a year); VaR / expected shortfall historical, one day, 95%, positive losses;
Sortino = annualized mean excess / downside deviation over every day; Calmar = annualized return / deepest drawdown; a figure needs
enough returns (LEAST) and is None with the reason in `notes` otherwise. Descriptive only: none of these is a forecast or a signal.
"""
from __future__ import annotations

import math

import numpy as np
import pandas as pd

LEAST = {"volatility": 20, "var": 100, "shortfall": 250, "beta": 60}
ANNUALIZED_DAYS = 90
SPLIT_LIKE = -0.45
TOL = 1e-13


def _r(x, d=2):
    return None if x is None or (isinstance(x, float) and not math.isfinite(x)) else round(float(x), d)


def align(series: dict) -> pd.DataFrame:
    """{label: pd.Series of closes indexed by date} -> one column each, on the dates every series has (NaN dropped)."""
    df = pd.concat({k: pd.Series(v, dtype=float) for k, v in series.items()}, axis=1, join="inner").dropna()
    df.index = pd.to_datetime(df.index)
    return df.sort_index()


def simple_returns(values) -> np.ndarray:
    v = np.asarray(values, float)
    return v[1:] / v[:-1] - 1


def correlate(series: dict, of: str = "returns") -> dict:
    df = align(series)
    n = len(df)
    pts = n - 1 if of == "returns" else n
    if pts < 3:
        return {"error": f"the series share {n} dates; a correlation needs at least 3 {'returns' if of == 'returns' else 'values'}"}
    if of == "returns" and (df <= 0).any().any():
        return {"error": f"{df.columns[(df <= 0).any().values][0]} has a value at or below zero, so its returns are not defined"}
    cols = [simple_returns(df[c]) if of == "returns" else df[c].to_numpy(float) for c in df.columns]
    return {"of": of, "observations": n, "from": str(df.index[0].date()), "to": str(df.index[-1].date()), "labels": list(df.columns),
            "matrix": [[_pearson(a, b) for b in cols] for a in cols]}


def _pearson(x, y):
    x, y = np.asarray(x, float), np.asarray(y, float)
    dx, dy = x - x.mean(), y - y.mean()
    vx, vy = (dx * dx).sum(), (dy * dy).sum()
    if vx == 0 or vy == 0:
        return None
    return _r(max(-1.0, min(1.0, (dx * dy).sum() / math.sqrt(vx * vy))), 4)


def _drawdown(dates, closes):
    peak, worst = 0, (0.0, 0, 0)
    for i, c in enumerate(closes):
        if c > closes[peak]:
            peak = i
        d = c / closes[peak] - 1
        if d < worst[0]:
            worst = (d, peak, i)
    if worst[0] >= 0:
        return None
    lvl = closes[worst[1]]
    back = next((i for i in range(worst[2] + 1, len(closes)) if closes[i] >= lvl), None)
    return {"depth_pct": _r(worst[0] * 100), "peak": str(dates[worst[1]].date()), "trough": str(dates[worst[2]].date()),
            "recovered": None if back is None else str(dates[back].date())}


def _windows(dates, closes):
    to = dates[-1]
    starts = [("1 week", to - pd.Timedelta(days=7)), ("1 month", to - pd.DateOffset(months=1)), ("3 months", to - pd.DateOffset(months=3)),
              ("6 months", to - pd.DateOffset(months=6)), ("year to date", pd.Timestamp(year=to.year - 1, month=12, day=31)),
              ("1 year", to - pd.DateOffset(months=12))]
    out = []
    for name, st in starts:
        idx = [i for i, d in enumerate(dates) if d <= st]
        if idx:
            out.append({"window": name, "from": str(dates[idx[-1]].date()), "return_pct": _r((closes[-1] / closes[idx[-1]] - 1) * 100)})
    return out


def risk_of(closes: pd.Series, label: str = "", per_year: int = 252, risk_free_pct: float = 0.0) -> dict:
    s = pd.Series(closes, dtype=float).dropna()
    s.index = pd.to_datetime(s.index)
    s = s.sort_index()
    if len(s) < 2:
        return {"error": f"{label} has {len(s)} closes; returns need at least 2"}
    if (s <= 0).any():
        return {"error": f"{label} has a close at or below zero, so its returns are not defined"}
    dates, c = list(s.index), s.to_numpy(float)
    daily = simple_returns(c)
    n = len(daily)
    notes = []
    span = (dates[-1] - dates[0]).days
    total = c[-1] / c[0] - 1
    vol = daily.std(ddof=1) * math.sqrt(per_year) if n >= LEAST["volatility"] else None
    rec = daily[-20:]
    vol20 = rec.std(ddof=1) * math.sqrt(per_year) if len(rec) >= LEAST["volatility"] else None
    if vol is None:
        notes.append(f"volatility, Sharpe and Sortino need at least {LEAST['volatility']} daily returns; there are {n}")
    srt = np.sort(daily)
    k = math.ceil(0.05 * n)
    var = -srt[k - 1] if n >= LEAST["var"] else None
    es = -srt[:k].mean() if n >= LEAST["var"] else None
    if n < LEAST["var"]:
        notes.append(f"VaR and expected shortfall need at least {LEAST['var']} daily returns; there are {n}")
    elif n < LEAST["shortfall"]:
        notes.append(f"expected shortfall rests on {k} worst days only")
    rf = risk_free_pct / 100 / per_year
    ex = daily - rf
    sharpe = ex.mean() * per_year / vol if vol else None
    down = math.sqrt((np.minimum(0, ex) ** 2).mean() * per_year)
    sortino = ex.mean() * per_year / down if vol is not None and down > 0 else None
    ann = (1 + total) ** (365 / span) - 1 if span >= ANNUALIZED_DAYS else None
    dd = _drawdown(dates, c)
    calmar = ann / -(dd["depth_pct"] / 100) if ann is not None and dd else None
    for i, r in enumerate(daily):
        if r <= SPLIT_LIKE:
            notes.append(f"the {r * 100:.1f}% move on {dates[i + 1].date()} looks like an unadjusted split or a data error")
    b, w = int(daily.argmax()), int(daily.argmin())
    return {"label": label, "from": str(dates[0].date()), "to": str(dates[-1].date()), "last_close": float(c[-1]), "returns": n,
            "windows": _windows(dates, c), "total_return_pct": _r(total * 100), "annualized_return_pct": _r(ann * 100) if ann is not None else None,
            "volatility_pct": _r(vol * 100) if vol is not None else None, "volatility_20d_pct": _r(vol20 * 100) if vol20 is not None else None,
            "max_drawdown": dd, "var_95_1d_pct": _r(var * 100) if var is not None else None,
            "shortfall_95_1d_pct": _r(es * 100) if es is not None else None,
            "best_day": {"date": str(dates[b + 1].date()), "return_pct": _r(daily[b] * 100)} if daily[b] > 0 else None,
            "worst_day": {"date": str(dates[w + 1].date()), "return_pct": _r(daily[w] * 100)} if daily[w] < 0 else None,
            "sharpe": _r(sharpe, 3) if sharpe is not None else None, "sortino": _r(sortino, 3) if sortino is not None else None,
            "calmar": _r(calmar, 3) if calmar is not None else None, "notes": notes}


def relative_of(asset: pd.Series, bench: pd.Series, a_label="asset", b_label="benchmark", per_year: int = 252, risk_free_pct=0.0) -> dict:
    df = align({a_label: asset, b_label: bench})
    if (df <= 0).any().any():
        return {"error": "a close at or below zero leaves returns undefined"}
    ra, rb = simple_returns(df[a_label]), simple_returns(df[b_label])
    n = len(ra)
    if n < LEAST["beta"]:
        return {"error": f"{a_label} and {b_label} share {n} daily returns; beta needs at least {LEAST['beta']}"}
    ma, mb = ra.mean(), rb.mean()
    cov, vb, va = ((ra - ma) * (rb - mb)).sum(), ((rb - mb) ** 2).sum(), ((ra - ma) ** 2).sum()
    if vb == 0:
        return {"error": f"{b_label} does not move over these dates"}
    beta = cov / vb
    res = ra - ma - beta * (rb - mb)
    se = math.sqrt((res ** 2).sum() / (n - 2) / vb)
    corr = 0.0 if va == 0 else cov / math.sqrt(va * vb)
    rf = risk_free_pct / 100 / per_year
    alpha = (ma - rf - beta * (mb - rf)) * per_year
    act = ra - rb
    te = act.std(ddof=1) * math.sqrt(per_year)
    return {"asset": a_label, "benchmark": b_label, "from": str(df.index[0].date()), "to": str(df.index[-1].date()), "returns": n,
            "beta": _r(beta, 4), "beta_se": _r(se, 4), "correlation": _r(corr, 4), "r_squared": _r(corr ** 2, 4), "alpha_pct": _r(alpha * 100),
            "tracking_error_pct": _r(te * 100), "information_ratio": _r(act.mean() * per_year / te, 3) if te > 0 else None,
            "notes": ["with a risk-free rate of 0, alpha is the return beyond what beta explains"] if risk_free_pct == 0 else []}


def covariance(cols: np.ndarray) -> np.ndarray:
    """cols: one row per series (returns). Sample covariance (n - 1)."""
    return np.atleast_2d(np.cov(np.asarray(cols, float), ddof=1))


def variance_shares(sigma: np.ndarray, w: np.ndarray) -> np.ndarray | None:
    m = sigma @ w
    var = float(w @ m)
    apart = float((w * w * np.diag(sigma)).sum())
    return w * m / var if var > 1e-12 * apart else None


def portfolio_risk(holdings: dict, benchmark: pd.Series | None = None, per_year: int = 252) -> dict:
    """holdings: {label: (closes, weight)}; long-only, constant weights rebalanced daily, on shared dates."""
    neg = [k for k, (_, w) in holdings.items() if w < 0]
    if neg:
        return {"error": f"{', '.join(neg)} has a negative weight; short positions are outside this long-only measure"}
    tot = sum(w for _, w in holdings.values())
    if not tot > 0:
        return {"error": "the weights sum to 0"}
    labels = list(holdings)
    w = np.array([holdings[k][1] / tot for k in labels])
    df = align({k: holdings[k][0] for k in labels})
    if (df <= 0).any().any():
        return {"error": "a close at or below zero leaves returns undefined"}
    if len(df) - 1 < LEAST["volatility"]:
        return {"error": f"the series share {len(df) - 1} daily returns; a covariance needs at least {LEAST['volatility']}"}
    cols = np.array([simple_returns(df[k]) for k in labels])
    daily = w @ cols
    values = pd.Series(100 * np.cumprod(np.r_[1.0, 1 + daily]), index=df.index)
    risk = risk_of(values, "portfolio", per_year)
    sigma = covariance(cols)
    sh = variance_shares(sigma, w)
    dev = np.sqrt(np.diag(sigma))
    corr = [[_r(max(-1, min(1, sigma[i, j] / (dev[i] * dev[j]))), 4) if dev[i] * dev[j] > 0 else None for j in range(len(labels))]
            for i in range(len(labels))]
    out = {"holdings": [{"label": k, "given": holdings[k][1], "weight": _r(w[i], 4), "variance_share_pct": _r(sh[i] * 100) if sh is not None else None}
                        for i, k in enumerate(labels)],
           "risk": risk, "correlation": {"labels": labels, "matrix": corr},
           "effective_holdings": {"by_weight": _r(1 / (w ** 2).sum()), "by_risk": _r(1 / (sh ** 2).sum()) if sh is not None else None},
           "benchmark": None, "notes": [f"the weights given sum to {tot:g}; each is divided by that sum"] if abs(tot - 1) > 1e-9 else []}
    if benchmark is not None:
        rel = relative_of(values, benchmark, "portfolio", "benchmark", per_year)
        out["benchmark"] = None if "error" in rel else rel
    return out


# ---------------------------------------------------------------- optimisation (long-only, analysis only, in-sample)
def ledoit_wolf(cols: np.ndarray) -> tuple:
    """Ledoit-Wolf (2004) shrinkage toward m I, as scikit-learn's ledoit_wolf. cols: one row per series."""
    x = np.asarray(cols, float)
    p, n = x.shape
    c = x - x.mean(axis=1, keepdims=True)
    s = c @ c.T / n
    m = np.trace(s) / p
    d2 = ((s - m * np.eye(p)) ** 2).sum() / p
    b2 = sum(((np.outer(c[:, k], c[:, k]) - s) ** 2).sum() for k in range(n)) / (n * n * p)
    b2 = min(d2, b2)
    sh = 0.0 if d2 == 0 else b2 / d2
    return (1 - sh) * s + sh * m * np.eye(p), sh


def project_capped(v, cap: float) -> np.ndarray:
    """Euclidean projection onto {sum w = 1, 0 <= w <= cap} (Wang and Lu 2015), exact piecewise-linear search for tau."""
    v = np.asarray(v, float)
    at = lambda tau: np.minimum(cap, np.maximum(0.0, v - tau))  # noqa: E731
    br = np.unique(np.r_[v, v - cap])
    for lo, hi in zip(br[:-1], br[1:]):
        a, b = at(lo).sum(), at(hi).sum()
        if a >= 1 >= b:
            return at(lo if a == b else lo + (a - 1) / (a - b) * (hi - lo))
    return np.full(len(v), cap)


def min_variance(sigma: np.ndarray, cap: float = 1.0, iters: int = 20000) -> np.ndarray:
    """Long-only minimum-variance weights with a cap, by projected gradient (step 1 / largest eigenvalue)."""
    p = len(sigma)
    cap = max(cap, 1.0 / p)
    w = project_capped(np.full(p, 1.0 / p), cap)
    L = float(np.linalg.eigvalsh(sigma).max()) or 1.0
    for _ in range(iters):
        nw = project_capped(w - (sigma @ w) / L, cap)
        if np.abs(nw - w).max() < 1e-12:
            w = nw
            break
        w = nw
    return w


def risk_parity(sigma: np.ndarray, sweeps: int = 10000) -> np.ndarray | None:
    """Equal risk contributions (Griveau-Billion, Richard and Roncalli 2013, cyclical coordinate descent); None if it doesn't settle."""
    sigma = np.asarray(sigma, float)
    n = len(sigma)
    y = 1 / np.sqrt(np.diag(sigma))
    for _ in range(sweeps):
        moved = 0.0
        for i in range(n):
            own = sigma[i, i]
            c = sigma[i] @ y - own * y[i]
            nx = (-c + math.sqrt(c * c + 4 * own / n)) / (2 * own)
            moved = max(moved, abs(nx - y[i]) / nx)
            y[i] = nx
        if moved <= TOL:
            break
    w = y / y.sum()
    sh = variance_shares(sigma, w)
    return w if sh is not None and np.all(np.abs(sh - 1 / n) <= 1e-8) else None


def allocations(series: dict, cap: float = 1.0, per_year: int = 252) -> dict:
    """Minimum-variance and risk-parity weights from daily returns on shared dates (Ledoit-Wolf covariance). In-sample, for analysis:
    the past covariance, not a forecast."""
    df = align(series)
    if len(df) - 1 < LEAST["volatility"] or len(df.columns) < 2:
        return {"error": "need 2+ series sharing 20+ daily returns"}
    labels = list(df.columns)
    cols = np.array([simple_returns(df[k]) for k in labels])
    sigma, shrink = ledoit_wolf(cols)

    def desc(w):
        if w is None:
            return None
        sh = variance_shares(sigma, w)
        return {"weights": {k: _r(w[i], 4) for i, k in enumerate(labels)},
                "volatility_pct": _r(math.sqrt(float(w @ sigma @ w) * per_year) * 100),
                "risk_share_pct": {k: _r(sh[i] * 100) for i, k in enumerate(labels)} if sh is not None else None}
    return {"from": str(df.index[0].date()), "to": str(df.index[-1].date()), "returns": len(df) - 1, "shrinkage": _r(shrink, 4),
            "min_variance": desc(min_variance(sigma, cap)), "risk_parity": desc(risk_parity(sigma)),
            "note": "In-sample: weights from past daily returns (Ledoit-Wolf covariance). Analysis only, not a forecast or a trade call."}


# ---------------------------------------------------------------- Edge Analyst: open trades together
def combined_trade_risk(trades: list, closes: dict, lookback: int = 250) -> dict:
    """trades: [{'label', 'market', 'side' (+1 / -1), 'risk_eur'}]; closes: {market: pd.Series of daily closes}.
    If every stop is hit the loss is the sum of the risks. Day to day, trades in markets that move together act like one bigger
    position: the correlation-adjusted risk sqrt(r' C r) (r signed by side, C the daily-return correlation over `lookback` sessions)
    says how much of the total moves as one. Pairs with |correlation| >= 0.7 are flagged."""
    if not trades:
        return {"trades": 0}
    mk = sorted({t["market"] for t in trades})
    df = align({m: closes[m] for m in mk if m in closes}).iloc[-(lookback + 1):] if mk else pd.DataFrame()
    total = float(sum(t["risk_eur"] for t in trades))
    out = {"trades": len(trades), "total_at_stops_eur": _r(total), "pairs": []}
    if len(trades) < 2 or df.shape[1] < 1 or len(df) < LEAST["volatility"] + 1:
        out["adjusted_eur"] = _r(total) if len(trades) < 2 else None
        return out
    rets = {m: simple_returns(df[m]) for m in df.columns}
    r = np.array([t["side"] * t["risk_eur"] for t in trades], float)
    C = np.array([[1.0 if a["market"] == b["market"] else (_pearson(rets[a["market"]], rets[b["market"]]) or 0.0)
                   if a["market"] in rets and b["market"] in rets else 0.0 for b in trades] for a in trades])
    out["adjusted_eur"] = _r(math.sqrt(max(0.0, float(r @ C @ r))))
    out["independent_eur"] = _r(math.sqrt(float((r ** 2).sum())))
    for i in range(len(trades)):
        for j in range(i + 1, len(trades)):
            same = C[i, j] * trades[i]["side"] * trades[j]["side"]
            if abs(C[i, j]) >= 0.7:
                out["pairs"].append({"a": trades[i]["label"], "b": trades[j]["label"], "correlation": _r(C[i, j], 2),
                                     "acts_as": "one bigger position" if same > 0 else "a hedge (they offset)"})
    out["from"], out["to"] = str(df.index[0].date()), str(df.index[-1].date())
    return out

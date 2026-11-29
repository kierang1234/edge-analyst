"""The validation_v3 protocol for one strategy x market group: walk-forward picks, stitched record, stats, baselines, status."""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd
from statistics import NormalDist

_N = NormalDist()


class norm:  # noqa: N801  (scipy isn't installed)
    ppf = staticmethod(_N.inv_cdf)
    cdf = staticmethod(_N.cdf)


def skew(r):
    r = np.asarray(r, float)
    s = r.std()
    return float(((r - r.mean()) ** 3).mean() / s ** 3) if s > 0 else 0.0


def kurtosis(r, fisher=False):
    r = np.asarray(r, float)
    s = r.std()
    k = float(((r - r.mean()) ** 4).mean() / s ** 4) if s > 0 else 3.0
    return k - 3 if fisher else k

ROOT = Path(__file__).resolve().parents[2]
V3 = json.loads((ROOT / "research" / "validation_v3.json").read_text())
PASS = V3["pass"]
MIN_TRAIN = 30


# ---------- folds and picks ----------

def folds(kind: str, start: pd.Timestamp, end: pd.Timestamp) -> list:
    if kind == "daily":
        ys = range(2008, end.year + 1)
        return [(pd.Timestamp(f"{y}-01-01", tz="UTC"), min(pd.Timestamp(f"{y + 1}-01-01", tz="UTC"), end)) for y in ys
                if pd.Timestamp(f"{y}-01-01", tz="UTC") > start]
    if kind == "short":
        qs = pd.date_range(pd.Timestamp("2025-01-01", tz="UTC"), end, freq="QS")
    else:
        qs = pd.date_range(pd.Timestamp("2018-01-01", tz="UTC"), end, freq="6MS")
    edges = list(qs) + [end]
    return [(a, b) for a, b in zip(edges[:-1], edges[1:]) if b > a]


def lower_bound(r: np.ndarray) -> float:
    if len(r) < 2:
        return -np.inf
    return float(r.mean() - 1.96 * r.std(ddof=1) / np.sqrt(len(r)))


def walk(trades: pd.DataFrame, fold_list: list, embargo_days: int) -> tuple:
    """-> (record trades, picks per fold). Train = trades that EXITED before fold start - embargo (purged)."""
    rec, picks = [], []
    for a, b in fold_list:
        cut = a - pd.Timedelta(days=embargo_days)
        tr = trades[trades["exit_time"] < cut]
        best, best_lb = None, 0.0
        for v, g in tr.groupby("variant"):
            if len(g) < MIN_TRAIN:
                continue
            lb = lower_bound(g["net_r"].to_numpy(float))
            if lb > best_lb:
                best, best_lb = v, lb
        picks.append({"from": str(a.date()), "to": str(b.date()), "variant": best, "train_lb": None if best is None else round(best_lb, 4)})
        if best is not None:
            te = trades[(trades["variant"] == best) & (trades["signal_time"] >= a) & (trades["signal_time"] < b)]
            rec.append(te)
    r = pd.concat(rec) if rec else trades.iloc[0:0]
    return r.sort_values("signal_time"), picks


def current_pick(trades: pd.DataFrame, now: pd.Timestamp, embargo_days: int) -> str | None:
    _, p = walk(trades, [(now, now + pd.Timedelta(days=1))], embargo_days)
    return p[0]["variant"]


# ---------- statistics ----------

def day_ci(r: np.ndarray, days: np.ndarray, conf: float = 0.95, reps: int = 3000, seed: int = 7) -> tuple:
    if len(r) < 10:
        return (None, None)
    s = pd.DataFrame({"r": r, "d": days}).groupby("d")["r"].agg(["sum", "size"])
    rng = np.random.default_rng(seed)
    k = rng.integers(0, len(s), (reps, len(s)))
    m = s["sum"].to_numpy()[k].sum(1) / s["size"].to_numpy()[k].sum(1)
    q = (1 - conf) / 2
    return float(np.quantile(m, q)), float(np.quantile(m, 1 - q))


def max_losing_run(r: np.ndarray) -> int:
    best = cur = 0
    for x in r:
        cur = cur + 1 if x <= 0 else 0
        best = max(best, cur)
    return best


def mc_dd(r: np.ndarray, per_year: float, risk_pct: float = 0.5, runs: int = 3000, seed: int = 11) -> float | None:
    if len(r) < 20:
        return None
    n = max(int(round(per_year)), 1)
    rng = np.random.default_rng(seed)
    x = rng.choice(r, (runs, n), replace=True)
    eq = np.cumsum(x, axis=1)
    peak = np.maximum.accumulate(np.concatenate([np.zeros((runs, 1)), eq], axis=1), axis=1)[:, 1:]
    dd = (peak - eq).max(axis=1)
    return float(np.percentile(dd, 95) * risk_pct)


def monthly(t: pd.DataFrame) -> np.ndarray:
    """R per calendar month over the span traded, zeros for months without trades (a common time basis across trials)."""
    if t.empty:
        return np.array([])
    m = t["signal_time"].dt.tz_convert("UTC").dt.tz_localize(None).dt.to_period("M")
    s = t.groupby(m)["net_r"].sum()
    full = pd.period_range(s.index.min(), s.index.max(), freq="M")
    return s.reindex(full, fill_value=0.0).to_numpy(float)


def deflated_sharpe(r: np.ndarray, n_trials: int, sr_var: float | None = None) -> float | None:
    """Bailey & Lopez de Prado (2014) on MONTHLY R: probability the Sharpe beats the expected best of n_trials unskilled ones.
    sr_var None = the variance of a Sharpe estimate under no skill (1/T), the gate; the trials' own spread (which includes the
    deliberately bad variants) is reported beside it as the stricter reading."""
    if sr_var is None:
        sr_var = 1.0 / max(len(r), 1)
    if len(r) < 24 or r.std(ddof=1) == 0:
        return None
    sr = r.mean() / r.std(ddof=1)
    g = 0.5772156649
    n = max(n_trials, 2)
    sr0 = np.sqrt(max(sr_var, 1e-12)) * ((1 - g) * norm.ppf(1 - 1 / n) + g * norm.ppf(1 - 1 / (n * np.e)))
    sk, ku = skew(r), kurtosis(r, fisher=False)
    den = np.sqrt(max(1 - sk * sr + (ku - 1) / 4 * sr ** 2, 1e-9))
    return float(norm.cdf((sr - sr0) * np.sqrt(len(r) - 1) / den))


def stats(t: pd.DataFrame, years: float | None = None) -> dict:
    if t.empty:
        return {"trades": 0}
    r = t["net_r"].to_numpy(float)
    days = pd.to_datetime(t["signal_time"], utc=True).dt.tz_convert("America/New_York").dt.date.to_numpy()
    lo, hi = day_ci(r, days)
    win, loss = r[r > 0].sum(), -r[r <= 0].sum()
    eq = np.cumsum(r)
    span = years or max((t["signal_time"].max() - t["signal_time"].min()).days / 365.25, 1 / 12)
    hold_h = (pd.to_datetime(t["exit_time"]) - pd.to_datetime(t["fill_time"])).dt.total_seconds() / 3600
    return {
        "trades": int(len(r)), "from": str(t["signal_time"].min().date()), "to": str(t["signal_time"].max().date()),
        "win_pct": round(float((r > 0).mean() * 100), 1), "avg_r": round(float(r.mean()), 4),
        "avg_r_gross": round(float(t["gross_r"].mean()), 4),
        "avg_r_stress": round(float(t["net_r_stress"].mean()), 4) if "net_r_stress" in t else None,
        "avg_r_perfect_fill": round(float(t["net_r_perfect"].mean()), 4) if "net_r_perfect" in t and t["net_r_perfect"].notna().any() else None,
        "ci95": [None if lo is None else round(lo, 4), None if hi is None else round(hi, 4)],
        "profit_factor": round(float(win / loss), 3) if loss > 0 else None,
        "max_dd_r": round(float((np.maximum.accumulate(np.r_[0, eq]) - np.r_[0, eq]).max()), 2),
        "max_losing_run": max_losing_run(r), "trades_per_month": round(len(r) / span / 12, 2),
        "mc_dd_12m_p95_pct": None if mc_dd(r, len(r) / span) is None else round(mc_dd(r, len(r) / span), 1),
        "sharpe_per_trade": round(float(r.mean() / r.std(ddof=1)), 4) if len(r) > 2 and r.std(ddof=1) > 0 else None,
        "hold_hours_median": round(float(hold_h.median()), 1), "hold_hours_max": round(float(hold_h.max()), 1),
        "overnight_pct": round(float((t["nights"] > 0).mean() * 100), 1), "max_nights": int(t["nights"].max()),
    }


def breakdown(t: pd.DataFrame, by: str) -> dict:
    if t.empty:
        return {}
    out = {}
    for k, g in t.groupby(by):
        r = g["net_r"].to_numpy(float)
        out[str(k)] = {"trades": int(len(r)), "win_pct": round(float((r > 0).mean() * 100), 1), "avg_r": round(float(r.mean()), 4)}
    return out


def hold_tag(t: pd.DataFrame, max_days: int) -> str:
    if t.empty or t["nights"].max() == 0:
        return "Intraday"
    if max_days <= 5:
        return f"Multi-day (up to {max_days} days)"
    exp = max(1, int(round(t["hold_bars"].median()))) if "hold_bars" in t else max_days
    return f"Long hold (expected {exp} days, max {max_days} days)"


# ---------- baselines ----------

def random_baseline(rec: pd.DataFrame, frames: dict, reps: int = 200, seed: int = 3) -> dict:
    """Random entries with the same market, side, stop distance (in ATR), holding length and cost as each record trade."""
    if len(rec) < 20:
        return {}
    rng = np.random.default_rng(seed)
    means = []
    by_sym = {s: g for s, g in rec.groupby("symbol")}
    arrays = {s: tuple(frames[s][k].to_numpy(float) for k in ("Open", "High", "Low", "Close")) for s in by_sym if s in frames}
    for _ in range(reps):
        tot, cnt = 0.0, 0
        for s, g in by_sym.items():
            if s not in arrays:
                continue
            o, h, l, c = arrays[s]
            n = len(o)
            hold = np.maximum(g["hold_bars"].to_numpy(int), 1)
            sides = g["side"].to_numpy(int)
            riskf = (g["risk"] / g["fill"]).to_numpy(float)
            costr = (g["gross_r"] - g["net_r"]).to_numpy(float)
            starts = rng.integers(1, np.maximum(n - hold - 1, 2))
            for st, hb, sd, rf, cr in zip(starts, hold, sides, riskf, costr):
                fill = o[st]
                risk = rf * fill
                stop = fill - sd * risk
                seg_l, seg_h = l[st:st + hb], h[st:st + hb]
                hitk = np.flatnonzero(seg_l <= stop) if sd > 0 else np.flatnonzero(seg_h >= stop)
                if len(hitk):
                    g_r = -1.0
                else:
                    g_r = sd * (c[min(st + hb - 1, n - 1)] - fill) / risk
                tot += g_r - cr
                cnt += 1
        means.append(tot / max(cnt, 1))
    m = np.asarray(means)
    actual = rec["net_r"].mean()
    return {"reps": reps, "random_mean": round(float(m.mean()), 4), "random_p95": round(float(np.percentile(m, 95)), 4),
            "pctl": round(float((m < actual).mean() * 100), 1)}


def buy_hold(rec: pd.DataFrame, frames: dict) -> dict:
    """Strategy % return (position notional, after costs) vs holding the market long for the same total time."""
    if rec.empty:
        return {}
    strat = float((rec["net_r"] * rec["risk"] / rec["fill"]).sum() * 100)
    bh = 0.0
    for s, g in rec.groupby("symbol"):
        f = frames.get(s)
        if f is None or len(f) < 2:
            continue
        lr = np.diff(np.log(f["Close"].to_numpy(float)))
        bh += float(np.nanmean(lr)) * g["hold_bars"].sum() * 100
    return {"strategy_pct": round(strat, 2), "buy_hold_pct": round(bh, 2), "beats": strat > bh}


# ---------- status ----------

def judge(st: dict, extra: dict, long_hold: bool) -> tuple:
    why = []
    n = st.get("trades", 0)
    if n == 0:
        return "FAIL", ["no walk-forward trades (no variant was positive on its training years)"]
    avg = st["avg_r"]
    if n < PASS["min_trades"]:
        why.append(f"{n} trades (< {PASS['min_trades']})")
    lo = st["ci95"][0]
    if lo is None or lo <= 0:
        why.append("95% interval includes zero" if lo is not None else "too few for an interval")
    d = extra.get("dsr")
    if d is None or d < PASS["deflated_sharpe_min"]:
        why.append(f"deflated Sharpe {d if d is None else round(d, 3)} < {PASS['deflated_sharpe_min']} after {extra.get('trials')} trials")
    if st.get("profit_factor") is None or st["profit_factor"] < PASS["profit_factor_min"]:
        why.append(f"profit factor {st.get('profit_factor')} < {PASS['profit_factor_min']}")
    if st.get("mc_dd_12m_p95_pct") is None or st["mc_dd_12m_p95_pct"] > PASS["mc_dd_12m_p95_max_pct"]:
        why.append(f"12-month MC drawdown p95 {st.get('mc_dd_12m_p95_pct')}% > {PASS['mc_dd_12m_p95_max_pct']}%")
    if st.get("avg_r_stress") is None or st["avg_r_stress"] <= 0:
        why.append(f"not positive at 1.5x costs ({st.get('avg_r_stress')})")
    rb = extra.get("random") or {}
    if not rb or rb.get("pctl", 0) < PASS["beats_random_pctl"]:
        why.append(f"random-entry percentile {rb.get('pctl')} < {PASS['beats_random_pctl']}")
    fl = extra.get("flipped_avg_r")
    if fl is not None and fl >= avg:
        why.append(f"flipped signal does as well ({fl:+.3f}R)")
    bh = extra.get("buy_hold") or {}
    if bh and not bh.get("beats"):
        why.append(f"does not beat buy-and-hold over the same exposure ({bh['strategy_pct']}% vs {bh['buy_hold_pct']}%)")
    if long_hold and (extra.get("avg_r_stress_fin") is None or extra["avg_r_stress_fin"] <= 0):
        why.append("long hold: not positive at 1.5x costs and 1.5x financing")
    if not why:
        return "PASS", []
    if avg > 0 and n >= 30:
        return "PROMISING", why
    if avg <= 0:
        why.insert(0, f"loses after costs ({avg:+.3f}R a trade)")
    return "FAIL", why

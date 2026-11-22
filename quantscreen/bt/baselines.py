"""What the setup has to beat: random entries with the same exits, and buy-and-hold."""
from __future__ import annotations

import numpy as np
import pandas as pd

from .engine import run_orders
from .rules import atr, day_info, eligible_bars

REPS = 200


def random_entries(data: dict, cfg: dict, trades: pd.DataFrame, reps: int = REPS, seed: int = 7, holds=None) -> dict:
    """data: symbol -> dev bars. For each symbol, the same number of trades as the setup took there,
    signalled on random eligible bars, with sides and stop distances (in ATRs) drawn from the
    setup's own trades, the same targets and exits. Returns the distribution of mean net R.
    holds: optional holding lengths (bars) of the setup's own trades; each random trade then draws its time exit from them, so a
    rule with its own exit (e.g. a close back below an average) is compared with random trades held about as long."""
    if trades.empty:
        return {"reps": 0}
    rng = np.random.default_rng(seed)
    intraday = cfg["timeframe"] not in ("1d", "1w")
    sides = trades["side"].map({"long": 1, "short": -1}).to_numpy()
    ratios = trades["risk_atr"].dropna().to_numpy()
    if not len(ratios):
        return {"reps": 0}
    prep = {}
    for sym, df in data.items():
        k = int((trades["symbol"] == sym).sum())
        if not k:
            continue
        el = np.nonzero(eligible_bars(df, cfg))[0]
        if not len(el):
            continue
        prep[sym] = (df, k, el, atr(df), day_info(df)["last"] if intraday else None)
    means = {p: [] for p in cfg["costs"]}
    gross = []
    for _ in range(reps):
        rs = []
        for sym, (df, k, el, a, last) in prep.items():
            pick = np.sort(rng.choice(el, size=min(k * 3, len(el)), replace=False))  # extra: some overlap and get skipped
            orders = []
            for i in pick:
                sgn = int(rng.choice(sides))
                orders.append({"i": int(i), "side": sgn, "type": "market", "stop_dist": float(rng.choice(ratios)) * a[i],
                               "valid_until": int(i) + 1, "exit_by": int(last[i]) if intraday and cfg["exit"].get("session_close") else None,
                               "max_bars": int(rng.choice(holds)) if holds is not None and len(holds) else cfg["exit"].get("max_bars")})
            t = run_orders(df, orders, cfg["targets"], sym, "random", tuple(cfg["costs"]))
            if len(t) > k:  # spread over the whole period like the setup's own trades
                t = [t[x] for x in sorted(rng.choice(len(t), size=k, replace=False))]
            rs += t
        if not rs:
            continue
        r = pd.DataFrame(rs)
        gross.append(r["gross_r"].mean())
        for p in cfg["costs"]:
            means[p].append(r[f"net_r_{p}"].mean())
    out = {"reps": len(gross), "gross_mean": float(np.mean(gross)) if gross else None,
           "gross_p5_p95": [float(np.percentile(gross, 5)), float(np.percentile(gross, 95))] if gross else None}
    for p, v in means.items():
        if v:
            out[f"net_{p}_mean"] = float(np.mean(v))
            out[f"net_{p}_dist"] = v
    out["gross_dist"] = gross
    return out


def percentile(value: float, dist: list) -> float | None:
    return round(float((np.asarray(dist) < value).mean() * 100), 1) if dist else None


def buy_and_hold(data: dict, hold_bars: int) -> dict:
    """Total return over the window and the average return over the setup's typical holding length."""
    rows = []
    for sym, df in data.items():
        if len(df) < hold_bars + 2:
            continue
        c = df["Close"].to_numpy(float)
        fwd = c[hold_bars:] / c[:-hold_bars] - 1
        rows.append({"symbol": sym, "total_pct": (c[-1] / c[0] - 1) * 100, "avg_hold_pct": float(fwd.mean() * 100),
                     "from": df.index[0], "to": df.index[-1]})
    return {"per_symbol": rows,
            "qqq_total_pct": next((r["total_pct"] for r in rows if r["symbol"] == "QQQ"), None),
            "median_total_pct": float(np.median([r["total_pct"] for r in rows])) if rows else None,
            "median_avg_hold_pct": float(np.median([r["avg_hold_pct"] for r in rows])) if rows else None}

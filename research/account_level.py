"""Account-level view of the two best-supported ETF rules against holding the S&P 500. Rules: research/account_level.json
(written first). python -m research.account_level -> ACCOUNT_LEVEL.md, backtests/research/account_level.json. Refuses a second run."""
from __future__ import annotations

import json
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
PRE = json.loads((ROOT / "research" / "account_level.json").read_text())
OUT = ROOT / "backtests" / "research" / "account_level.json"
START, END = (pd.Timestamp(x, tz="UTC") for x in PRE["window"])
COST = 0.0034
SPECS = {"ETF-TREND": [("X203_v1", "etfs"), ("X401_v1", "etfs_wide")], "X2501": [("X2501_v1", "etfs"), ("X2501_v1", "etfs_wide")]}


def slot_returns(df: pd.DataFrame, trades: pd.DataFrame, cost: float = COST) -> tuple:
    """One ETF's daily slot return (0 in cash) and whether it was invested at that day's close or traded that day."""
    c = df["Close"].to_numpy(float)
    prev = np.r_[np.nan, c[:-1]]
    f, held = np.ones(len(df)), np.zeros(len(df), bool)
    pos = pd.Series(range(len(df)), index=df.index)
    for t in trades.itertuples():
        i, k = pos[pd.Timestamp(t.fill_time).floor("D")], pos[pd.Timestamp(t.exit_time).floor("D")]
        held[i:k + 1] = True
        if i == k:
            f[i] *= t.exit_price / t.fill * (1 - cost)
            continue
        f[i] *= c[i] / t.fill * (1 - cost / 2)
        f[i + 1:k] *= c[i + 1:k] / prev[i + 1:k]
        f[k] *= t.exit_price / prev[k] * (1 - cost / 2)
    return f - 1, held


def stats(r: pd.Series) -> dict:
    e = (1 + r).cumprod()
    dd = (e / np.maximum(e.cummax(), 1.0) - 1).min()
    y = (1 + r).groupby(r.index.year).prod() - 1
    return {"growth_pct_yr": round((e.iloc[-1] ** (252 / len(r)) - 1) * 100, 2), "vol_pct": round(r.std() * 252 ** .5 * 100, 2),
            "sharpe": round(r.mean() / r.std() * 252 ** .5, 2), "max_drawdown_pct": round(dd * 100, 1),
            "worst_year": [int(y.idxmin()), round(y.min() * 100, 1)]}


def sharpe_diff(a: np.ndarray, b: np.ndarray, level: float, n: int = 2000, block: int = 21, seed: int = 7) -> list:
    rng, L = np.random.default_rng(seed), len(a)
    d = []
    for _ in range(n):
        ix = (rng.integers(0, L - block + 1, L // block + 1)[:, None] + np.arange(block)).ravel()[:L]
        x, y = a[ix], b[ix]
        d.append((x.mean() / x.std() - y.mean() / y.std()) * 252 ** .5)
    return [round(float(v), 2) for v in np.quantile(d, [(1 - level) / 2, 1 - (1 - level) / 2])]


def verdict(full: dict, late: dict, spy_full: dict, spy_late: dict, ci: list) -> str:
    if full["sharpe"] > spy_full["sharpe"] and late["sharpe"] > spy_late["sharpe"] and ci[0] > 0:
        return "BETTER"
    if full["max_drawdown_pct"] > spy_full["max_drawdown_pct"] / 2 and full["growth_pct_yr"] < spy_full["growth_pct_yr"]:
        return "SAFER, NOT RICHER"
    return "NO BETTER"


def main() -> dict:
    if OUT.exists():
        raise SystemExit("already run once (one look)")
    from quantscreen.book import walkforward as W
    from quantscreen.data.store import BarStore
    store = BarStore()
    spy = store.load("SPY", "1d", "yahoo")["Close"]
    days = spy.index[(spy.index >= START) & (spy.index <= END)]
    rules, hold, avail = {}, None, None
    n_trades = {}
    with ProcessPoolExecutor(6, initializer=W._init, initargs=((END + pd.Timedelta(days=1)).isoformat(),)) as ex:
        for name, parts in SPECS.items():
            num, den, inv, hr = (pd.Series(0.0, index=days) for _ in range(4))
            n_trades[name] = 0
            for file, gid in parts:
                spec = dict(json.loads((ROOT / "setups" / "search" / f"{file}.json").read_text()), keep_open=True, only_variant="base")
                ms = W.markets(spec["groups"][gid])
                for sym, rows in zip(ms, ex.map(W.simulate, [(spec, gid, s) for s in ms], chunksize=4)):
                    df = store.load(sym, "1d", "yahoo")
                    df = df[df.index <= END]
                    if len(df) <= 260:
                        continue
                    t = pd.DataFrame(rows)
                    if len(t):
                        t["exit_price"] = t["fill"] + t["gross_r"] * t["risk"]  # long only: the engine's gross R is (exit - fill) / risk
                    r, held = slot_returns(df, t)
                    live = df.index[260:]
                    use = live.intersection(days)
                    num = num.add(pd.Series(r, index=df.index).reindex(use), fill_value=0)
                    inv = inv.add(pd.Series(held.astype(float), index=df.index).reindex(use), fill_value=0)
                    hr = hr.add(df["Close"].pct_change().reindex(use), fill_value=0)
                    den = den.add(pd.Series(1.0, index=use), fill_value=0)
                    n_trades[name] += len(t)
            rules[name] = ((num / den).fillna(0), (inv / den).fillna(0))
            hold = (hr / den).fillna(0)
    rules["MIX"] = tuple((rules["ETF-TREND"][i] + rules["X2501"][i]) / 2 for i in (0, 1))
    s = spy.pct_change().reindex(days).fillna(0)
    eras = {"all": (START, END), "2008-2009": (START, pd.Timestamp("2009-12-31", tz="UTC")), "2010-2023": (pd.Timestamp("2010-01-01", tz="UTC"), pd.Timestamp("2023-12-31", tz="UTC")),
            "2010 on": (pd.Timestamp("2010-01-01", tz="UTC"), END), "2024-2026": (pd.Timestamp("2024-01-01", tz="UTC"), END)}
    by = lambda r: {k: stats(r[a:b]) for k, (a, b) in eras.items()}
    res = {"SPY": by(s), "same ETFs, always held": by(hold)}
    out = {"id": PRE["id"], "built": str(pd.Timestamp.now(tz="UTC"))[:16], "window": PRE["window"], "trades": n_trades, "results": res, "rules": {}}
    for k, (r, i) in rules.items():
        x = by(r)
        ci = sharpe_diff(r.to_numpy(), s.to_numpy(), 0.975)
        out["rules"][k] = {"eras": x, "invested_pct": round(i.mean() * 100, 1), "sharpe_diff_ci": ci, "spy_same_exposure": stats(s * i.mean()),
                           "verdict": verdict(x["all"], x["2010 on"], res["SPY"]["all"], res["SPY"]["2010 on"], ci)}
    OUT.write_text(json.dumps(out, indent=1))
    L = ["# Account-level check: ETF rules against holding the S&P 500", "", f"Built {out['built']} UTC by `python -m research.account_level`; rules fixed first in "
         "`research/account_level.json`. Daily, 2008 to November 2026, after estimated Invest costs. Seen data: descriptive, not proof of an edge.", ""]
    for era in eras:
        L += [f"## {era}", "", "| Account | Growth a year | Volatility | Sharpe | Max drawdown | Worst year |", "|---|---|---|---|---|---|"]
        for k, v in list(res.items()) + [(k, v["eras"]) for k, v in out["rules"].items()]:
            z = v[era]
            L.append(f"| {k} | {z['growth_pct_yr']}% | {z['vol_pct']}% | {z['sharpe']} | {z['max_drawdown_pct']}% | {z['worst_year'][0]}: {z['worst_year'][1]}% |")
        L.append("")
    L += ["## Verdicts", ""]
    for k, v in out["rules"].items():
        z = v["spy_same_exposure"]
        L.append(f"- **{k}: {v['verdict']}**. Invested {v['invested_pct']}% on average. Sharpe minus SPY's, 97.5% interval: {v['sharpe_diff_ci'][0]} to {v['sharpe_diff_ci'][1]}. "
                 f"SPY at the same average exposure: {z['growth_pct_yr']}% a year, drawdown {z['max_drawdown_pct']}%.")
    L += ["", "Caveats: " + "; ".join(PRE["caveats"]) + "."]
    (ROOT / "ACCOUNT_LEVEL.md").write_text("\n".join(L) + "\n")
    print("\n".join(L))
    return out


if __name__ == "__main__":
    main()

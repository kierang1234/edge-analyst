"""Volatility-scaled sizing on the strategies that held up (pre-registered: research/sizing_vol.json, committed before this ran).

Same trades and R as research/portfolio.py; only the risk per signal changes. Writes research/results/2026-12-07-sizing/SIZING.md and
backtests/research/sizing_vol.json. Refuses a second run unless --force (one look). Descriptive: known trades, new sizing only.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from research.portfolio import load  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
OUT_JSON = ROOT / "backtests" / "research" / "sizing_vol.json"
OUT_MD = ROOT / "research" / "results" / "2026-12-07-sizing" / "SIZING.md"
PLAN = json.loads((ROOT / "research" / "sizing_vol.json").read_text())
RISK = 0.5
LO, HI = 0.5, 2.0
PRIMARY = PLAN["trades"]["primary_set"]
MONTHS = pd.period_range("1980-01", "2026-11", freq="M")


def vol_weights(t: pd.DataFrame, bars: dict) -> np.ndarray:
    """V1: clip(median vol20 over the 252 sessions before the signal bar / vol20 at the signal bar, 0.5, 2). Past bars only."""
    w = np.ones(len(t))
    cache = {}
    for k, (sym, st) in enumerate(zip(t["symbol"], t["signal_time"])):
        if sym not in cache:
            df = bars.get(sym)
            if df is None:
                cache[sym] = None
            else:
                r = np.log(df["Close"]).diff()
                v20 = r.rolling(20).std()
                ref = v20.shift(1).rolling(252, min_periods=252).median()
                idx = df.index.tz_localize(None).normalize() if df.index.tz is not None else df.index.normalize()
                cache[sym] = (idx, v20.to_numpy(), ref.to_numpy())
        c = cache[sym]
        if c is None:
            continue
        idx, v20, ref = c
        d = pd.Timestamp(st).tz_localize(None).normalize() if pd.Timestamp(st).tzinfo else pd.Timestamp(st).normalize()
        i = idx.searchsorted(d, side="right") - 1  # the signal bar (completed), never a later one
        if i < 0 or not np.isfinite(v20[i]) or not np.isfinite(ref[i]) or v20[i] <= 0:
            continue
        w[k] = float(np.clip(ref[i] / v20[i], LO, HI))
    return w


def monthly(t: pd.DataFrame, w: np.ndarray) -> tuple:
    """Per signal date: 0.5% x mean(weight x R) and mean weight; booked in the exit month. Returns (R-units series, weight series)."""
    d = pd.to_datetime(t["signal_time"], utc=True).dt.tz_localize(None).dt.normalize()
    x = t.assign(_d=d.values, _wr=w * t["net_r"].to_numpy(), _w=w)
    g = x.groupby("_d").agg(wr=("_wr", "mean"), w=("_w", "mean"), exit_time=("exit_time", "max")).reset_index()
    m = pd.to_datetime(g["exit_time"], utc=True).dt.tz_localize(None).dt.to_period("M")
    return g.groupby(m)["wr"].sum().reindex(MONTHS, fill_value=0.0), g.assign(_m=m)


def v2_weights(flat_m: pd.Series, sig: pd.DataFrame) -> pd.Series:
    """V2: per month, clip(expanding median of sd24 before it / sd24, 0.5, 2); 1.0 for the first 36 months of the set's history."""
    first = flat_m.ne(0).idxmax() if flat_m.ne(0).any() else MONTHS[0]
    sd24 = flat_m.rolling(24).std().shift(1)
    target = sd24.expanding().median().shift(1)
    w = (target / sd24).clip(LO, HI)
    start = MONTHS.get_loc(first) + 36
    w.iloc[:start] = 1.0
    return w.fillna(1.0)


def stats(m: pd.Series, avg_w: float) -> dict:
    pct = m * RISK
    eq = pct.cumsum()
    dd = float((eq.cummax() - eq).max())
    yrs = len(m) / 12
    py = float(pct.sum() / yrs)
    sh = float(m.mean() / m.std() * np.sqrt(12)) if m.std() > 0 else None
    return {"pct_per_year": round(py, 2), "max_drawdown_pct": round(dd, 1), "return_over_dd": round(py / dd, 3) if dd > 0 else None,
            "sharpe": round(sh, 3) if sh is not None else None, "avg_weight": round(avg_w, 3)}


def sharpe(a: np.ndarray) -> float:
    s = a.std()
    return float(a.mean() / s * np.sqrt(12)) if s > 0 else 0.0


def boot_diff(rule: pd.Series, flat: pd.Series, n=2000, block=12, seed=7, level=0.975) -> list:
    a, b = rule.to_numpy(), flat.to_numpy()
    L = len(a)
    rng = np.random.default_rng(seed)
    out = []
    for _ in range(n):
        starts = rng.integers(0, L - block + 1, size=int(np.ceil(L / block)))
        ix = np.concatenate([np.arange(s, s + block) for s in starts])[:L]
        out.append(sharpe(a[ix]) - sharpe(b[ix]))
    q = (1 - level) / 2
    return [round(float(np.quantile(out, q)), 3), round(float(np.quantile(out, 1 - q)), 3)]


def run_set(parts: dict, names: list, bars: dict) -> dict:
    t = pd.concat([parts[k].assign(_s=k) for k in names], ignore_index=True)
    flat_m, flat_w = pd.Series(0.0, index=MONTHS), []
    v1_m = pd.Series(0.0, index=MONTHS)
    v2_m = pd.Series(0.0, index=MONTHS)
    wsum = {"flat": [], "v1": [], "v2": []}
    for k in names:  # each strategy is sized per its own signal dates, then the strategies are added up (as portfolio.py)
        tk = t[t["_s"] == k].reset_index(drop=True)
        fm, _ = monthly(tk, np.ones(len(tk)))
        w1 = vol_weights(tk, bars)
        m1, g1 = monthly(tk, w1)
        mw2 = v2_weights(fm, None)
        sigm = pd.to_datetime(tk["signal_time"], utc=True).dt.tz_localize(None).dt.to_period("M")
        w2 = sigm.map(mw2).fillna(1.0).to_numpy()
        m2, g2 = monthly(tk, w2)
        flat_m += fm
        v1_m += m1
        v2_m += m2
        wsum["flat"].append(np.ones(len(g1)))
        wsum["v1"].append(g1["w"].to_numpy())
        wsum["v2"].append(g2["w"].to_numpy())
    avg = {k: float(np.concatenate(v).mean()) for k, v in wsum.items()}
    out = {}
    for era, (a, b) in {"all": ("1980-01", "2026-11"), **PLAN["eras"]}.items():
        out[era] = {"flat": stats(flat_m.loc[a:b], avg["flat"]), "V1_market_vol": stats(v1_m.loc[a:b], avg["v1"]),
                    "V2_portfolio_vol": stats(v2_m.loc[a:b], avg["v2"])}
    rec = PLAN["eras"]["recent"]
    out["recent_sharpe_diff_ci97_5"] = {"V1_market_vol": boot_diff(v1_m.loc[rec[0]:rec[1]], flat_m.loc[rec[0]:rec[1]]),
                                        "V2_portfolio_vol": boot_diff(v2_m.loc[rec[0]:rec[1]], flat_m.loc[rec[0]:rec[1]])}
    return out


def main():
    if OUT_JSON.exists() and "--force" not in sys.argv:
        sys.exit("sizing_vol already ran (one look); a changed rule is a new id")
    from quantscreen.data.store import BarStore
    parts = load()
    store = BarStore()
    syms = set(pd.concat(parts.values())["symbol"])
    bars = {}
    for s in syms:
        try:
            bars[s] = store.load(s, "1d").dropna(subset=["Close"])
        except Exception:
            pass
    res = {"primary": run_set(parts, PRIMARY, bars), "secondary_all_seven": run_set(parts, list(parts), bars),
           "missing_bars": sorted(syms - set(bars))}
    verdict = {}
    for rule in ("V1_market_vol", "V2_portfolio_vol"):
        p = res["primary"]
        both = all(p[e][rule]["sharpe"] > p[e]["flat"]["sharpe"] for e in ("early", "recent"))
        ci = p["recent_sharpe_diff_ci97_5"][rule]
        verdict[rule] = "helps" if both and ci[0] > 0 else "no help"
    res["verdict"] = verdict
    res["plan"] = PLAN["id"]
    OUT_JSON.write_text(json.dumps(res, indent=1))
    L = ["# Volatility-scaled sizing on the strategies that held up (descriptive)", "",
         "Pre-registered in `research/sizing_vol.json` (commit 6e3cf3c, before this ran). Same trades and R as PORTFOLIO.md (one-look "
         "replications on international indices; B3 on 8 index CFDs; Trading 212 costs). Only the risk per signal changes. The trades were "
         "seen before, so this is a sizing study, not new evidence for the strategies. The pre-registration lists both 95% and 97.5%: the "
         "decision uses the stricter 97.5% (two rules tried).", "",
         "- **Flat:** 0.5% per signal date.", "- **V1 market vol:** x clip(the market's usual 20-day volatility over the past year / its 20-day "
         "volatility now, 0.5, 2): bigger in calm markets, smaller in wild ones.", "- **V2 portfolio vol:** x clip(usual / the set's last-24-month "
         "volatility, 0.5, 2), per month.", ""]
    for setname, title in (("primary", "Steady three (B3 rotation, E20 dip-buy, N3 Turnaround Tuesday): decides"),
                           ("secondary_all_seven", "All seven (reported only)")):
        r = res[setname]
        L += [f"## {title}", "", "| Era | Sizing | %/yr | Max DD | Return / DD | Sharpe | Avg weight |", "|---|---|---|---|---|---|---|"]
        for era in ("all", "early", "recent"):
            for rule in ("flat", "V1_market_vol", "V2_portfolio_vol"):
                s = r[era][rule]
                L.append(f"| {era} | {rule} | {s['pct_per_year']:+.2f}% | {s['max_drawdown_pct']}% | {s['return_over_dd']} | {s['sharpe']} | {s['avg_weight']} |")
        L += ["", f"Sharpe difference vs flat, 2010-2026, 97.5% interval: V1 {r['recent_sharpe_diff_ci97_5']['V1_market_vol']}, "
                  f"V2 {r['recent_sharpe_diff_ci97_5']['V2_portfolio_vol']}", ""]
    L += ["## Verdict", "", f"- V1 market vol: **{verdict['V1_market_vol']}**", f"- V2 portfolio vol: **{verdict['V2_portfolio_vol']}**", "",
          "Eras: early 1980-2009, recent 2010-2026. Cash indices stand in for their CFDs. Today's index list. Paper only; any change to live "
          "sizing is the user's call. Never re-run (one look)."]
    if res["missing_bars"]:
        L.append(f"\nMarkets without daily bars (weight 1.0): {', '.join(res['missing_bars'])}")
    OUT_MD.parent.mkdir(parents=True, exist_ok=True)
    OUT_MD.write_text("\n".join(L) + "\n")
    print("\n".join(L))


if __name__ == "__main__":
    main()

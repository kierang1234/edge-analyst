"""research/bigmoney_filters.json: the big-money readings as filters on the strategies that held up. One look.
python -m research.bigmoney -> research/results/2026-11-29/BIGMONEY.md, backtests/research/bigmoney_tests.json"""
from __future__ import annotations

import json
import warnings
from pathlib import Path
from statistics import NormalDist

import numpy as np
import pandas as pd

warnings.filterwarnings("ignore")

from research.harness import data as D  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
RES = ROOT / "research" / "results" / "2026-11-29"
START = pd.Timestamp("2007-05-01", tz="UTC")


def readings() -> pd.DataFrame:
    c = lambda s: D.daily(s)["Close"].rename(s)
    df = pd.concat([c("^VIX"), c("^VIX3M"), c("HYG"), c("LQD"), c("UUP"), c("^TNX")], axis=1).sort_index().ffill()
    r = pd.DataFrame(index=df.index)
    r["contango"] = df["^VIX"] / df["^VIX3M"] < 1
    r["vix_calm"] = df["^VIX"] < 20
    cr = df["HYG"] / df["LQD"]
    r["credit_up"] = cr > cr.shift(20)
    r["dollar_down"] = df["UUP"] < df["UUP"].shift(20)
    r["yields_not_spiking"] = (df["^TNX"] - df["^TNX"].shift(20)) < 0.25
    r["big_money_agrees"] = r[["contango", "credit_up", "dollar_down", "yields_not_spiking"]].sum(axis=1) >= 3
    r = r.shift(1)  # the previous completed day: known before the signal day's decision
    r.index = r.index.tz_localize(None) if r.index.tz is not None else r.index
    return r


def records() -> dict:
    tr = lambda f: pd.read_csv(RES / "trades" / f)
    rep = pd.read_csv(RES / "replication_trades.csv.gz")
    out = {"E24_us": tr("e24_turn_of_month_indices_record.csv.gz"), "E20_us": tr("e20_dip_buy_indices_record.csv.gz"),
           "E22_us": tr("e22_weekly_pullback_indices_record.csv.gz"),
           "E24_intl": rep[(rep["strategy"] == "E24") & (rep["dataset"] == "international")],
           "TREND_intl": rep[(rep["strategy"] == "TREND") & (rep["dataset"] == "international")]}
    for k, t in out.items():
        t = t.copy()
        t["signal_time"] = pd.to_datetime(t["signal_time"], utc=True)
        out[k] = t[t["signal_time"] >= START]
    return out


def diff_ci(keep: pd.DataFrame, drop: pd.DataFrame, reps: int = 4000, seed: int = 5) -> tuple:
    """Bootstrap (resampling days) interval of mean(kept) - mean(dropped)."""
    rng = np.random.default_rng(seed)
    def by_day(t):
        g = t.groupby(t["signal_time"].dt.date)["net_r"].agg(["sum", "size"])
        return g["sum"].to_numpy(), g["size"].to_numpy()
    ks, kn = by_day(keep)
    ds, dn = by_day(drop)
    a = rng.integers(0, len(ks), (reps, len(ks)))
    b = rng.integers(0, len(ds), (reps, len(ds)))
    d = ks[a].sum(1) / kn[a].sum(1) - ds[b].sum(1) / dn[b].sum(1)
    return float(np.percentile(d, 2.5)), float(np.percentile(d, 97.5)), float(d.std())


def main():
    rd = readings()
    pre = json.loads((ROOT / "research" / "bigmoney_filters.json").read_text())
    n_tests = len(pre["readings"]) * len(pre["records"])
    z_bonf = NormalDist().inv_cdf(1 - 0.05 / n_tests / 2)
    res, rows = {}, []
    for rec, t in records().items():
        day = t["signal_time"].dt.tz_convert("America/New_York").dt.normalize().dt.tz_localize(None)
        base = float(t["net_r"].mean())
        for name in pre["readings"]:
            m = rd[name].reindex(day).fillna(False).astype(bool).to_numpy()
            keep, drop = t[m], t[~m]
            item = {"record": rec, "reading": name, "trades": int(len(t)), "base_avg_r": round(base, 4), "kept": int(len(keep)), "dropped": int(len(drop))}
            if len(keep) >= 30 and len(drop) >= 30:
                lo, hi, se = diff_ci(keep, drop)
                d = float(keep["net_r"].mean() - drop["net_r"].mean())
                item.update({"kept_avg_r": round(float(keep["net_r"].mean()), 4), "dropped_avg_r": round(float(drop["net_r"].mean()), 4),
                             "kept_win_pct": round(float((keep["net_r"] > 0).mean() * 100), 1), "diff_r": round(d, 4),
                             "ci95": [round(lo, 4), round(hi, 4)], "bonferroni_low": round(d - z_bonf * se, 4)})
                item["label"] = (f"tested: adds {d:+.3f}R" if lo > 0 else "tested: hurts" if hi < 0 else "context only (no measurable effect)")
            else:
                item["label"] = "context only (too few trades on one side)"
            res.setdefault(name, {})[rec] = item
            rows.append(item)
    summary = {}
    for name, d in res.items():
        adds = [r for r in d.values() if r["label"].startswith("tested: adds")]
        hurts = [r for r in d.values() if r["label"] == "tested: hurts"]
        summary[name] = ("tested: adds edge on " + ", ".join(r["record"] for r in adds)) if adds else \
                        ("tested: hurts on " + ", ".join(r["record"] for r in hurts)) if hurts else "context only (untested / no measurable effect)"
    out = {"built": str(pd.Timestamp.now(tz="UTC"))[:16], "prereg": "research/bigmoney_filters.json", "tests": n_tests, "summary": summary, "results": res}
    (ROOT / "backtests" / "research" / "bigmoney_tests.json").write_text(json.dumps(out, indent=1, default=str))
    f = lambda x: "–" if x is None else f"{x:+.3f}"
    L = ["# Big-money readings as filters (one look, research/bigmoney_filters.json)", "",
         "Each reading keeps or drops the trades of a strategy that held up. 'Adds' needs the kept trades to beat the dropped ones with a 95% "
         f"day-blocked interval above zero ({n_tests} tests: the Bonferroni lower bound is shown too). Long trades, 2007-05 on, after costs.", "",
         "| Reading | Record | Kept | Kept avg R | Dropped | Dropped avg R | Difference | 95% interval | Bonferroni low | Label |",
         "|---|---|---|---|---|---|---|---|---|---|"]
    for r in rows:
        ci = r.get("ci95") or [None, None]
        L.append(f"| {r['reading']} | {r['record']} | {r['kept']} | {f(r.get('kept_avg_r'))} | {r['dropped']} | {f(r.get('dropped_avg_r'))} | "
                 f"{f(r.get('diff_r'))} | {f(ci[0])} to {f(ci[1])} | {f(r.get('bonferroni_low'))} | {r['label']} |")
    L += ["", "## Summary", ""] + [f"- **{k}**: {v}" for k, v in summary.items()]
    (RES / "BIGMONEY.md").write_text("\n".join(L) + "\n")
    print("\n".join(L))


if __name__ == "__main__":
    main()

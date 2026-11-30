"""The strategies that held up on unseen data, combined: research/results/2026-11-30-new/PORTFOLIO.md, backtests/research/portfolio.json.

Trades come from the one-look replications on the 15 international indices (1979-2026) plus the index rotation on 8 index CFDs, all after
Trading 212 costs and financing. Each trade risks 0.5% of the account (Part A); profit and loss is booked on the exit day. No new rule is
fitted: this only adds up results already measured. Descriptive, not a new test.
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RES = ROOT / "research" / "results"
RISK = 0.5


def load() -> dict:
    a = pd.read_csv(RES / "2026-11-29" / "replication_trades.csv.gz")
    b = pd.read_csv(RES / "2026-11-30-new" / "replication_new_trades.csv.gz")
    c = pd.read_csv(RES / "2026-11-30-new" / "batch2_trades.csv.gz")
    intl = lambda t, s: t[(t["strategy"] == s) & (t["dataset"] == "international")]
    return {"Turn of the month (E24)": intl(a, "E24"), "Monthly index trend": intl(a, "TREND"), "Index dip-buy (E20)": intl(a, "E20"),
            "Halloween Nov-Apr (N4)": intl(b, "N4"), "Turnaround Tuesday (N3)": intl(b, "N3"),
            "Index momentum rotation (B3, top 3)": c[c["strategy"] == "B3_top3"],
            "52-week-high momentum (C2)": intl(pd.read_csv(RES / "2026-11-30-new" / "batch3_trades.csv.gz"), "C2_52w_high")}


def per_signal(t: pd.DataFrame) -> pd.DataFrame:
    """Realistic sizing: one 0.5% bet per signal date, split across the markets that signalled that day (their R averaged)."""
    d = pd.to_datetime(t["signal_time"], utc=True).dt.tz_localize(None).dt.normalize()
    g = t.assign(_d=d).groupby("_d").agg(net_r=("net_r", "mean"), exit_time=("exit_time", "max"))
    return g.reset_index()


def monthly(t: pd.DataFrame) -> pd.Series:
    t = per_signal(t)
    d = pd.to_datetime(t["exit_time"], utc=True).dt.tz_localize(None).dt.to_period("M")
    return t.groupby(d)["net_r"].sum()


def stats(m: pd.Series, n_trades: int) -> dict:
    eq = m.cumsum() * RISK
    dd = (eq.cummax() - eq).max()
    yrs = len(m) / 12
    return {"trades": n_trades, "months": int(len(m)), "r_per_year": round(float(m.sum() / yrs), 2), "pct_per_year_at_0_5": round(float(m.sum() * RISK / yrs), 2),
            "max_drawdown_pct": round(float(dd), 1), "losing_months_pct": round(float((m < 0).mean() * 100), 1),
            "sharpe_monthly_annualised": round(float(m.mean() / m.std() * np.sqrt(12)), 2) if m.std() > 0 else None}


def main():
    parts = load()
    months = pd.period_range("1980-01", "2026-11", freq="M")
    M = pd.DataFrame({k: monthly(t).reindex(months, fill_value=0.0) for k, t in parts.items()})
    out = {"strategies": {}, "eras": {}}
    for k, t in parts.items():
        out["strategies"][k] = stats(M[k], len(per_signal(t)))
    tot = M.sum(axis=1)
    out["combined"] = stats(tot, sum(len(per_signal(t)) for t in parts.values()))
    for name, a, b in (("1980-2009", "1980-01", "2009-12"), ("2010-2026", "2010-01", "2026-11")):
        sub = M.loc[a:b]
        out["eras"][name] = {"combined": stats(sub.sum(axis=1), 0), **{k: round(float(sub[k].sum() / (len(sub) / 12)), 2) for k in M}}
    corr = M.loc["2000-01":].corr().round(2)
    out["correlation_2000_on"] = corr.to_dict()
    (ROOT / "backtests" / "research" / "portfolio.json").write_text(json.dumps(out, indent=1, default=str))
    L = ["# The strategies that held up, combined (descriptive)", "",
         "Trades from the one-look replications on 15 international indices (1979-2026) and the index rotation on 8 index CFDs, after Trading 212 "
         "costs and financing. Sizing: 0.5% risk per SIGNAL, split across the markets signalling that day (so a 15-market turn of the month risks "
         "0.5% in total, not 7.5%); P&L on the exit day. Nothing is fitted here. Markets are cash indices standing in for their CFDs.", "",
         "| Strategy | Signals | R a year | % a year at 0.5% risk | Max drawdown | Losing months | Sharpe |", "|---|---|---|---|---|---|---|"]
    for k, s in {**out["strategies"], "**All combined**": out["combined"]}.items():
        L.append(f"| {k} | {s['trades']} | {s['r_per_year']:+.2f} | {s['pct_per_year_at_0_5']:+.2f}% | {s['max_drawdown_pct']}% | {s['losing_months_pct']}% | {s['sharpe_monthly_annualised']} |")
    L += ["", "## By era (R a year)", "", "| Strategy | 1980-2009 | 2010-2026 |", "|---|---|---|"]
    for k in M:
        L.append(f"| {k} | {out['eras']['1980-2009'][k]:+.2f} | {out['eras']['2010-2026'][k]:+.2f} |")
    e1, e2 = out["eras"]["1980-2009"]["combined"], out["eras"]["2010-2026"]["combined"]
    L.append(f"| **Combined** | {e1['r_per_year']:+.2f} ({e1['pct_per_year_at_0_5']:+.2f}%/yr, max DD {e1['max_drawdown_pct']}%) | "
             f"{e2['r_per_year']:+.2f} ({e2['pct_per_year_at_0_5']:+.2f}%/yr, max DD {e2['max_drawdown_pct']}%) |")
    L += ["", "## Monthly correlation (2000 on)", "", "```\n" + corr.to_string() + "\n```"]
    (RES / "2026-11-30-new" / "PORTFOLIO.md").write_text("\n".join(L) + "\n")
    print("\n".join(L[:20])); print(corr.to_string())


if __name__ == "__main__":
    main()

"""Does X2501 (breakout long hold) add to the strategies that held up? Descriptive, nothing fitted.

    .venv/bin/python -m research.portfolio_x2501  -> research/results/2026-12-06-x2501/PORTFOLIO_X2501.md, backtests/research/portfolio_x2501.json
Same markets and sizing as research/portfolio.py (15 international indices, 0.5% risk per signal split across the markets signalling that
day, P&L on the exit day). X2501's trades are the frozen rule (variant base, shares cost) re-simulated on those indices to 2026-11-20:
the same trades its one-look replication scored, re-used here only to add up, not as a new test."""
from __future__ import annotations

import json
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import pandas as pd

from research import portfolio as P
from research.replicate_x2501 import PLAN, _one, spec

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "backtests" / "research" / "portfolio_x2501.json"
MD = ROOT / "research" / "results" / "2026-12-06-x2501" / "PORTFOLIO_X2501.md"
STEADY = ["Index momentum rotation (B3, top 3)", "Index dip-buy (E20)", "Turnaround Tuesday (N3)"]


def x2501_trades() -> pd.DataFrame:
    from quantscreen.book import walkforward as W
    sp = spec("intl_indices")
    end = pd.Timestamp("2026-11-21", tz="UTC")
    with ProcessPoolExecutor(8, initializer=W._init, initargs=(end.isoformat(),)) as ex:
        t = pd.DataFrame([r for rs in ex.map(_one, [(sp, "intl_indices", s) for s in PLAN["families"]["intl_indices"]["markets"]]) for r in rs])
    return t[(t["variant"] == "base") & (pd.to_datetime(t["exit_time"], utc=True) < end)]


def main():
    parts = P.load()
    parts["Breakout long hold (X2501)"] = x2501_trades()
    months = pd.period_range("1980-01", "2026-11", freq="M")
    M = pd.DataFrame({k: P.monthly(t).reindex(months, fill_value=0.0) for k, t in parts.items()})
    others = [k for k in M if k != "Breakout long hold (X2501)"]
    sets = {"All held-up strategies without X2501": others, "All held-up strategies with X2501": list(M),
            "Steady three (B3, E20, N3)": STEADY, "Steady three + X2501": STEADY + ["Breakout long hold (X2501)"],
            "X2501 alone": ["Breakout long hold (X2501)"]}
    out = {"sets": {}, "eras": {}}
    for name, cols in sets.items():
        out["sets"][name] = P.stats(M[cols].sum(axis=1), sum(len(P.per_signal(parts[c])) for c in cols))
        for era, a, b in (("1980-2009", "1980-01", "2009-12"), ("2010-2026", "2010-01", "2026-11")):
            out["eras"].setdefault(era, {})[name] = P.stats(M.loc[a:b, cols].sum(axis=1), 0)
    corr = M.loc["2000-01":].corr()["Breakout long hold (X2501)"].drop("Breakout long hold (X2501)").round(2)
    out["x2501_correlation_2000_on"] = corr.to_dict()
    OUT.write_text(json.dumps(out, indent=1, default=str))
    L = ["# Does the breakout long hold (X2501) add to the strategies that held up? (descriptive)", "",
         "15 international indices, 0.5% risk per signal split across the markets signalling that day, P&L on the exit day, after costs "
         "(X2501 at Invest share cost 0.31%; the others at Trading 212 CFD costs and financing, as in PORTFOLIO.md). Nothing fitted.", "",
         "| Set | %/yr at 0.5% risk | Max drawdown | Losing months | Sharpe | 1980-2009 %/yr (DD) | 2010-2026 %/yr (DD) |", "|---|---|---|---|---|---|---|"]
    for name, s in out["sets"].items():
        e1, e2 = out["eras"]["1980-2009"][name], out["eras"]["2010-2026"][name]
        L.append(f"| {name} | {s['pct_per_year_at_0_5']:+.2f}% | {s['max_drawdown_pct']}% | {s['losing_months_pct']}% | {s['sharpe_monthly_annualised']} | "
                 f"{e1['pct_per_year_at_0_5']:+.2f}% ({e1['max_drawdown_pct']}%) | {e2['pct_per_year_at_0_5']:+.2f}% ({e2['max_drawdown_pct']}%) |")
    L += ["", "X2501's monthly correlation with each (2000 on): " + ", ".join(f"{k} {v:+.2f}" for k, v in corr.items()), "",
          "A drawdown is the largest fall from a high in % of the account at 0.5% risk per signal. Past results, not a forecast."]
    MD.write_text("\n".join(L) + "\n")
    print("\n".join(L))


if __name__ == "__main__":
    main()

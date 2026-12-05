"""Registry amendment 8, batch 4: D1 pre-holiday on the 15 international indices, each with its own holiday calendar. One look.
python -m research.batch4 -> research/results/2026-12-05-batch4/BATCH4.md, backtests/research/batch4.json"""
from __future__ import annotations

import json
import warnings
from pathlib import Path

import numpy as np
import pandas as pd

warnings.filterwarnings("ignore")

from research import replicate as R  # noqa: E402
from research.batch2 import finish, holidays  # noqa: E402
from research.harness import data as D  # noqa: E402
from research.harness import sim as S  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "research" / "results" / "2026-12-05-batch4"
MAX_GAPS = 25  # missing weekdays in a calendar year above this = a data gap, not holidays


def own_holidays(idx: pd.DatetimeIndex) -> set:
    h = pd.Series(sorted(holidays(idx)), dtype="datetime64[ns]")
    if h.empty:
        return set()
    per = h.groupby(h.dt.year).transform("size")
    return set(h[per <= MAX_GAPS])


def gap_years(idx: pd.DatetimeIndex) -> list:
    h = pd.Series(sorted(holidays(idx)), dtype="datetime64[ns]")
    per = h.groupby(h.dt.year).size()
    return [int(y) for y in per[per > MAX_GAPS].index]


def pre_holiday_own(sym: str) -> pd.DataFrame:
    """B1 '2d' unchanged (research.batch2.pre_holiday), with the market's own holidays; data-gap years skipped."""
    df = D.daily(sym)
    if df.empty:
        return pd.DataFrame()
    idx = df.index.tz_localize(None) if df.index.tz is not None else df.index
    hol, skip = own_holidays(idx), set(gap_years(idx))
    a = df["atr"].to_numpy(float)
    orders = []
    for k in range(2, len(df) - 1):
        nxt = pd.bdate_range(idx[k] + pd.Timedelta(days=1), periods=1)[0]
        if nxt in hol and idx[k].year not in skip and np.isfinite(a[k]):
            j = k - 1
            orders.append({"i": j - 1, "side": 1, "type": "at", "at": j, "stop_dist": 3 * a[j - 1], "targets": [], "exit_close_at": k})
    return finish(S.run(df, orders, sym, atr_col="atr"), "D1_pre_holiday_own", sym)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    parts = [pre_holiday_own(s) for s in R.INTL]
    t = pd.concat([p for p in parts if len(p)], ignore_index=True)
    yr = pd.to_datetime(t["signal_time"], utc=True).dt.year
    res = {"all years": R.verdict(t), "before 2010": R.verdict(t[yr < 2010]), "2010 on": R.verdict(t[yr >= 2010]),
           "as shares (no financing)": R.verdict(t.assign(net_r=t["net_r_shares"]))}
    res["gross (before costs)"] = {"avg_r": round(float(t["gross_r"].mean()), 4), "trades": int(len(t))}
    gaps = {s: gap_years(D.daily(s).index.tz_localize(None)) for s in R.INTL}
    t.drop(columns=[c for c in t.columns if c.endswith("_i")], errors="ignore").to_csv(OUT / "batch4_trades.csv.gz", index=False)
    (ROOT / "backtests" / "research" / "batch4.json").write_text(json.dumps(
        {"built": str(pd.Timestamp.now(tz="UTC"))[:16], "registry": "amendment 8", "strategy": "D1_pre_holiday_own",
         "results": res, "gap_years_skipped": {k: v for k, v in gaps.items() if v}}, indent=1, default=str))
    L = ["# Batch 4 (registry amendment 8): B1 pre-holiday on 15 international indices, own calendars, one look", "",
         "| Data | Trades | Won | Avg R | At 1.5x costs | 95% interval (day-clustered) | Markets positive | Verdict |", "|---|---|---|---|---|---|---|---|"]
    for ds, x in res.items():
        if "verdict" not in x:
            continue
        st = "–" if x["avg_r_stress"] is None else f"{x['avg_r_stress']:+.3f}"
        mp = "–" if x["markets_positive"] is None else f"{x['markets_positive']:.0%}"
        L.append(f"| {ds} | {x['trades']} | {x['win_pct']}% | {x['avg_r']:+.3f} | {st} | {x['ci95'][0]} to {x['ci95'][1]} | {mp} | **{x['verdict']}** |")
    L += ["", f"Before costs: {res['gross (before costs)']['avg_r']:+.3f}R a trade.", "", "## By market (all years)", ""]
    L += [f"- {m}: {v['trades']} trades, {v['avg_r']:+.3f}R" for m, v in res["all years"]["by_market"].items()]
    (OUT / "BATCH4.md").write_text("\n".join(L) + "\n")
    print("\n".join(L))


if __name__ == "__main__":
    main()

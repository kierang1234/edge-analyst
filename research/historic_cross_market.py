"""Historic cross-market study (pre-registered in research/historic_cross_market.json before it was run).

Every pre-registered setup, unchanged, on history no setup here was run on: index bars from before QQQ existed, other US indices
and index ETFs, and the non-Nasdaq stocks of the frozen large-US list. Never reads a holdout window (load_dev for everything after
QQQ's first bar). Evidence only: it cannot approve a setup or switch on trade calls.

Run from the repo root: .venv/bin/python research/historic_cross_market.py
Writes backtests/historic/cross_market.json and HISTORIC.md."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from quantscreen.altdata.store import AltStore  # noqa: E402
from quantscreen.bt.baselines import percentile, random_entries  # noqa: E402
from quantscreen.bt.events import event_dates, event_trades  # noqa: E402
from quantscreen.bt.registry import config_hash  # noqa: E402
from quantscreen.bt.run import load_config, universe  # noqa: E402
from quantscreen.bt.split import holdout_start, load_dev  # noqa: E402
from quantscreen.bt.validate import trades_for  # noqa: E402
from quantscreen.data.store import BarStore  # noqa: E402

PREREG = ROOT / "research" / "historic_cross_market.json"
OUT = ROOT / "backtests" / "historic" / "cross_market.json"
MD = ROOT / "HISTORIC.md"
QQQ_FIRST = pd.Timestamp("1999-03-10", tz="UTC")
VOL_FROM = pd.Timestamp("1950-01-03", tz="UTC")
WARM = pd.Timedelta(days=450)
PATHS = {"daily_pullback_uptrend": "setups/daily_pullback_uptrend.json", "tight_base_breakout": "setups/tight_base_breakout.json",
         "orb_1h": "setups/orb_1h.json", "failed_breakout_1h": "setups/failed_breakout_1h.json",
         "stochrsi_vol_1h": "setups/stochrsi_vol_1h.json", "vwap_pullback_1h": "setups/vwap_pullback_1h.json"}


def cfg_for(setup: str, want: str) -> dict:
    p = ROOT / PATHS.get(setup, f"setups/events/{setup}.json")
    cfg = load_config(p)
    got = config_hash(cfg)
    if got != want:
        raise SystemExit(f"{p} changed after the study was registered ({got} != {want})")
    return cfg


def day_blocked_ci(t: pd.DataFrame, reps: int = 5000, seed: int = 11) -> tuple:
    """95% interval for the mean net R, resampling signal days (trades on the same day move together)."""
    d = pd.to_datetime(t["signal_time"], utc=True).dt.strftime("%Y-%m-%d")
    g = t.groupby(d)["net_r_shares"].agg(["sum", "count"])
    if len(g) < 2:
        return (None, None)
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, len(g), size=(reps, len(g)))
    s, c = g["sum"].to_numpy()[idx].sum(1), g["count"].to_numpy()[idx].sum(1)
    m = s / c
    return float(np.quantile(m, 0.025)), float(np.quantile(m, 0.975))


def reading(n, mean, lo, pctl, rule) -> str:
    if mean is None:
        return "no trades"
    if mean <= 0:
        return "against"
    if n >= 100 and lo is not None and lo > 0 and pctl is not None and pctl > 90:
        return "supports"
    return "unclear"


def summarise(cfg, t, data, cell, reps):
    t = t[~t["exit_reason"].astype(str).str.contains("end_of_data")] if len(t) else t
    row = {"cell": cell, "setup": cfg["id"], "timeframe": cfg["timeframe"], "markets": len(data), "trades": int(len(t))}
    if t.empty:
        return {**row, "net_mean": None, "reading": "no trades"}
    r = t["net_r_shares"].to_numpy(float)
    lo, hi = day_blocked_ci(t)
    rnd = random_entries(data, cfg, t, reps)
    pctl = percentile(r.mean(), rnd.get("net_shares_dist", [])) if rnd.get("reps") else None
    st = pd.to_datetime(t["signal_time"], utc=True)
    row.update({"from": str(st.min().date()), "to": str(st.max().date()), "net_mean": round(float(r.mean()), 4),
                "gross_mean": round(float(t["gross_r"].mean()), 4), "ci95": [round(lo, 4), round(hi, 4)] if lo is not None else None,
                "won_pct": round(float((r > 0).mean() * 100), 1), "random_net_mean": rnd.get("net_shares_mean"),
                "pctl_vs_random": pctl,
                "by_market": {s: [int(len(g)), round(float(g["net_r_shares"].mean()), 4)] for s, g in t.groupby("symbol")}
                if len(data) <= 12 else None})
    row["reading"] = reading(len(r), r.mean(), lo, pctl, None)
    return row


def clean(df: pd.DataFrame) -> pd.DataFrame:
    """Amendment 1: drop bars with no price range (back-filled or close-only history); stops can't be simulated on them."""
    return df[df["High"] > df["Low"]] if len(df) else df


def daily_data(markets, store, start, end):
    out = {}
    for s in markets:
        df = clean(store.load(s, "1d", start=start - WARM if start > VOL_FROM else start, end=end))
        if end >= holdout_start("1d", store):
            raise SystemExit("the daily holdout is never read")
        if len(df) > 260:
            out[s] = df
    return out


def main():
    pr = json.loads(PREREG.read_text())
    store, alt = BarStore(), AltStore()
    cut1d = holdout_start("1d", store)
    rows = []
    cells = {c["id"]: c for c in pr["cells"]}
    log = lambda *a: print(*a, flush=True)  # noqa: E731

    # 1. index history before QQQ existed
    c = cells["pre_qqq_indices"]
    data = daily_data(c["markets"], store, VOL_FROM, QQQ_FIRST - pd.Timedelta(seconds=1))
    for sid, h in pr["setups"]["daily"].items():
        cfg = cfg_for(sid, h)
        rows.append(summarise(cfg, trades_for(cfg, data, since=VOL_FROM), data, c["id"], 200))
        log(rows[-1]["cell"], sid, rows[-1]["trades"], rows[-1]["net_mean"], rows[-1]["reading"])

    # 2. the development years on non-Nasdaq indices
    c = cells["same_years_indices"]
    data = {s: clean(load_dev(s, "1d", store)) for s in c["markets"]}
    data = {s: df[df.index >= QQQ_FIRST - WARM] for s, df in data.items() if len(df) > 260}
    for sid, h in pr["setups"]["daily"].items():
        cfg = cfg_for(sid, h)
        rows.append(summarise(cfg, trades_for(cfg, data, since=QQQ_FIRST), data, c["id"], 200))
        log(rows[-1]["cell"], sid, rows[-1]["trades"], rows[-1]["net_mean"], rows[-1]["reading"])

    # 3. hourly index ETFs, development part only
    c = cells["hourly_index_etfs"]
    data = {}
    for s in c["markets"]:
        df = clean(load_dev(s, "1h", store))
        df = df[df["Session"] == "regular"]
        if len(df) > 60:
            data[s] = df
    for sid, h in pr["setups"]["hourly"].items():
        cfg = cfg_for(sid, h)
        rows.append(summarise(cfg, trades_for(cfg, data), data, c["id"], 200))
        log(rows[-1]["cell"], sid, rows[-1]["trades"], rows[-1]["net_mean"], rows[-1]["reading"])

    # 4. non-Nasdaq stocks of the frozen list, development years
    c = cells["non_nasdaq_stocks"]
    ndq = set(universe("nasdaq100_current"))
    names = [s for s in universe("us_large_frozen") if s not in ndq]
    data = {}
    for s in names:
        df = clean(load_dev(s, "1d", store))
        if len(df) > 260:
            data[s] = df
    assert all(df.index[-1] < cut1d for df in data.values())
    log("non-Nasdaq stocks with development bars:", len(data), "of", len(names))
    for sid, h in pr["setups"]["daily"].items():
        cfg = cfg_for(sid, h)
        rows.append(summarise(cfg, trades_for(cfg, data), data, c["id"], 50))
        log(rows[-1]["cell"], sid, rows[-1]["trades"], rows[-1]["net_mean"], rows[-1]["reading"])
    for sid, h in pr["setups"]["events"].items():
        cfg = cfg_for(sid, h)
        ev = event_dates(cfg, alt)
        t = event_trades(cfg, data, ev)
        span = data
        if len(t):  # random entries over the same years as the events
            first = pd.to_datetime(t["signal_time"], utc=True).min() - pd.Timedelta(days=60)
            span = {s: df[df.index >= first] for s, df in data.items() if (df.index >= first).sum() > 60}
        rows.append(summarise(cfg, t, span, c["id"], 50))
        log(rows[-1]["cell"], sid, rows[-1]["trades"], rows[-1]["net_mean"], rows[-1]["reading"])

    OUT.parent.mkdir(parents=True, exist_ok=True)
    out = {"prereg": str(PREREG.relative_to(ROOT)), "run_at": str(pd.Timestamp.now(tz="UTC"))[:16], "rows": rows,
           "sample": "development data only; no holdout window read", "costs": "shares profile, data/costs.csv estimates (confirmed=false)"}
    OUT.write_text(json.dumps(out, indent=1, default=str))
    MD.write_text(render(out, pr))
    log("wrote", OUT.relative_to(ROOT), "and", MD.name)


def _f(x, nd=3):
    return "–" if x is None else f"{x:+.{nd}f}R"


def render(out, pr) -> str:
    cells = {c["id"]: c for c in pr["cells"]}
    L = ["# Historic cross-market study", "",
         f"Pre-registered in `{out['prereg']}` before it was run; run {out['run_at']} UTC. Every setup unchanged (pinned by hash).",
         "Development data only: no holdout window was read. Bars with no price range are dropped (amendment 1 in the plan). Costs: shares profile, estimates (`data/costs.csv`, confirmed=false).",
         "**Evidence only.** This cannot approve a setup or turn on trade calls; a setup it supports still needs its forward test.",
         "Reading: *supports* = 100+ trades, day-blocked 95% interval above 0 and better than 90% of random entries; *against* = net mean at or below 0; otherwise *unclear*.",
         ""]
    for cid, c in cells.items():
        L += [f"## {cid}", "", f"{c['period']}. {c['note']}", "",
              "| Setup | tf | Markets | Trades | Dates | Net a trade | 95% interval | Won | Random entries | Percentile vs random | Reading |",
              "|---|---|---|---|---|---|---|---|---|---|---|"]
        for r in [r for r in out["rows"] if r["cell"] == cid]:
            ci = r.get("ci95")
            L.append(f"| {r['setup']} | {r['timeframe']} | {r['markets']} | {r['trades']} | {r.get('from', '–')} to {r.get('to', '–')} | "
                     f"{_f(r.get('net_mean'))} | {'–' if not ci else f'{ci[0]:+.3f} to {ci[1]:+.3f}'} | "
                     f"{'–' if r.get('won_pct') is None else str(r['won_pct']) + '%'} | {_f(r.get('random_net_mean'))} | "
                     f"{'–' if r.get('pctl_vs_random') is None else round(r['pctl_vs_random'], 1)} | **{r['reading']}** |")
        L.append("")
    L += ["Caveats: the indices move together, so pooled index trades are not independent. The stock cell uses today's members "
          "(survivorship bias flatters it) in the design years. Won % counts trades with net R above 0 and is not a probability for "
          "any future trade."]
    return "\n".join(L) + "\n"


if __name__ == "__main__":
    main()

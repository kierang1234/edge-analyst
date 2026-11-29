"""python -m research.run_all [--only E20,E24] [--out research/results/YYYY-MM-DD]

Backtests every registered plug-in in research/strategies under research/validation_v3.json and writes
leaderboard.csv, one <id>_<group>.md per cell, trades/<id>_<group>.csv.gz (every variant), results.json.
"""
from __future__ import annotations

import argparse
import importlib
import json
import pkgutil
import time
import warnings
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd

warnings.filterwarnings("ignore")

from research.harness import data as D  # noqa: E402
from research.harness import protocol as P  # noqa: E402
from research.harness import sim as S  # noqa: E402
from research.harness import costs as C  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]


def plugins(only=None) -> list:
    import research.strategies as pkg
    out = []
    for m in sorted(pkgutil.iter_modules(pkg.__path__), key=lambda x: x.name):
        if not m.name.startswith("e"):
            continue
        mod = importlib.import_module(f"research.strategies.{m.name}")
        if only and mod.META["id"] not in only:
            continue
        out.append(mod)
    return out


def frame(meta: dict, symbol: str) -> pd.DataFrame:
    tf = meta["tf"]
    if tf == "1d":
        return D.daily(symbol)
    if tf == "4h":
        return D.four_hour(symbol)
    if tf == "1h_yahoo":
        return D.intraday(symbol, "1h", "yahoo", False)
    return D.intraday(symbol, tf, "alpaca")


def _sim_variant(mod, df, symbol, v, delay, flip=False):
    if hasattr(mod, "simulate"):
        return mod.simulate(df, v, symbol, delay=delay, flip=flip)
    sigs = mod.signals(df, v, symbol)
    orders = []
    for sg in sigs:
        st = mod.stops_targets(df, sg, v)
        if st is None:
            continue
        ex = mod.exits(df, sg, v)
        if ex is None:
            continue
        orders.append({**sg, **st, **ex})
    atr_col = "atr" if mod.META["tf"] == "1d" else "atr_bar"
    return S.run(df, orders, symbol, delay=delay, flip=flip, atr_col=atr_col)


def cell(job) -> tuple:
    mid, group = job
    mod = importlib.import_module(f"research.strategies.{mid}")
    meta = mod.META
    delay = meta.get("delay", 0 if meta["tf"] == "1d" else 1)
    rows = []
    for symbol in D.members(group):
        try:
            df = frame(meta, symbol)
        except Exception as e:  # noqa: BLE001
            print(f"{meta['id']} {symbol}: {type(e).__name__} {e}")
            continue
        if df is None or len(df) < 300:
            continue
        for v in mod.grid():
            base = _sim_variant(mod, df, symbol, v, delay)
            if not base:
                continue
            t = pd.DataFrame(base)
            if "rvol" in df and "signal_i" in t:
                t["rvol"] = df["rvol"].to_numpy(float)[t["signal_i"].to_numpy(int)]
            if delay:
                pf = pd.DataFrame(_sim_variant(mod, df, symbol, v, 0))
                pf = S.add_costs(pf) if not pf.empty else pf
            fl = pd.DataFrame(_sim_variant(mod, df, symbol, v, delay, flip=True))
            t = S.add_costs(t)
            t = S.add_costs(t, 1.5, 1.5, "net_r_stress")
            t["variant"] = v["id"]
            t["flipped_net_r"] = float(S.add_costs(fl)["net_r"].sum()) if not fl.empty else np.nan
            t["flipped_n"] = len(fl)
            if delay:
                t["perfect_sum"], t["perfect_n"] = float(pf["net_r"].sum()) if not pf.empty else np.nan, len(pf)
            rows.append(t)
    if not rows:
        return mid, group, pd.DataFrame()
    t = pd.concat(rows, ignore_index=True)
    for k in ("signal_time", "fill_time", "exit_time"):
        t[k] = pd.to_datetime(t[k], utc=True)
    t = t[t["exit_reason"] != "end_of_data"]
    return mid, group, t


def regime(t: pd.DataFrame) -> pd.Series:
    ctx = D.context()
    d = t["signal_time"].dt.tz_convert("America/New_York").dt.normalize().dt.tz_localize(None)
    c = ctx.reindex(pd.DatetimeIndex(d).tz_localize("UTC")) if ctx.index.tz is not None else ctx.reindex(d)
    up = np.where(c["qqq_up"].to_numpy() == 1, "QQQ>200d", np.where(c["qqq_up"].to_numpy() == 0, "QQQ<200d", "?"))
    vx = np.where(c["vix"].to_numpy() < 20, "VIX<20", np.where(c["vix"].to_numpy() >= 20, "VIX>=20", "?"))
    return pd.Series([f"{a} {b}" for a, b in zip(up, vx)], index=t.index)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--only")
    ap.add_argument("--out")
    ap.add_argument("--workers", type=int, default=6)
    a = ap.parse_args(argv)
    only = set(a.only.split(",")) if a.only else None
    mods = plugins(only)
    out = Path(a.out or ROOT / "research" / "results" / pd.Timestamp.now().strftime("%Y-%m-%d"))
    (out / "trades").mkdir(parents=True, exist_ok=True)
    jobs = [(m.__name__.split(".")[-1], g) for m in mods for g in m.META["groups"]]
    t0 = time.time()
    res = {}
    with ProcessPoolExecutor(a.workers) as ex:
        for mid, group, t in ex.map(cell, jobs):
            res[(mid, group)] = t
            print(f"  {mid} {group}: {len(t)} trades over all variants ({time.time() - t0:.0f}s)", flush=True)
            if not t.empty:
                t.drop(columns=[c for c in t.columns if c.endswith("_i")]).to_csv(out / "trades" / f"{mid}_{group}.csv.gz", index=False)
    summarise(mods, res, out)


def trial_srs(res: dict) -> list:
    srs = []
    for t in res.values():
        if t.empty:
            continue
        for _, g in t.groupby("variant"):
            r = P.monthly(g)
            if len(r) >= 24 and r.std(ddof=1) > 0:
                srs.append(r.mean() / r.std(ddof=1))
    return srs


def summarise(mods, res: dict, out: Path, extra_trials: int = 0) -> list:
    from research.harness import filters as F
    by_id = {m.__name__.split(".")[-1]: m for m in mods}
    every = plugins(None)  # every registered trial counts, not only this run's
    n_trials = sum(len(m.grid()) * len(m.META["groups"]) for m in every) + F.TESTS_PER_CELL * sum(len(m.META["groups"]) for m in every) + extra_trials
    srs = trial_srs(res)
    sr_var = float(np.var(srs, ddof=1)) if len(srs) > 2 else 0.0
    board, cells = [], {}
    for (mid, group), t in res.items():
        mod = by_id[mid]
        meta = mod.META
        kind = meta.get("folds", "daily" if meta["tf"] == "1d" else "intraday")
        emb = P.V3["walk_forward"]["daily" if kind == "daily" else "intraday_15m_1h_4h"]["embargo_days"]
        if t.empty:
            rec, picks = t, []
        else:
            fl = P.folds(kind, t["signal_time"].min(), t["exit_time"].max() + pd.Timedelta(days=1))
            rec, picks = P.walk(t, fl, emb)
        st = P.stats(rec)
        frames = {}
        extra = {"trials": n_trials}
        if not rec.empty:
            r = rec["net_r"].to_numpy(float)
            extra["dsr"] = P.deflated_sharpe(P.monthly(rec), n_trials)
            extra["dsr_strict"] = P.deflated_sharpe(P.monthly(rec), n_trials, sr_var)
            from statistics import NormalDist
            conf = 1 - 0.05 / n_trials
            days = rec["signal_time"].dt.tz_convert("America/New_York").dt.date.to_numpy()
            lo95, hi95 = P.day_ci(r, days)
            if lo95 is not None:  # normal quantile on the day-blocked bootstrap SE (the bootstrap can't reach 1 - 0.05/N directly)
                se = (hi95 - lo95) / (2 * 1.96)
                z = NormalDist().inv_cdf(1 - (1 - conf) / 2)
                st["ci_bonferroni"] = [round(float(r.mean() - z * se), 4), round(float(r.mean() + z * se), 4)]
            for s in rec["symbol"].unique():
                try:
                    frames[s] = frame(meta, s)
                except Exception:  # noqa: BLE001
                    pass
            extra["random"] = P.random_baseline(rec, frames)
            extra["buy_hold"] = {k: (bool(x) if isinstance(x, (bool, np.bool_)) else float(x)) for k, x in P.buy_hold(rec, frames).items()}
            # flipped: the same walk-forward picks, signals reversed (mean over the picked variants' flipped trades)
            fv = t.drop_duplicates(["variant", "symbol"])[["variant", "symbol", "flipped_net_r", "flipped_n"]]
            pv = rec.groupby("variant").size()
            fsum = fv[fv["variant"].isin(pv.index)].groupby("variant")[["flipped_net_r", "flipped_n"]].sum()
            extra["flipped_avg_r"] = float(fsum["flipped_net_r"].sum() / fsum["flipped_n"].sum()) if fsum["flipped_n"].sum() else None
            if "perfect_sum" in t:
                pp = t.drop_duplicates(["variant", "symbol"])
                pp = pp[pp["variant"].isin(pv.index)]
                st["avg_r_perfect_fill"] = round(float(pp["perfect_sum"].sum() / max(pp["perfect_n"].sum(), 1)), 4)
            extra["avg_r_stress_fin"] = st.get("avg_r_stress")
            rec = rec.assign(year=rec["signal_time"].dt.year, regime=regime(rec),
                             hour_et=rec["signal_time"].dt.tz_convert("America/New_York").dt.hour)
        long_hold = meta.get("max_days", 0) > 5
        status, why = P.judge(st, extra, long_hold)
        tag = P.hold_tag(rec, meta.get("max_days", 0))
        now = pd.Timestamp.now(tz="UTC")
        cp = P.current_pick(t, now, emb) if not t.empty else None
        filt = F.apply_all(rec, meta, group) if len(rec) >= 30 else {}
        c = {"id": meta["id"], "name": meta["name"], "brief": meta.get("brief"), "tier": meta.get("tier"), "group": group,
             "markets": D.members(group), "tf": meta["tf"], "hold_tag": tag, "status": status, "why_not": why, "record": st,
             "dsr": None if extra.get("dsr") is None else round(extra["dsr"], 4), "trials": n_trials,
             "dsr_strict": None if extra.get("dsr_strict") is None else round(extra["dsr_strict"], 4),
             "random": extra.get("random"), "buy_hold": extra.get("buy_hold"),
             "flipped_avg_r": None if extra.get("flipped_avg_r") is None else round(extra["flipped_avg_r"], 4),
             "picks": picks, "current_pick": cp, "variants": [v["id"] for v in mod.grid()],
             "by_market": P.breakdown(rec, "symbol"), "by_year": P.breakdown(rec, "year") if not rec.empty else {},
             "by_regime": P.breakdown(rec, "regime") if not rec.empty else {}, "by_hour": P.breakdown(rec, "hour_et") if not rec.empty else {},
             "plateau": plateau(t, mod), "filters": filt, "costs": {s: C.describe(s) for s in D.members(group)[:40]},
             "data_label": meta.get("data_label", "delayed data" if meta["tf"] != "1d" else "end-of-day data"),
             "caveat": meta.get("caveat", "")}
        cells[f"{mid}_{group}"] = c
        if not rec.empty:
            rec.drop(columns=[x for x in rec.columns if x.endswith("_i")]).to_csv(out / "trades" / f"{mid}_{group}_record.csv.gz", index=False)
        board.append({"id": meta["id"], "name": meta["name"], "group": group, "tier": meta.get("tier"), "hold": tag,
                      "trades": st.get("trades", 0), "win_pct": st.get("win_pct"), "avg_r": st.get("avg_r"),
                      "avg_r_gross": st.get("avg_r_gross"), "avg_r_stress": st.get("avg_r_stress"),
                      "avg_r_perfect_fill": st.get("avg_r_perfect_fill"),
                      "ci_low": (st.get("ci95") or [None])[0], "ci_high": (st.get("ci95") or [None, None])[1],
                      "pf": st.get("profit_factor"), "max_dd_r": st.get("max_dd_r"), "mc_dd_12m_p95_pct": st.get("mc_dd_12m_p95_pct"),
                      "max_losing_run": st.get("max_losing_run"), "trades_per_month": st.get("trades_per_month"),
                      "hold_hours_median": st.get("hold_hours_median"), "hold_hours_max": st.get("hold_hours_max"),
                      "overnight_pct": st.get("overnight_pct"), "dsr": c["dsr"], "dsr_strict": c["dsr_strict"],
                      "ci_bonf_low": (st.get("ci_bonferroni") or [None])[0], "random_pctl": (c["random"] or {}).get("pctl"),
                      "flipped_avg_r": c["flipped_avg_r"], "from": st.get("from"), "to": st.get("to"), "status": status,
                      "current_pick": cp, "why_not": "; ".join(why)})
        write_md(out, c)
    lb = pd.DataFrame(board)
    order = {"PASS": 0, "PROMISING": 1, "FAIL": 2}
    if not lb.empty:
        lb = lb.sort_values(["status", "avg_r"], key=lambda s: s.map(order) if s.name == "status" else -s.fillna(-9))
    # merge with an earlier partial run in the same folder (--only)
    old = out / "leaderboard.csv"
    if old.exists():
        prev = pd.read_csv(old)
        keep = prev[~prev.set_index(["id", "group"]).index.isin(lb.set_index(["id", "group"]).index)] if not lb.empty else prev
        lb = pd.concat([lb, keep], ignore_index=True)
        lb = lb.sort_values(["status", "avg_r"], key=lambda s: s.map(order) if s.name == "status" else -s.fillna(-9))
    lb.to_csv(old, index=False)
    rj = out / "results.json"
    allc = json.loads(rj.read_text())["cells"] if rj.exists() else {}
    allc.update(cells)
    rj.write_text(json.dumps({"built": str(pd.Timestamp.now(tz="UTC"))[:16], "validation": "research/validation_v3.json",
                              "trials": n_trials, "sr_var": sr_var, "cells": allc}, indent=1, default=str))
    print(lb[["id", "group", "trades", "win_pct", "avg_r", "avg_r_stress", "ci_low", "pf", "dsr", "status"]].to_string(index=False))
    return board


def plateau(t: pd.DataFrame, mod) -> list:
    """Full-sample (in-sample) avg net R and trades for every variant: the parameter-sensitivity table."""
    if t.empty:
        return []
    rows = []
    params = {v["id"]: {k: x for k, x in v.items() if k != "id"} for v in mod.grid()}
    for vid, g in t.groupby("variant"):
        rows.append({"variant": vid, **params.get(vid, {}), "trades": int(len(g)), "avg_r": round(float(g["net_r"].mean()), 4),
                     "win_pct": round(float((g["net_r"] > 0).mean() * 100), 1)})
    return sorted(rows, key=lambda x: x["variant"])


def write_md(out: Path, c: dict) -> None:
    r = c["record"]
    L = [f"# {c['id']} {c['name']} — {c['group']}", "",
         f"Brief {c.get('brief')}, tier {c.get('tier')}. Timeframe {c['tf']} ({c['data_label']}). Markets: {', '.join(c['markets'][:12])}"
         f"{' …' if len(c['markets']) > 12 else ''}. {c['caveat']}", "",
         f"**Status: {c['status']}**. Holding period: {c['hold_tag']}.", ""]
    if c["why_not"]:
        L += ["Why not PASS: " + "; ".join(c["why_not"]) + ".", ""]
    if r.get("trades"):
        L += ["## Walk-forward record (out of sample, after Trading 212 costs)", "",
              f"- {r['trades']} trades, {r['from']} to {r['to']}, {r['trades_per_month']} a month",
              f"- won {r['win_pct']}%, {r['avg_r']:+.3f}R a trade (before spread and financing {r['avg_r_gross']:+.3f}R; at 1.5x costs "
              f"{r['avg_r_stress']:+.3f}R; perfect fill {r.get('avg_r_perfect_fill')})",
              f"- 95% day-blocked interval {r['ci95']}, profit factor {r['profit_factor']}, max drawdown {r['max_dd_r']}R, "
              f"12-month Monte Carlo drawdown (95th pct, 0.5% risk) {r['mc_dd_12m_p95_pct']}%, longest losing run {r['max_losing_run']}",
              f"- deflated Sharpe (monthly R) {c['dsr']} over {c['trials']} trials (stricter, trials' own spread: {c['dsr_strict']}); "
              f"Bonferroni interval {r.get('ci_bonferroni')}; random entries {c['random']}; flipped signal {c['flipped_avg_r']}R; "
              f"buy-and-hold over the same exposure {c['buy_hold']}",
              f"- hold: median {r['hold_hours_median']} h, max {r['hold_hours_max']} h, {r['overnight_pct']}% held overnight", ""]
    for name, key in (("By market", "by_market"), ("By year", "by_year"), ("By regime", "by_regime"), ("By hour (ET)", "by_hour")):
        if c.get(key):
            L += [f"## {name}", "", "| | trades | won | avg R |", "|---|---|---|---|"]
            L += [f"| {k} | {v['trades']} | {v['win_pct']}% | {v['avg_r']:+.3f} |" for k, v in c[key].items()]
            L.append("")
    if c.get("filters"):
        L += ["## Filters on the record (each a counted trial)", "", "| filter | trades | won | avg R | change | 95% interval |", "|---|---|---|---|---|---|"]
        L += [f"| {k} | {v['trades']} | {v['win_pct']}% | {v['avg_r']:+.3f} | {v['delta_r']:+.3f} | {v['ci95']} |" for k, v in c["filters"].items()]
        L.append("")
    L += ["## Walk-forward picks", "", "| fold | variant | train lower bound |", "|---|---|---|"]
    L += [f"| {p['from']} to {p['to']} | {p['variant'] or 'sits out'} | {p['train_lb']} |" for p in c["picks"]]
    L += ["", f"Today's pick (from all trades so far): {c['current_pick'] or 'sits out'}.", "",
          "## Parameter plateau (whole history, IN-SAMPLE: for sensitivity only, never for picking)", ""]
    if c["plateau"]:
        keys = list(c["plateau"][0].keys())
        L += ["| " + " | ".join(keys) + " |", "|" + "---|" * len(keys)]
        L += ["| " + " | ".join(str(x.get(k)) for k in keys) + " |" for x in c["plateau"]]
    (out / f"{c['id']}_{c['group']}.md").write_text("\n".join(L) + "\n")


if __name__ == "__main__":
    main()

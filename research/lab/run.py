"""python -m research.lab.run [--only L06,L10] [--workers 6]

Backtest lab batch 1 (research/lab/PREREG.md): run every pre-registered strategy and variant, pick each strategy's best in-sample
variant, judge it out-of-sample on the ten fixed criteria (research/lab/criteria.json), and write results/lab/<stamp>_<commit>/:
leaderboard.csv, all_variants.csv.gz, chosen_trades.csv.gz, validated_strategies.json, meta.json (report.html: research.lab.report).
"""
from __future__ import annotations

import argparse
import json
import subprocess
import time
import warnings
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd

warnings.filterwarnings("ignore")

from research.harness import data as D  # noqa: E402
from research.harness import protocol as P  # noqa: E402
from research.harness import sim as SIM  # noqa: E402
from research.harness import costs as C  # noqa: E402
from research.lab import strategies as L  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
CRIT = json.loads((Path(__file__).with_name("criteria.json")).read_text())
END = pd.Timestamp("2026-12-01", tz="UTC")
B1_TRIALS = sum(len(L.variants(s)) for s in L.STRATS)


def strats(batch: int) -> list:
    if batch == 1:
        return L.STRATS
    from research.lab import batch2
    return batch2.STRATS


def trials(batch: int) -> int:
    """Every variant the lab has tried up to and including this batch (the FDR / deflated-Sharpe count)."""
    return sum(sum(len(L.variants(s)) for s in strats(b)) for b in range(1, batch + 1))


N_TRIALS = B1_TRIALS


def oos_from(st) -> pd.Timestamp:
    if st.get("oos"):
        return pd.Timestamp(st["oos"], tz="UTC")
    return pd.Timestamp(CRIT["split"]["daily_oos_from" if st["tf"] == "1d" else "intraday_oos_from"], tz="UTC")


def symbols(st) -> list:
    if callable(st["syms"]):
        return list(st["syms"]())
    return D.stocks() if st["syms"] == "stocks" else list(st["syms"])


def frame(st, sym) -> pd.DataFrame:
    if st.get("load"):
        return st["load"](sym)
    if st["tf"] == "1d":
        return D.daily(sym)
    return D.intraday(sym, st["tf"], "alpaca")


def _utc(ts):
    t = pd.Timestamp(ts)
    return t.tz_localize("UTC") if t.tzinfo is None else t.tz_convert("UTC")


def run_variant(st, v, frames: dict, delay_extra: bool = True) -> pd.DataFrame:
    atr_col = "atr" if st["tf"] == "1d" else "atr_bar"
    orders = st["cross"](frames, v) if st["cross"] else {s: st["fn"](f, v, s) for s, f in frames.items()}
    rows, late = [], []
    for s, od in orders.items():
        f = frames[s]
        if not od or f.empty:
            continue
        rows += SIM.run(f, od, s, delay=0, atr_col=atr_col)
        if delay_extra and st["tf"] != "1d":
            late += SIM.run(f, od, s, delay=1, atr_col=atr_col)
    t = pd.DataFrame(rows)
    if t.empty:
        return t
    for col in ("signal_time", "fill_time", "exit_time"):
        t[col] = t[col].map(_utc)
    t = t[t["signal_time"] < END].copy()
    SIM.add_costs(t)
    SIM.add_costs(t, mult=CRIT["cost_stress_mult"], fin_mult=CRIT["cost_stress_mult"], col="net_r_x2")
    if st["syms"] == "stocks" or st.get("stocks"):
        SIM.add_costs(t, fin_mult=0.0, col="net_r_shares")  # Invest shares: spread only, no nightly fee
    if late:
        lt = pd.DataFrame(late)
        lt["signal_time"] = lt["signal_time"].map(_utc)
        lt = lt[lt["signal_time"] >= oos_from(st)]
        if not lt.empty:
            SIM.add_costs(lt)
            t.attrs["late_r"] = list(lt["net_r"].to_numpy(float))
    t["variant"] = L.vid(v)
    return t


def rand_p(oos: pd.DataFrame, frames: dict, start: pd.Timestamp, reps: int, seed: int) -> tuple:
    """Random entries on the out-of-sample bars: same market, side, stop distance (% of price), holding bars and cost in R as each
    trade; exit at the stop or after the holding bars. p = the normal tail of the strategy's average against the reps' averages."""
    rng = np.random.default_rng(seed)
    groups = []
    for s, g in oos.groupby("symbol"):
        f = frames[s]
        o, h, l, c = (f[k].to_numpy(float) for k in ("Open", "High", "Low", "Close"))
        idx = f.index if f.index.tz is not None else f.index.tz_localize("UTC")
        lo = int(np.searchsorted(idx, start))
        groups.append((o, h, l, c, lo, g["hold_bars"].clip(lower=1).to_numpy(int), g["side"].to_numpy(int),
                       (g["risk"] / g["fill"]).to_numpy(float), (g["gross_r"] - g["net_r"]).to_numpy(float)))
    means = np.empty(reps)
    for k in range(reps):
        tot, cnt = 0.0, 0
        for o, h, l, c, lo, hold, side, rf, cr in groups:
            n = len(o)
            hi = np.maximum(n - hold - 1, lo + 1)
            st = rng.integers(lo, hi)
            for s0, hb, sd, f_, cost in zip(st, hold, side, rf, cr):
                fill = o[s0]
                risk = f_ * fill
                stop = fill - sd * risk
                seg = l[s0:s0 + hb] if sd > 0 else h[s0:s0 + hb]
                hit = (seg <= stop).any() if sd > 0 else (seg >= stop).any()
                g_r = -1.0 if hit else sd * (c[min(s0 + hb - 1, n - 1)] - fill) / risk
                tot += g_r - cost
                cnt += 1
        means[k] = tot / max(cnt, 1)
    mu, sd = float(means.mean()), float(means.std(ddof=1))
    actual = float(oos["net_r"].mean())
    p = 1 - P.norm.cdf((actual - mu) / sd) if sd > 0 else (0.0 if actual > mu else 1.0)
    return float(p), mu, float((means >= actual).mean())


def yearly(t: pd.DataFrame) -> pd.Series:
    return t.groupby(t["signal_time"].dt.year)["net_r"].mean()


def walk_forward(all_t: pd.DataFrame, years: list) -> pd.DataFrame:
    """Anchored: each year, pick the variant with the best average over trades that EXITED before 1 January (30+), trade that year."""
    rec = []
    for y in years:
        a = pd.Timestamp(f"{y}-01-01", tz="UTC")
        b = pd.Timestamp(f"{y + 1}-01-01", tz="UTC")
        tr = all_t[all_t["exit_time"] < a]
        cnt = tr.groupby("variant")["net_r"].agg(["mean", "size"])
        cnt = cnt[cnt["size"] >= CRIT["min_is_trades"]]
        if cnt.empty:
            continue
        pick = cnt["mean"].idxmax()
        if cnt.loc[pick, "mean"] <= 0:
            continue  # nothing positive in training: sit the year out
        rec.append(all_t[(all_t["variant"] == pick) & (all_t["signal_time"] >= a) & (all_t["signal_time"] < b)])
    return pd.concat(rec) if rec else pd.DataFrame(columns=all_t.columns)


def _merge(parts: list) -> pd.DataFrame:
    parts = [x for x in parts if len(x)]
    if not parts:
        return pd.DataFrame()
    t = pd.concat(parts, ignore_index=True)
    late = [r for x in parts for r in x.attrs.get("late_r", [])]
    if late:
        t.attrs["oos_delay1_avg_r"] = round(float(np.mean(late)), 4)
    return t


def cell(job) -> dict:
    batch, sid = job
    st = next(s for s in strats(batch) if s["id"] == sid)
    t0 = time.time()
    start = oos_from(st)
    seed = CRIT["seed"]
    vs = L.variants(st)
    frames, parts = {}, {L.vid(v): [] for v in vs}
    if st["cross"]:  # cross-sectional rules need every market at once
        for s in symbols(st):
            try:
                f = frame(st, s)
            except Exception:  # noqa: BLE001
                continue
            if f is not None and not f.empty:
                frames[s] = f
        for v in vs:
            parts[L.vid(v)].append(run_variant(st, v, frames))
    else:  # one market at a time (100 stocks of 5m bars don't fit in memory at once); keep only OHLC for the random baseline
        for s in symbols(st):
            try:
                f = frame(st, s)
            except Exception:  # noqa: BLE001
                continue
            if f is None or f.empty:
                continue
            for v in vs:
                parts[L.vid(v)].append(run_variant(st, v, {s: f}))
            frames[s] = f[["Open", "High", "Low", "Close"]].copy()
            if st["tf"] != "1d" and len(symbols(st)) > 12:
                D.intraday.cache_clear()
    vrows, trades = [], {}
    for v in vs:
        t = _merge(parts[L.vid(v)])
        key = L.vid(v)
        if len(t):
            t["variant"] = key
        trades[key] = t
        if t.empty:
            vrows.append({"strategy": sid, "variant": key, "is_trades": 0, "oos_trades": 0, "p": 1.0})
            continue
        ins, oos = t[t["signal_time"] < start], t[t["signal_time"] >= start]
        row = {"strategy": sid, "variant": key, "is_trades": len(ins), "is_avg_r": round(float(ins["net_r"].mean()), 4) if len(ins) else None,
               "oos_trades": len(oos), "oos_avg_r": round(float(oos["net_r"].mean()), 4) if len(oos) else None,
               "oos_avg_r_gross": round(float(oos["gross_r"].mean()), 4) if len(oos) else None,
               "oos_avg_r_x2": round(float(oos["net_r_x2"].mean()), 4) if len(oos) else None,
               "oos_delay1_avg_r": t.attrs.get("oos_delay1_avg_r")}
        if "net_r_shares" in t and len(oos):
            row["oos_avg_r_shares"] = round(float(oos["net_r_shares"].mean()), 4)
        # p only where it can matter (100+ out-of-sample trades and a positive average); otherwise 1 (never rejected by BH)
        if len(oos) >= CRIT["min_oos_trades"] and oos["net_r"].mean() > 0:
            row["p"], row["random_mean"], row["p_empirical"] = rand_p(oos, frames, start, CRIT["random_runs"], seed)
        else:
            row["p"] = 1.0
        vrows.append(row)
    vdf = pd.DataFrame(vrows)
    elig = vdf[(vdf["is_trades"] >= CRIT["min_is_trades"])]
    res = {"strategy": sid, "catalogue": st["cat"], "name": st["name"], "tf": st["tf"],
           "markets": st.get("markets") or ("stocks (today's members, survivorship-biased)" if st["syms"] == "stocks" else " ".join(frames)),
           "variants": len(vdf), "oos_from": str(start.date()), "seconds": round(time.time() - t0, 1)}
    if elig.empty or elig["is_avg_r"].isna().all():
        res.update({"status": "INSUFFICIENT SAMPLE", "why": "under 30 in-sample trades in every variant"})
        return {"res": res, "variants": vrows, "chosen": None}
    pick = elig.loc[elig["is_avg_r"].idxmax(), "variant"]
    v = next(x for x in vs if L.vid(x) == pick)
    t = trades[pick]
    oos = t[t["signal_time"] >= start]
    r = oos["net_r"].to_numpy(float)
    days = oos["signal_time"].dt.tz_convert("America/New_York").dt.date.to_numpy()
    lo, hi = P.day_ci(r, days, reps=CRIT["bootstrap_reps"], seed=seed) if len(r) >= 10 else (None, None)
    win, loss = r[r > 0].sum(), -r[r <= 0].sum()
    pf = float(win / loss) if loss > 0 else None
    dsr = P.deflated_sharpe(P.monthly(oos), trials(batch)) if len(oos) else None
    years_all = sorted(t["signal_time"].dt.year.unique())
    wf = walk_forward(pd.concat(trades.values()) if trades else t, [y for y in years_all if y >= years_all[0] + 2])
    nb = L.neighbours(st, v)
    nb_pos = [float(vdf.loc[vdf["variant"] == L.vid(w), "oos_avg_r"].fillna(-1).iloc[0]) > 0 for w in nb]
    yr = yearly(t)
    tot_by_year = t.groupby(t["signal_time"].dt.year)["net_r"].sum()
    drop_best = float(tot_by_year.drop(tot_by_year.idxmax()).sum()) if len(tot_by_year) > 1 else None
    st_stats = P.stats(oos.assign(net_r_stress=oos["net_r_x2"])) if len(oos) else {"trades": 0}
    checks = {
        "1_trades": len(r) >= CRIT["min_oos_trades"],
        "2_avg": bool(len(r)) and r.mean() >= CRIT["min_oos_avg_r"],
        "3_ci": lo is not None and lo > 0,
        "4_fdr": None,  # set across the whole batch
        "5_dsr": dsr is not None and dsr > CRIT["dsr_min"],
        "6_pf": pf is not None and pf >= CRIT["min_profit_factor"],
        "7_walk": len(wf) > 0 and wf["net_r"].mean() > 0,
        "8_neighbours": (np.mean(nb_pos) >= CRIT["neighbour_share"]) if nb else True,
        "9_years": len(yr) > 0 and (yr > 0).mean() >= CRIT["year_share"] and drop_best is not None and drop_best > 0,
        "10_costx2": bool(len(r)) and oos["net_r_x2"].mean() > 0,
    }
    res.update({
        "variant": pick, "is_trades": int((t["signal_time"] < start).sum()),
        "is_avg_r": round(float(t.loc[t["signal_time"] < start, "net_r"].mean()), 4),
        "oos_trades": int(len(r)), "oos_avg_r": round(float(r.mean()), 4) if len(r) else None,
        "oos_median_r": round(float(np.median(r)), 4) if len(r) else None,
        "oos_ci95": [None if lo is None else round(lo, 4), None if hi is None else round(hi, 4)],
        "oos_win_pct": st_stats.get("win_pct"), "oos_pf": None if pf is None else round(pf, 3),
        "oos_avg_r_gross": st_stats.get("avg_r_gross"), "oos_avg_r_x2": round(float(oos["net_r_x2"].mean()), 4) if len(r) else None,
        "oos_avg_r_shares": round(float(oos["net_r_shares"].mean()), 4) if "net_r_shares" in oos and len(r) else None,
        "oos_delay1_avg_r": t.attrs.get("oos_delay1_avg_r"),
        "oos_max_dd_r": st_stats.get("max_dd_r"), "oos_trades_per_month": st_stats.get("trades_per_month"),
        "oos_hold_hours_median": st_stats.get("hold_hours_median"), "oos_overnight_pct": st_stats.get("overnight_pct"),
        "oos_financing_r": round(float(sum(C.financing_price(a, f, n, d) / rk for a, f, n, d, rk in
                                           zip(oos["symbol"], oos["fill"], oos["nights"], oos["side"], oos["risk"]))), 2) if len(r) else None,
        "dsr": None if dsr is None else round(dsr, 4), "p": float(vdf.loc[vdf["variant"] == pick, "p"].iloc[0]),
        "walk_trades": int(len(wf)), "walk_avg_r": round(float(wf["net_r"].mean()), 4) if len(wf) else None,
        "neighbours": f"{sum(nb_pos)}/{len(nb)} positive" if nb else "none (single variant)",
        "years_positive": f"{int((yr > 0).sum())}/{len(yr)}", "drop_best_year_total_r": None if drop_best is None else round(drop_best, 2),
        "by_year": {int(k): round(float(x), 3) for k, x in yr.items()},
        "by_side": P.breakdown(oos, "side") if len(r) else {},
        "regime": regime_split(oos) if len(r) else {},
        "checks": checks,
    })
    chosen = t.assign(strategy=sid, sample=np.where(t["signal_time"] >= start, "oos", "is"))[["sample", "strategy", "variant", "symbol", "side", "signal_time", "fill_time", "exit_time", "fill", "stop",
                                       "risk", "gross_r", "net_r", "net_r_x2", "exit_reason", "nights", "hold_bars"]]
    return {"res": res, "variants": vrows, "chosen": chosen}


def regime_split(t: pd.DataFrame) -> dict:
    ctx = D.context()
    d = t["signal_time"].dt.tz_convert("America/New_York").dt.normalize().dt.tz_localize(None)
    c = ctx.copy()
    c.index = c.index.tz_localize(None) if c.index.tz is not None else c.index
    up = d.map(c["qqq_up"]).to_numpy()
    vix = d.map(c["vix"]).to_numpy(float)
    out = {}
    for name, m in (("QQQ above SMA200", up == 1), ("QQQ below SMA200", up == 0), ("VIX < 20", vix < 20),
                    ("VIX 20-30", (vix >= 20) & (vix <= 30)), ("VIX > 30", vix > 30)):
        r = t["net_r"].to_numpy(float)[m]
        if len(r):
            out[name] = {"trades": int(len(r)), "avg_r": round(float(r.mean()), 4)}
    return out


def _js(o):
    return o.item() if hasattr(o, "item") else str(o)


def bh(p: np.ndarray, q: float) -> np.ndarray:
    """Benjamini-Hochberg: True where rejected (significant) at FDR q."""
    n = len(p)
    o = np.argsort(p)
    thr = q * (np.arange(1, n + 1)) / n
    ok = p[o] <= thr
    k = np.flatnonzero(ok).max() + 1 if ok.any() else 0
    out = np.zeros(n, bool)
    out[o[:k]] = True
    return out


def holm(p: np.ndarray, q: float) -> np.ndarray:
    n = len(p)
    o = np.argsort(p)
    out = np.zeros(n, bool)
    for r, k in enumerate(o):
        if p[k] <= q / (n - r):
            out[k] = True
        else:
            break
    return out


def status(checks: dict) -> tuple:
    names = {"1_trades": "under 100 out-of-sample trades", "2_avg": "out-of-sample average under +0.10R",
             "3_ci": "95% interval includes 0", "4_fdr": "fails the FDR correction", "5_dsr": "deflated Sharpe 0.95 or less",
             "6_pf": "profit factor under 1.2", "7_walk": "walk-forward not positive", "8_neighbours": "neighbouring settings not positive",
             "9_years": "not positive in 60% of years (or relies on one year)", "10_costx2": "negative with costs doubled"}
    fails = [names[k] for k, ok in checks.items() if not ok]
    if not fails:
        return "VALIDATED", ""
    if not checks["1_trades"]:
        return "INSUFFICIENT SAMPLE", "; ".join(fails)
    if checks["2_avg"] and checks["3_ci"]:
        return "PROMISING", "; ".join(fails)
    return "REJECTED", "; ".join(fails)


def earlier_p(batch: int) -> np.ndarray:
    """p-values of every variant in earlier batches (their latest run each)."""
    out = []
    for b in range(1, batch):
        runs = sorted(p for p in (ROOT / "results" / "lab").glob("*") if (p / "meta.json").exists()
                      and json.loads((p / "meta.json").read_text()).get("batch", 1) == b)
        if runs:
            out.append(pd.read_csv(runs[-1] / "all_variants.csv.gz")["p"].to_numpy(float))
    return np.concatenate(out) if out else np.array([])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--only")
    ap.add_argument("--workers", type=int, default=6)
    ap.add_argument("--out")
    ap.add_argument("--batch", type=int, default=1)
    a = ap.parse_args()
    ids = [(a.batch, s["id"]) for s in strats(a.batch) if not a.only or s["id"] in a.only.split(",")]
    commit = subprocess.run(["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True, cwd=ROOT).stdout.strip()
    out = Path(a.out) if a.out else ROOT / "results" / "lab" / (f"{time.strftime('%Y%m%d-%H%M')}_{commit}" + ("" if a.batch == 1 else f"_b{a.batch}"))
    out.mkdir(parents=True, exist_ok=True)
    results = []
    with ProcessPoolExecutor(a.workers) as ex:
        for r in ex.map(cell, ids):
            results.append(r)
            x = r["res"]
            print(f"{x['strategy']:6} {x['name'][:40]:40} OOS {x.get('oos_trades', 0):5} trades avg {x.get('oos_avg_r')}  ({x['seconds']}s)", flush=True)
    allv = pd.DataFrame([v for r in results for v in r["variants"]])
    # the corrections run over every variant the lab has tried so far: earlier batches' p-values join this batch's
    prev = earlier_p(a.batch)
    p_all = np.r_[allv["p"].to_numpy(float), prev]
    allv["fdr_pass"] = bh(p_all, CRIT["fdr_q"])[:len(allv)]
    allv["holm_pass"] = holm(p_all, CRIT["fdr_q"])[:len(allv)]
    rows = []
    for r in results:
        x = r["res"]
        if "checks" in x:
            m = allv[(allv["strategy"] == x["strategy"]) & (allv["variant"] == x["variant"])]
            x["checks"]["4_fdr"] = bool(m["fdr_pass"].iloc[0])
            x["holm_pass"] = bool(m["holm_pass"].iloc[0])
            x["status"], x["why"] = status(x["checks"])
        rows.append(x)
    order = {"VALIDATED": 0, "PROMISING": 1, "INSUFFICIENT SAMPLE": 2, "REJECTED": 3}
    rows.sort(key=lambda x: (order[x["status"]], -(x.get("oos_avg_r") or -9)))
    lb = pd.DataFrame([{k: (json.dumps(v, default=_js) if isinstance(v, (dict, list)) else v) for k, v in x.items()} for x in rows])
    lb.to_csv(out / "leaderboard.csv", index=False)
    allv.to_csv(out / "all_variants.csv.gz", index=False)
    ch = [r["chosen"] for r in results if r["chosen"] is not None]
    if ch:
        pd.concat(ch).to_csv(out / "chosen_trades.csv.gz", index=False)
    val = {"validated": [x for x in rows if x["status"] == "VALIDATED"], "promising": [x for x in rows if x["status"] == "PROMISING"]}
    (out / "validated_strategies.json").write_text(json.dumps(val, indent=1, default=_js))
    meta = {"commit": commit, "batch": a.batch, "prereg": "research/lab/PREREG.md" if a.batch == 1 else f"research/lab/PREREG{a.batch}.md",
            "criteria": CRIT, "trials": trials(a.batch), "earlier_p_values": int(len(prev)),
            "strategies": len(rows), "counts": lb["status"].value_counts().to_dict(),
            "written": time.strftime("%Y-%m-%d %H:%M"), "results": [x for x in rows]}
    (out / "meta.json").write_text(json.dumps(meta, indent=1, default=_js))
    print(f"\n{trials(a.batch)} variants (all batches) over {len(rows)} strategies -> {out}")
    print(lb["status"].value_counts().to_string())
    return out


if __name__ == "__main__":
    main()

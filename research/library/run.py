"""python -m research.library.run [--only A,K] [--workers 5] [--limit 5]

Strategy library Phase 2 (research/library/PREREG.md, criteria.json): every strategy x market group runs its whole variant menu plus
the ablation variants, then:
- an anchored walk-forward picks a menu variant per fold from training trades only; the stitched record is the result;
- ablations re-run the walk-forward with each filter forced off;
- the judgement applies the fixed criteria with N = every variant run.
Writes research/library/results/<stamp>_<commit>/ (results.json, record_trades.csv.gz) and research/library/RESULTS.md.
`--limit` (testing only) caps the markets per group; such runs are marked and never reported."""
from __future__ import annotations

import argparse
import json
import subprocess
import time
import traceback
import warnings
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd

warnings.filterwarnings("ignore")

from research.harness import data as D  # noqa: E402
from research.harness import protocol as P  # noqa: E402
from research.harness import sim as SIM  # noqa: E402
from research.library import common as C  # noqa: E402
from research.library import strategies as S  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).parent
CRIT = json.loads((HERE / "criteria.json").read_text())
INVEST_RT = 0.0034  # STOCK_INVEST row (estimate): 0.34% round trip, no nightly fee


def vid(v: dict) -> str:
    return "|".join(f"{k}={v[k]}" for k in sorted(v))


def variants(cell: dict) -> tuple[list, list]:
    menu = cell["menu"]
    ids = {vid(v) for v in menu}
    extra = []
    for f in cell["filters"]:
        for v in menu:
            w = dict(v, **{f: False})
            if vid(w) not in ids:
                ids.add(vid(w))
                extra.append(w)
    return menu, extra


def _sym_of(cell, key):
    if isinstance(key, tuple):
        return key[1] if cell["id"] == "F" else key[0]
    return key


def simulate(cell: dict, keys: list) -> tuple[pd.DataFrame, dict]:
    menu, extra = variants(cell)
    rows, ohlc = [], {}
    for key in keys:
        for v in menu + extra:
            try:
                fr, od = cell["fn"](key, v)
            except Exception as e:  # noqa: BLE001
                print(f"  {cell['id']} {key} {vid(v)}: {type(e).__name__}: {str(e)[:120]}", flush=True)
                continue
            pairs = fr.items() if isinstance(fr, dict) else [(_sym_of(cell, key), fr)]
            for sym, f in pairs:
                o = od[sym] if isinstance(od, dict) else od
                if f is None or f.empty or not o:
                    continue
                for r in SIM.run(f, o, sym, delay=0, atr_col="atr_bar"):
                    r["variant"], r["key"] = vid(v), str(key)
                    rows.append(r)
                if sym not in ohlc:
                    ohlc[sym] = f[["Open", "High", "Low", "Close"]].copy()
        if cell["stock"]:
            C.intraday.cache_clear()
    t = pd.DataFrame(rows)
    if t.empty:
        return t, ohlc
    for col in ("signal_time", "fill_time", "exit_time"):
        t[col] = pd.to_datetime(t[col], utc=True)
    t = t[t["signal_time"] < pd.Timestamp(cell["end"], tz="UTC")].copy()
    SIM.add_costs(t)
    SIM.add_costs(t, mult=CRIT["pessimistic_mult"], fin_mult=CRIT["pessimistic_mult"], col="net_r_p")
    if cell["stock"]:
        t["net_r_inv"] = np.where(t["side"] > 0, t["gross_r"] - INVEST_RT * t["fill"] / t["risk"], np.nan)
    return t, ohlc


def folds(cell: dict) -> list:
    a, b = pd.Timestamp(cell["start"], tz="UTC"), pd.Timestamp(cell["end"], tz="UTC")
    edges = list(pd.date_range(a, b, freq="QS" if cell["fold"] == "Q" else "YS")) + [b]
    edges = sorted(set(edges))
    return [(x, y) for x, y in zip(edges[:-1], edges[1:]) if y > x]


def walk(t: pd.DataFrame, ids: set, fl: list) -> tuple[pd.DataFrame, list]:
    rec, picks = [], []
    for a, b in fl:
        tr = t[t["variant"].isin(ids) & (t["exit_time"] < a - pd.Timedelta(days=CRIT["embargo_days"]))]
        g = tr.groupby("variant")["net_r"].agg(["mean", "size"])
        g = g[g["size"] >= CRIT["min_train_trades"]]
        pick = None if g.empty or g["mean"].max() <= 0 else g["mean"].idxmax()
        picks.append({"from": str(a.date()), "variant": pick, "train_avg": None if pick is None else round(float(g.loc[pick, "mean"]), 4)})
        if pick is not None:
            rec.append(t[(t["variant"] == pick) & (t["signal_time"] >= a) & (t["signal_time"] < b)])
    r = pd.concat(rec) if rec else t.iloc[0:0]
    return r.sort_values("signal_time"), picks


def boot_se(r: np.ndarray, days: np.ndarray, reps: int, seed: int) -> float | None:
    if len(r) < 10:
        return None
    s = pd.DataFrame({"r": r, "d": days}).groupby("d")["r"].agg(["sum", "size"])
    rng = np.random.default_rng(seed)
    k = rng.integers(0, len(s), (reps, len(s)))
    m = s["sum"].to_numpy()[k].sum(1) / s["size"].to_numpy()[k].sum(1)
    return float(m.std(ddof=1))


def share(rec: pd.DataFrame, by) -> dict:
    """The largest group's share of total net R (only meaningful when the total is positive)."""
    tot = rec["net_r"].sum()
    g = rec.groupby(by)["net_r"].sum()
    return {"max_share": round(float(g.max() / tot), 3) if tot > 0 and len(g) else None, "by": {str(k): round(float(x), 2) for k, x in g.items()}}


def regimes(rec: pd.DataFrame) -> pd.DataFrame:
    ctx = D.context()
    c = ctx.copy()
    c.index = c.index.tz_localize(None) if c.index.tz is not None else c.index
    d = rec["signal_time"].dt.tz_convert("America/New_York").dt.normalize().dt.tz_localize(None)
    up = d.map(c["qqq_up"]).to_numpy()
    vix = d.map(c["vix"]).to_numpy(float)
    return pd.DataFrame({"trend": np.where(up == 1, "QQQ above 200d", np.where(up == 0, "QQQ below 200d", "unknown")),
                         "vix": np.where(vix < 20, "VIX < 20", np.where(vix >= 20, "VIX >= 20", "unknown"))}, index=rec.index)


def summary(rec: pd.DataFrame) -> dict:
    if rec.empty:
        return {"trades": 0}
    st = P.stats(rec.assign(net_r_stress=rec["net_r_p"]))
    st["avg_r_pessimistic"] = st.pop("avg_r_stress")
    if "net_r_inv" in rec and rec["net_r_inv"].notna().any():
        st["avg_r_invest_longs"] = round(float(rec["net_r_inv"].mean()), 4)
        st["invest_long_trades"] = int(rec["net_r_inv"].notna().sum())
    return st


def cell_job(job) -> dict:
    idx, limit = job
    cell = S.registry()[idx]
    gname, keys = next(iter(cell["groups"].items()))
    keys = keys[:limit] if limit else keys
    t0 = time.time()
    out = {"id": cell["id"], "name": cell["name"], "group": gname, "asset_class": gname.split(":")[0], "markets": len(keys),
           "fold": cell["fold"], "record_from": cell["start"], "record_to": cell["end"], "limited": bool(limit)}
    try:
        t, ohlc = simulate(cell, keys)
    except Exception:  # noqa: BLE001
        out.update({"status": "ERROR", "why": traceback.format_exc()[-600:]})
        return {"res": out, "record": None, "n_variants": 0}
    menu, extra = variants(cell)
    out["variants_menu"], out["variants_ablation"] = len(menu), len(extra)
    out["seconds"] = round(time.time() - t0, 1)
    if t.empty:
        out.update({"status": "TOO FEW", "why": "no trades in any variant", "record": {"trades": 0}})
        return {"res": out, "record": None, "n_variants": len(menu) + len(extra)}
    out["all_variants"] = {k: {"trades": int(len(g)), "avg_r": round(float(g["net_r"].mean()), 4),
                              "avg_r_gross": round(float(g["gross_r"].mean()), 4)} for k, g in t.groupby("variant")}
    fl = folds(cell)
    rec, picks = walk(t, {vid(v) for v in menu}, fl)
    out["picks"] = picks
    out["record"] = summary(rec)
    # ablations
    abl = {}
    for f in cell["filters"]:
        ids = {vid(dict(v, **{f: False})) for v in menu}
        r2, _ = walk(t, ids, fl)
        abl[f] = {"trades": int(len(r2)), "avg_r": round(float(r2["net_r"].mean()), 4) if len(r2) else None}
    out["ablation"] = abl
    if len(rec):
        r = rec["net_r"].to_numpy(float)
        days = rec["signal_time"].dt.tz_convert("America/New_York").dt.date.to_numpy()
        out["boot_se"] = boot_se(r, days, CRIT["bootstrap_reps"], CRIT["seed"])
        out["monthly_r"] = list(map(float, P.monthly(rec)))
        rg = regimes(rec)
        out["share_year"] = share(rec, rec["signal_time"].dt.year)
        out["share_market"] = share(rec, rec["symbol"])
        out["share_trend"] = share(rec, rg["trend"])
        out["share_vix"] = share(rec, rg["vix"])
        out["by_side"] = P.breakdown(rec, "side")
        out["by_hour_ny"] = P.breakdown(rec.assign(h=rec["signal_time"].dt.tz_convert("America/New_York").dt.hour), "h")
        out["by_regime"] = {**P.breakdown(rec.assign(x=rg["trend"]), "x"), **P.breakdown(rec.assign(x=rg["vix"]), "x")}
        out["random"] = P.random_baseline(rec, ohlc, reps=CRIT["random_reps"], seed=CRIT["seed"]) if len(rec) >= 20 else {}
    rec = rec.assign(strategy=cell["id"], group=gname)
    keep = ["strategy", "group", "variant", "key", "symbol", "side", "signal_time", "fill_time", "exit_time", "fill", "stop", "risk",
            "gross_r", "net_r", "net_r_p", "exit_reason", "nights", "hold_bars"] + (["net_r_inv"] if "net_r_inv" in rec else [])
    return {"res": out, "record": rec[keep] if len(rec) else None, "n_variants": len(menu) + len(extra)}


def judge(x: dict, n_trials: int) -> tuple[str, str]:
    norm = P.norm
    rec = x.get("record") or {}
    n = rec.get("trades", 0)
    if n == 0:
        return "TOO FEW", "no out-of-sample trades (the walk-forward sat out every fold or nothing triggered)"
    avg, se = rec["avg_r"], x.get("boot_se")
    z = norm.ppf(1 - CRIT["family_alpha"] / n_trials)
    lo_strict = None if se is None else avg - z * se
    x["lower_strict"] = None if lo_strict is None else round(lo_strict, 4)
    dsr = P.deflated_sharpe(np.asarray(x.get("monthly_r") or []), n_trials)
    x["dsr"] = None if dsr is None else round(dsr, 4)
    shares = {k: x[k]["max_share"] for k in ("share_year", "share_market", "share_trend", "share_vix") if k in x}
    checks = {
        "100+ out-of-sample trades": n >= CRIT["min_oos_trades"],
        f"strict interval above 0 (1-0.05/{n_trials})": lo_strict is not None and lo_strict > 0,
        "deflated Sharpe > 0.95": dsr is not None and dsr > CRIT["dsr_min"],
        "positive at 1.5x costs": rec.get("avg_r_pessimistic") is not None and rec["avg_r_pessimistic"] > 0,
        "no year / market / regime over 50% of profit": all(v is not None and v <= CRIT["max_share_of_profit"] for v in shares.values()),
        "beats 90% of random entries": (x.get("random") or {}).get("pctl", 0) >= CRIT["random_pct_min"],
    }
    x["checks"] = checks
    fails = [k for k, ok in checks.items() if not ok]
    ci = rec.get("ci95") or [None, None]
    if not fails:
        return "MEETS THE CRITERIA", "every check passed: the user decides whether to approve"
    if n < CRIT["min_oos_trades"]:
        return "TOO FEW", "; ".join(fails)
    if avg > 0 and ci[0] is not None and ci[0] > 0:
        return "PROMISING", "; ".join(fails)
    return "NOT SUPPORTED", "; ".join(fails)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--only")
    ap.add_argument("--workers", type=int, default=5)
    ap.add_argument("--limit", type=int, default=0)
    a = ap.parse_args()
    reg = S.registry()
    jobs = [(i, a.limit) for i, c in enumerate(reg) if not a.only or c["id"] in a.only.split(",")]
    commit = subprocess.run(["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True, cwd=ROOT).stdout.strip()
    out_dir = HERE / "results" / (time.strftime("%Y%m%d-%H%M") + f"_{commit}" + ("_TEST" if a.limit or a.only else ""))
    out_dir.mkdir(parents=True, exist_ok=True)
    res, recs, n_trials = [], [], 0
    with ProcessPoolExecutor(a.workers) as ex:
        for r in ex.map(cell_job, jobs):
            x = r["res"]
            res.append(x)
            n_trials += r["n_variants"]
            if r["record"] is not None:
                recs.append(r["record"])
            rr = x.get("record") or {}
            print(f"{x['id']:2} {x['group'][:44]:44} record {rr.get('trades', 0):5} trades avg {rr.get('avg_r')}  ({x.get('seconds')}s)",
                  flush=True)
    for x in res:
        if x.get("status") != "ERROR":
            x["status"], x["why"] = judge(x, max(n_trials, 2))
    meta = {"commit": commit, "prereg": "research/library/PREREG.md", "criteria": CRIT, "n_trials": n_trials,
            "written": time.strftime("%Y-%m-%d %H:%M"), "test_run": bool(a.limit or a.only), "results": res}
    (out_dir / "results.json").write_text(json.dumps(meta, indent=1, default=str))
    if recs:
        pd.concat(recs).to_csv(out_dir / "record_trades.csv.gz", index=False)
    print(f"\n{n_trials} variants over {len(res)} cells -> {out_dir}")
    print(pd.Series([x["status"] for x in res]).value_counts().to_string())
    return out_dir


if __name__ == "__main__":
    main()

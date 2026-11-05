"""Prompt 5 validation: try to break every setup. Criteria are fixed in validation/criteria.json.

dev steps (development data only): walk-forward folds, entry one bar later, nearby-parameter variants
(registered), PBO over those variants, and the spread of their Sharpes (for the Deflated Sharpe).
holdout step (once per setup config): the newest 30%, claimed and logged first; bootstrap interval,
Deflated Sharpe, costs doubled, without the best 5, bull / bear / high-volatility regimes; labels.
"""
from __future__ import annotations

import copy
import json
import math
import time
from pathlib import Path

import numpy as np
import pandas as pd

from ..data.store import BarStore
from .engine import run_orders
from .registry import all_variants, config_hash, register
from .rotation import rotation_weeks
from .rules import atr, orders_for
from .run import load_config, universe
from .split import claim_holdout, holdout_start, load_dev, load_full
from .stats import bootstrap_ci, cluster_bootstrap_ci, deflated_sharpe, pbo_cscv, sharpe

ROOT = Path(__file__).resolve().parents[2]
CRITERIA = json.loads((ROOT / "validation" / "criteria.json").read_text())
OUT = ROOT / "backtests" / "validation"
UNTESTABLE = {"edge_breakout_score": "no 'Primed' signals can be rebuilt from the available history (see BACKTEST.md)"}
SKIP_KEYS = {"rule", "source", "window", "valid_until"}


# ---------------------------------------------------------------- variants
def nearby(cfg: dict) -> list:
    """Each numeric parameter moved to x0.75 and x1.25, one at a time (Stoch RSI levels +/-5 points)."""
    out = []

    def bump(path, val, new):
        c = copy.deepcopy(cfg)
        node = c
        for k in path[:-1]:
            node = node[k]
        node[path[-1]] = new
        c["version"] = f"nearby {'.'.join(map(str, path))}={new}"
        out.append(c)

    def walk(node, path):
        items = node.items() if isinstance(node, dict) else enumerate(node)
        for k, v in items:
            if k in SKIP_KEYS or k == "size" or isinstance(v, bool):
                continue
            if isinstance(v, (dict, list)):
                walk(v, path + [k])
            elif isinstance(v, (int, float)):
                news = [v - 5, v + 5] if k in ("low", "high") else [v * 0.75, v * 1.25]
                for nv in news:
                    as_int = isinstance(v, int) and k != "r"  # targets in R are continuous
                    nv = max(1, int(round(nv))) if as_int else round(float(nv), 4)
                    if nv != v:
                        bump(path + [k], v, nv)
    for part in ("entry", "stop", "targets", "exit"):
        walk(cfg[part], [part])
    seen, uniq = set(), []
    for c in out:
        h = config_hash(c)
        if h not in seen:
            seen.add(h)
            uniq.append(c)
    return uniq


# ---------------------------------------------------------------- running
def _data(cfg, store, full=False):
    out = {}
    for s in universe(cfg["universe"]):
        df = load_full(s, cfg["timeframe"], store) if full else load_dev(s, cfg["timeframe"], store)
        if cfg["timeframe"] in ("15m", "1h"):
            df = df[df["Session"] == "regular"]
        if len(df) > 60:
            out[s] = df
    return out


def trades_for(cfg: dict, data: dict, delay: int = 0, since: pd.Timestamp | None = None) -> pd.DataFrame:
    rows = []
    for sym, df in data.items():
        a = atr(df)
        orders = orders_for(df, cfg)
        if since is not None:
            first = int(df.index.searchsorted(since))
            orders = [o for o in orders if o["i"] >= first]
        for o in orders:
            o["atr"] = float(a[o["i"]]) if not np.isnan(a[o["i"]]) else None
        rows += run_orders(df, orders, cfg["targets"], sym, cfg["id"], tuple(cfg["costs"]), delay=delay)
    return pd.DataFrame(rows)


def rotation_series(cfg, store, full=False, delay=0, since=None) -> pd.DataFrame:
    load = load_full if full else load_dev
    frames = {s: load(s, "1w", store) for s in universe(cfg["universe"])}
    t, _, _ = rotation_weeks(cfg, frames, load("QQQ", "1w", store), delay=delay)
    if since is not None and len(t):
        t = t[t["week"] >= since]
    if len(t):
        t = t.assign(excess=t["net"] - t["qqq"], excess_gross=t["gross"] - t["qqq"])
    return t


def groups(cfg: dict, t: pd.DataFrame) -> dict:
    if cfg["entry"]["rule"] == "rotation":
        return {"stocks (portfolio)": t}
    if t.empty:
        return {}
    if cfg["universe"] == "nasdaq100":
        return {"QQQ": t[t["symbol"] == "QQQ"], "stocks": t[t["symbol"] != "QQQ"]}
    return {"stocks": t}


def _metric(cfg, g) -> np.ndarray:
    return (g["excess"] if cfg["entry"]["rule"] == "rotation" else g["net_r_shares"]).to_numpy(float)


def _days(cfg, g: pd.DataFrame) -> np.ndarray:
    """Cluster key per trade: the New York date of the signal (the week for the rotation)."""
    if cfg["entry"]["rule"] == "rotation":
        return pd.to_datetime(g["week"]).dt.strftime("%Y-%m-%d").to_numpy()
    ts = pd.to_datetime(g["signal_time"], utc=True)
    if cfg["timeframe"] in ("1d", "1w"):
        return ts.dt.strftime("%Y-%m-%d").to_numpy()  # daily bars are stamped with their date at 00:00 UTC
    return ts.dt.tz_convert("America/New_York").dt.strftime("%Y-%m-%d").to_numpy()


def _daily_series(cfg, g: pd.DataFrame) -> np.ndarray:
    """Mean result per signal day: one observation per day for the Sharpe / Deflated Sharpe."""
    if g.empty:
        return np.array([])
    return pd.Series(_metric(cfg, g)).groupby(_days(cfg, g)).mean().to_numpy()


def _monthly(cfg, t: pd.DataFrame) -> pd.Series:
    if t.empty:
        return pd.Series(dtype=float)
    if cfg["entry"]["rule"] == "rotation":
        s = t.set_index(pd.DatetimeIndex(t["week"]))["excess"]
    else:
        s = t.set_index(pd.DatetimeIndex(pd.to_datetime(t["exit_time"], utc=True)))["net_r_shares"]
    s.index = s.index.tz_localize(None) if s.index.tz is not None else s.index
    return s.resample("ME").sum()


def _folds(cfg, t, k=5) -> list:
    if t.empty:
        return []
    col = "week" if cfg["entry"]["rule"] == "rotation" else "signal_time"
    tt = pd.to_datetime(t[col], utc=True)
    edges = pd.date_range(tt.min(), tt.max(), periods=k + 1)
    out = []
    for a, b in zip(edges[:-1], edges[1:]):
        g = t[(tt >= a) & ((tt < b) | (b == edges[-1]))]
        r = _metric(cfg, g)
        out.append({"from": str(a)[:10], "to": str(b)[:10], "n": int(len(r)), "expectancy": float(r.mean()) if len(r) else None})
    return out


# ---------------------------------------------------------------- dev steps
MIN_RISK_ATR = 0.1


def delay_check(cfg: dict, dl: pd.DataFrame) -> dict:
    """Entry one bar later. A late fill can land almost on the stop; with a near-zero risk the cost in
    R explodes (one trade scored -24,659R). Nobody would take a trade with a stop under 0.1 ATR away, so
    those are left out and counted."""
    out = {}
    for g, x in groups(cfg, dl).items():
        dropped = 0
        if "risk_atr" in x and len(x):
            keep = x["risk_atr"].isna() | (x["risk_atr"] >= MIN_RISK_ATR)
            dropped = int((~keep).sum())
            x = x[keep]
        r = _metric(cfg, x) if len(x) else np.array([])
        out[g] = {"n": int(len(r)), "expectancy": float(r.mean()) if len(r) else None,
                  "median": float(np.median(r)) if len(r) else None, "dropped_tiny_risk": dropped}
    return out
def dev_checks(cfg: dict, store: BarStore) -> dict:
    rot = cfg["entry"]["rule"] == "rotation"
    data = None if rot else _data(cfg, store)
    run = (lambda c, d=0: rotation_series(c, store, delay=d)) if rot else (lambda c, d=0: trades_for(c, data, d))
    base = run(cfg)
    res = {"setup": cfg["id"], "config_hash": config_hash(cfg), "folds": _folds(cfg, base)}
    res["folds_positive"] = sum(1 for f in res["folds"] if (f["expectancy"] or 0) > 0)
    res["delay1"] = delay_check(cfg, run(cfg, 1))
    res["base"] = {g: {"n": int(len(x)), "expectancy": float(_metric(cfg, x).mean()) if len(x) else None} for g, x in groups(cfg, base).items()}
    variants = [("base", base)]
    vrows = []
    for v in nearby(cfg):
        t = run(v)
        r = _metric(cfg, t) if len(t) else np.array([])
        register(v, {"trades": int(len(t)), "net_shares": float(r.mean()) if len(r) else None})
        variants.append((v["version"], t))
        vrows.append({"variant": v["version"], "n": int(len(r)), "expectancy": float(r.mean()) if len(r) else None})
    res["nearby"] = vrows
    res["nearby_positive"] = sum(1 for v in vrows if (v["expectancy"] or 0) > 0)
    res["pbo"], res["variant_sharpes"] = {}, {}
    for gname in groups(cfg, base):
        series, sharpes = {}, []
        for name, t in variants:
            g = groups(cfg, t).get(gname, pd.DataFrame())
            m = _monthly(cfg, g)
            key = tuple(np.round(m.to_numpy(), 10))
            if key not in {tuple(np.round(x.to_numpy(), 10)) for x in series.values()}:  # drop exact duplicates
                series[name] = m
            d = _daily_series(cfg, g)
            if len(d) > 2:
                sharpes.append(sharpe(d))
        res["pbo"][gname] = pbo_cscv(pd.DataFrame(series).fillna(0.0).to_numpy(), CRITERIA["pbo"]["blocks"])
        res["variant_sharpes"][gname] = sharpes
    return res


# ---------------------------------------------------------------- holdout step
def _regimes(store: BarStore) -> tuple:
    q = store.load("QQQ", "1d")
    c = q["Close"]
    sma = c.rolling(200).mean()
    vol = np.log(c).diff().rolling(20).std() * math.sqrt(252)
    cut = holdout_start("1d", store)
    thr = float(vol[vol.index < cut].quantile(2 / 3))
    reg = pd.DataFrame({"bull": c > sma, "high_vol": vol > thr}).shift(1)  # known at the previous close
    reg.index = pd.DatetimeIndex(reg.index.date)
    return reg, thr


def holdout_checks(cfg: dict, store: BarStore, dev: dict, force: bool = False, var_trials: float = 0.0) -> dict:
    rot = cfg["entry"]["rule"] == "rotation"
    tf = cfg["timeframe"]
    cut = holdout_start(tf, store)
    claim_holdout(cfg["id"], config_hash(cfg), tf, force)  # logged before any holdout bar is read
    if rot:
        t = rotation_series(cfg, store, full=True, since=cut)
    else:
        t = trades_for(cfg, _data(cfg, store, full=True), since=cut)
    r_all = _metric(cfg, t) if len(t) else np.array([])
    register(cfg, {"trades": int(len(t)), "net_shares": float(r_all.mean()) if len(r_all) else None,
                   "data_from": str(cut)}, holdout_used=1)
    n_trials = all_variants()
    reg, thr = _regimes(store)
    out = {"setup": cfg["id"], "config_hash": config_hash(cfg), "holdout_start": str(cut), "n_trials": n_trials,
           "high_vol_threshold": thr, "groups": {}}
    crit = CRITERIA["approved_requires_all"]
    for name, g in groups(cfg, t).items():
        r = _metric(cfg, g)
        row = {"n": int(len(r))}
        if len(r):
            days = _days(cfg, g)
            lo, hi = cluster_bootstrap_ci(r, days, crit["bootstrap"]["resamples"], crit["bootstrap"]["confidence"])
            ilo, ihi = bootstrap_ci(r, 5000, 0.95)
            cost = (g["cost"] if rot else g["gross_r"] - g["net_r_shares"]).to_numpy(float)
            dsr = deflated_sharpe(_daily_series(cfg, g), n_trials, var_trials)
            row.update({"expectancy": float(r.mean()), "ci": [lo, hi], "iid_ci": [ilo, ihi], "days": int(len(set(days))),
                        "win_rate": float((r > 0).mean() * 100),
                        "dsr": dsr, "costs_doubled": float((r - cost).mean()),
                        "without_best5": float(np.sort(r)[:-5].mean()) if len(r) > 5 else None})
            if not rot and "net_r_us100_cfd_est" in g and name == "QQQ":
                row["cfd_est_expectancy"] = float(g["net_r_us100_cfd_est"].mean())
            rg = reg.reindex(pd.DatetimeIndex(pd.to_datetime(days)), method="ffill")
            row["regimes"] = {}
            for label, mask in (("bull", rg["bull"].to_numpy() == True), ("bear", rg["bull"].to_numpy() == False),  # noqa: E712
                                ("high_vol", rg["high_vol"].to_numpy() == True)):  # noqa: E712
                x = r[mask]
                row["regimes"][label] = {"n": int(len(x)), "expectancy": float(x.mean()) if len(x) else None}
        row["label"], row["checks"] = label_group(cfg, name, row, dev)
        out["groups"][name] = row
    return out


def label_group(cfg: dict, name: str, row: dict, dev: dict) -> tuple:
    crit = CRITERIA["approved_requires_all"]
    rot = cfg["entry"]["rule"] == "rotation"
    need = crit["min_holdout_weeks_portfolio"] if rot else crit["min_holdout_trades"]
    pbo = ((dev.get("pbo") or {}).get(name) or {}).get("pbo")
    dsr = ((row.get("dsr") or {}).get("dsr"))
    checks = {
        "sample": (row["n"] >= need, f"{row['n']} {'weeks' if rot else 'trades'} (need {need})"),
        "bootstrap_lower_above_0": (bool(row.get("ci")) and row["ci"][0] > 0, f"95% CI {row.get('ci')}"),
        "deflated_sharpe": (dsr is not None and dsr >= crit["deflated_sharpe_min"], f"DSR {dsr}"),
        "pbo": (pbo is not None and pbo < crit["pbo_max"], f"PBO {pbo}"),
        "costs_doubled": ((row.get("costs_doubled") or -1) > 0, f"{row.get('costs_doubled')}"),
        # QQQ stands in for the US Tech 100 CFD: it must also pay with the (estimated) CFD costs
        "cfd_costs": (name != "QQQ" or (row.get("cfd_est_expectancy") or -1) > 0, f"{row.get('cfd_est_expectancy')}"),
        "not_survivorship_biased": (name == "QQQ", "QQQ" if name == "QQQ" else "today's Nasdaq-100 stocks: capped at Watch"),
    }
    if all(ok for ok, _ in checks.values()):
        label = "Approved"
    elif (row.get("expectancy") or 0) > 0:
        label = "Watch"
    else:
        label = "Rejected"
    return label, {k: {"pass": bool(ok), "value": v} for k, (ok, v) in checks.items()}


# ---------------------------------------------------------------- driver
def setups() -> list:
    return [load_config(p) for p in sorted((ROOT / "setups").glob("*.json"))]


def run_dev(store: BarStore | None = None) -> dict:
    store = store or BarStore()
    out = {}
    for cfg in setups():
        if cfg["id"] in UNTESTABLE:
            continue
        t0 = time.time()
        out[cfg["id"]] = dev_checks(cfg, store)
        print(f"dev {cfg['id']:<26} folds+ {out[cfg['id']]['folds_positive']}/5  nearby+ {out[cfg['id']]['nearby_positive']}/"
              f"{len(out[cfg['id']]['nearby'])}  PBO " + ", ".join(f"{g} {v.get('pbo')}" for g, v in out[cfg['id']]['pbo'].items()) +
              f"  ({time.time() - t0:.0f}s)", flush=True)
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "dev.json").write_text(json.dumps(out, indent=1, default=str) + "\n")
    return out


def run_holdout(force: bool = False, store: BarStore | None = None) -> dict:
    store = store or BarStore()
    dev = json.loads((OUT / "dev.json").read_text())
    pooled = [s for d in dev.values() for lst in (d.get("variant_sharpes") or {}).values() for s in lst]
    var_trials = float(np.var(pooled, ddof=1)) if len(pooled) > 1 else 0.0  # spread of every trial, all setups
    out = {"_meta": {"var_trials": var_trials, "trials_in_variance": len(pooled)}}
    for cfg in setups():
        if cfg["id"] in UNTESTABLE:
            out[cfg["id"]] = {"setup": cfg["id"], "untestable": UNTESTABLE[cfg["id"]], "groups": {}}
            continue
        out[cfg["id"]] = holdout_checks(cfg, store, dev[cfg["id"]], force, var_trials)
        print(f"holdout {cfg['id']:<24} " + "  ".join(f"{g}: {v['label']} n={v['n']} E={v.get('expectancy')}"
                                                     for g, v in out[cfg["id"]]["groups"].items()), flush=True)
    (OUT / "holdout.json").write_text(json.dumps(out, indent=1, default=str) + "\n")
    return out

"""Run a setup on the development data and write its trades, summary and registry entry."""
from __future__ import annotations

import json
import time
from pathlib import Path

import numpy as np
import pandas as pd

from ..data.store import BarStore
from ..data.universe import NASDAQ100_LIQUID
from ..journal.stats import summarise
from .baselines import buy_and_hold, percentile, random_entries
from .engine import run_orders
from .registry import config_hash, register
from .rules import atr, orders_for
from .split import holdout_start, load_dev

ROOT = Path(__file__).resolve().parents[2]
RUNS = ROOT / "backtests" / "runs"
REQUIRED = ("id", "timeframe", "hypothesis", "direction", "entry", "stop", "targets", "exit", "universe", "costs")


def load_config(path) -> dict:
    cfg = json.loads(Path(path).read_text())
    missing = [k for k in REQUIRED if k not in cfg]
    if missing:
        raise ValueError(f"{path}: missing {missing}")
    if cfg["targets"] and abs(sum(t["size"] for t in cfg["targets"]) - 1) > 1e-9:
        raise ValueError(f"{path}: target sizes must add up to 1")
    return cfg


def universe(name: str) -> list:
    from ..scan import INVEST_UNIVERSE
    if name == "nasdaq100":
        return ["QQQ"] + NASDAQ100_LIQUID
    if name == "nasdaq100_current":  # every current member (backtests/universe/nasdaq100_current.csv, Phase 4)
        f = ROOT / "backtests" / "universe" / "nasdaq100_current.csv"
        return list(pd.read_csv(f)["ticker"]) if f.exists() else list(NASDAQ100_LIQUID)
    if name == "us_large_frozen":  # pooled pullback forward test: S&P 500 + Nasdaq-100, liquid, frozen at registration
        f = ROOT / "backtests" / "universe" / "us_large_frozen.csv"
        if not f.exists():
            raise ValueError("backtests/universe/us_large_frozen.csv is missing (python -m quantscreen.data.sp500 freeze)")
        return list(pd.read_csv(f)["ticker"])
    if name in ("us_broad", "commodities"):  # historic study: S&P 1500 + Nasdaq-100 today's members; Yahoo continuous futures
        from ..data import sp500 as sp
        if name == "commodities":
            return list(sp.COMMODITIES)
        names = []
        for f in (sp.SP500, sp.SP400, sp.SP600, ROOT / "backtests" / "universe" / "nasdaq100_current.csv"):
            names += list(pd.read_csv(f)["ticker"]) if f.exists() else []
        return list(dict.fromkeys(names))
    if name == "us_index_etfs":  # index forward tests (validation/forward_indices.json): S&P 500, Dow, Russell 2000 ETFs
        return ["SPY", "DIA", "IWM"]
    if name == "nasdaq100_stocks":
        return list(NASDAQ100_LIQUID)
    if name == "nasdaq100_stocks+invest":
        return list(dict.fromkeys(NASDAQ100_LIQUID + INVEST_UNIVERSE))
    raise ValueError(f"Unknown universe {name}")


def dev_data(cfg: dict, store: BarStore) -> dict:
    out = {}
    for s in universe(cfg["universe"]):
        df = load_dev(s, cfg["timeframe"], store)
        if cfg["timeframe"] in ("15m", "1h"):
            df = df[df["Session"] == "regular"]
        if len(df) > 60:
            out[s] = df
    return out


def _stats(r) -> dict:
    s = summarise(np.asarray(r, float))
    return {k: (round(v, 4) if isinstance(v, float) else v) for k, v in s.items()}


def run_setup(cfg: dict, store: BarStore | None = None, reps: int = 200) -> dict:
    store = store or BarStore()
    if cfg["entry"]["rule"] == "rotation":
        from .rotation import run_rotation
        return run_rotation(cfg, store, reps)
    if cfg["entry"]["rule"] == "edge_breakout":
        from .breakout_score import run_breakout_score
        return run_breakout_score(cfg, store)
    data = dev_data(cfg, store)
    all_trades, n_orders = [], 0
    for sym, df in data.items():
        orders = orders_for(df, cfg)
        a = atr(df)
        for od in orders:
            od["atr"] = float(a[od["i"]]) if not np.isnan(a[od["i"]]) else None
        n_orders += len(orders)
        all_trades += run_orders(df, orders, cfg["targets"], sym, cfg["id"], tuple(cfg["costs"]))
    t = pd.DataFrame(all_trades)
    res = summarise_trades(cfg, t, data, store)
    res["orders"] = n_orders
    if not t.empty:
        rnd = random_entries(data, cfg, t, reps)
        res["random"] = {k: v for k, v in rnd.items() if not k.endswith("_dist")}
        res["random"]["pctl_gross"] = percentile(t["gross_r"].mean(), rnd.get("gross_dist", []))
        for p in cfg["costs"]:
            res["random"][f"pctl_net_{p}"] = percentile(t.loc[t["symbol"].isin(data), f"net_r_{p}"].mean(), rnd.get(f"net_{p}_dist", []))
        hold = int(max(1, (t["exit_i"] - t["fill_i"] + 1).median()))
        bh = buy_and_hold(data, hold)
        res["buy_hold"] = {k: v for k, v in bh.items() if k != "per_symbol"}
        res["buy_hold"]["hold_bars"] = hold
    return save(cfg, res, t)


def summarise_trades(cfg: dict, t: pd.DataFrame, data: dict, store: BarStore) -> dict:
    res = {"setup": cfg["id"], "timeframe": cfg["timeframe"], "hypothesis": cfg["hypothesis"], "config_hash": config_hash(cfg),
           "symbols": len(data), "holdout_start": str(holdout_start(cfg["timeframe"], store)),
           "data_from": str(min(df.index[0] for df in data.values())) if data else None,
           "data_to": str(max(df.index[-1] for df in data.values())) if data else None, "trades": int(len(t))}
    if t.empty:
        return res
    t = t.sort_values("exit_time")
    res["gross"] = _stats(t["gross_r"])
    for p in cfg["costs"]:
        sub = t[t[f"net_r_{p}"].notna()]
        if p == "us100_cfd_est":
            sub = sub[sub["symbol"] == "QQQ"]
        res[f"net_{p}"] = _stats(sub[f"net_r_{p}"])
    res["by_market"] = []
    groups = [("QQQ", t[t["symbol"] == "QQQ"]), ("stocks (pooled)", t[t["symbol"] != "QQQ"])]
    for name, g in groups:
        if len(g):
            row = {"market": name, "trades": len(g), "gross": _stats(g["gross_r"]), "net_shares": _stats(g["net_r_shares"])}
            if "net_r_us100_cfd_est" in g and name == "QQQ":
                row["net_us100_cfd_est"] = _stats(g["net_r_us100_cfd_est"])
            res["by_market"].append(row)
    res["by_side"] = [{"side": s, "trades": len(g), "net_shares": _stats(g["net_r_shares"])} for s, g in t.groupby("side")]
    res["exit_reasons"] = t["exit_reason"].value_counts().to_dict()
    res["expectancy"] = {"gross": res["gross"]["expectancy"], "shares": (res.get("net_shares") or {}).get("expectancy"),
                         "cfd": (res.get("net_us100_cfd_est") or {}).get("expectancy")}
    return res


def save(cfg: dict, res: dict, trades: pd.DataFrame | None) -> dict:
    e = res.get("expectancy") or {}
    run_id = register(cfg, {"data_from": res.get("data_from"), "data_to": res.get("data_to"), "trades": res.get("trades"),
                            "gross_expectancy": e.get("gross"), "net_shares": e.get("shares"), "net_us100_cfd_est": e.get("cfd")})
    res["run_id"] = run_id
    res["run_at"] = time.strftime("%Y-%m-%d %H:%M:%S")
    d = RUNS / cfg["id"] / run_id
    d.mkdir(parents=True, exist_ok=True)
    if trades is not None and not trades.empty:
        trades.to_csv(d / "trades.csv", index=False)
    if trades is not None and not trades.empty and "symbol" in trades and "gross_r" in trades:
        per = []
        for sym, g in trades.groupby("symbol"):
            row = {"setup": cfg["id"], "timeframe": cfg["timeframe"], "market": sym, "trades": len(g)}
            for col, label in [("gross_r", "gross")] + [(f"net_r_{p}", f"net_{p}") for p in cfg["costs"]]:
                s = summarise(g[col].dropna().to_numpy())
                for k in ("win_rate", "expectancy", "avg_win", "avg_loss", "profit_factor", "max_drawdown", "longest_losing_streak"):
                    row[f"{label}_{k}"] = s.get(k)
            per.append(row)
        pd.DataFrame(per).to_csv(d / "summary.csv", index=False)
    (d / "result.json").write_text(json.dumps(res, indent=1, default=str) + "\n")
    return res

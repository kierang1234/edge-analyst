"""Backtest the user's rulebook (registry amendment 2): every U as written, the Part D exit / stop menus, and the core-model ablation.

python -m research.rulebook.run [--only U1,U19] [--markets QQQ,SPY,GLD] [--out research/results/2026-11-29]
Writes rulebook/trades_<market>.csv.gz (every trade of every run, with the blocks that fired) and rulebook/runs.json.
"""
from __future__ import annotations

import argparse
import json
import time
import warnings
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd

warnings.filterwarnings("ignore")

from research.harness import sim as SIM  # noqa: E402
from research.rulebook import core as K  # noqa: E402
from research.rulebook.ctx import PARTNER, Ctx  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
EXITS = ("mine", "r2", "r3", "trail", "opp")
STOPS = ("atr1", "atr2", "atr3")
ONE_MIN = ("U1", "U2", "U3", "U4", "U8")
MARKETS = {"U6": ("SPY",), "U7": ("SPY", "QQQ"), "U19": ("QQQ", "SPY", "GLD")}
DEFAULT_EXIT = {"U7": "opp", "U16": "opp", "U17": "r2", "U18": "r2"}


def runs_for(u: str) -> list:
    """(run id, variant) for one U: as written, the exit menu, the stop menu, 1m where the notes execute there."""
    base = {"exit": DEFAULT_EXIT.get(u, "mine"), "stop": "rule"}
    out = [("as_written", base)]
    out += [(f"exit_{e}", {**base, "exit": e}) for e in EXITS if e != base["exit"]]
    out += [(f"stop_{s}", {**base, "stop": s}) for s in STOPS]
    if u in ONE_MIN:
        out.append(("tf_1m", {**base, "tf": "1m"}))
    if u in ("U9", "U19"):
        out.append(("entry_5m", {**base, "entry": "5m"}))
    if u == "U2":
        out.append(("entry_ob_mid", {**base, "entry": "ob_mid"}))
    if u == "U3":
        out.append(("entry_fvg_ce", {**base, "entry": "fvg_ce"}))
    if u == "U10":
        out.append(("trade_leader", {**base, "trade": "leader"}))
    if u == "U14":
        out += [("entry_ce", {**base, "entry": "ce"}), ("stop_run_start", {**base, "stop14": "run"})]
    if u == "U15":
        out.append(("profile_ab", {**base, "profile": True}))
    if u == "U17":
        out += [("stop_mid", {**base, "stop17": "mid"}), ("exit_mine", {**base, "exit": "mine"})]
    return out


ABLATION = [("core", {}), ("entry_ob_edge", {"entry": "ob_edge"}), ("entry_ob_mid", {"entry": "ob_mid"}), ("entry_fvg_edge", {"entry": "fvg_edge"}),
            ("entry_fvg_ce", {"entry": "fvg_ce"}), ("entry_eq", {"entry": "eq"})] + \
           [(f"+{f}", {"filters": (f,)}) for f in ("discount", "bias", "htf", "smt", "windows", "pressure", "news")] + \
           [(f"source_{s}", {"kinds": (s,)}) for s in ("session", "pdhl", "htf", "equal")]


def contexts(symbol: str, need_1m: bool) -> dict:
    cx = {"5m": Ctx(symbol, "5m")}
    for tf in ("15m", "30m", "1h"):
        try:
            cx[tf] = Ctx(symbol, tf)
        except Exception as e:  # noqa: BLE001
            print(symbol, tf, type(e).__name__, e)
    if need_1m:
        cx["1m"] = Ctx(symbol, "1m")
    if symbol in PARTNER:
        cx["partner"] = Ctx(PARTNER[symbol], "5m")
    for c in list(cx.values()):
        c.df["atr_bar"] = c.a
    return cx


def simulate(cx: dict, orders: list, symbol: str) -> pd.DataFrame:
    rows = []
    by = {}
    for od in orders:
        by.setdefault(od["frame"], []).append({**od, "keep": ("meta",)})
    for tf, ods in by.items():
        c = cx[tf]
        delay = 1 if tf in ("1m", "5m") else 0
        rows += SIM.run(c.df, ods, symbol, delay=delay, atr_col="atr_bar")
    if not rows:
        return pd.DataFrame()
    t = pd.DataFrame(rows)
    t = t[t["exit_reason"] != "end_of_data"]
    t = SIM.add_costs(t)
    t = SIM.add_costs(t, 1.5, 1.5, "net_r_stress")
    return t


def market_job(job) -> tuple:
    symbol, only = job
    t0 = time.time()
    us = [u for u in K.STRATEGIES if (not only or u in only) and symbol in MARKETS.get(u, ("QQQ", "SPY"))]
    cx = contexts(symbol, need_1m=any(u in ONE_MIN + ("U5", "U9", "U19") for u in us))
    print(f"{symbol}: contexts ready ({time.time() - t0:.0f}s)", flush=True)
    frames, log = [], []
    for u in us:
        for rid, v in runs_for(u):
            try:
                t = simulate(cx, K.STRATEGIES[u](cx, v), symbol)
            except Exception as e:  # noqa: BLE001
                log.append({"u": u, "run": rid, "error": f"{type(e).__name__}: {e}"})
                print(symbol, u, rid, type(e).__name__, e, flush=True)
                continue
            log.append({"u": u, "run": rid, "trades": int(len(t))})
            if len(t):
                frames.append(t.assign(strategy=u, run=rid, market=symbol))
    if (not only or "U1" in only) and symbol in ("QQQ", "SPY"):
        for rid, extra in ABLATION:
            v = {"exit": "mine", "stop": "rule", **extra}
            mode = v.pop("entry", "bos")
            t = simulate(cx, K.sweep_bos(cx, v, mode, kinds=v.get("kinds", ("session", "htf", "pdhl", "equal"))), symbol)
            log.append({"u": "ABL", "run": rid, "trades": int(len(t))})
            if len(t):
                frames.append(t.assign(strategy="ABL", run=rid, market=symbol))
    out = pd.concat(frames, ignore_index=True) if frames else pd.DataFrame()
    print(f"{symbol}: {len(out)} trades over {len(log)} runs ({time.time() - t0:.0f}s)", flush=True)
    return symbol, out, log


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--only")
    ap.add_argument("--markets", default="QQQ,SPY,GLD")
    ap.add_argument("--out", default=str(ROOT / "research" / "results" / "2026-11-29"))
    a = ap.parse_args(argv)
    only = set(a.only.split(",")) if a.only else None
    out = Path(a.out) / "rulebook"
    out.mkdir(parents=True, exist_ok=True)
    logs = {}
    mk = a.markets.split(",")
    with ProcessPoolExecutor(len(mk)) as ex:
        for symbol, t, log in ex.map(market_job, [(m, only) for m in mk]):
            logs[symbol] = log
            f = out / f"trades_{symbol}.csv.gz"
            if len(t):
                t["meta"] = t["meta"].map(lambda m: json.dumps(m, default=float))
                t = t.drop(columns=[c for c in t.columns if c.endswith("_i")])
            if only and f.exists():  # a partial rerun replaces only its own strategies
                old = pd.read_csv(f)
                old = old[~old["strategy"].isin(only | ({"ABL"} if "U1" in only else set()))]
                t = pd.concat([old, t], ignore_index=True) if len(t) else old
            if len(t):
                t.to_csv(f, index=False)
    rj = out / "runs.json"
    prev = json.loads(rj.read_text())["logs"] if (only and rj.exists()) else {}
    for m, lg in logs.items():
        prev[m] = [x for x in prev.get(m, []) if x["u"] not in (only or set())] + lg
    rj.write_text(json.dumps({"built": str(pd.Timestamp.now(tz="UTC"))[:16], "logs": prev}, indent=1))


if __name__ == "__main__":
    main()

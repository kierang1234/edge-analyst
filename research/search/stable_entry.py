"""Strategy search round 18: X1801 (setups/search/X1801_v1.json, committed before this ran).

The live decision engine's LONG / SHORT cards on the 8 CFD proxies (development years only, before 2024-01-01), rebuilt at the
times the 1 Dec replay (reports/20261201-2159/calls.csv.gz) logged them, then simulated six ways:
entry as_is / stable x stop as_is / atr1 / atr1_5. Same fill and cost code as the replay (edge.replay.simulate).

python research/search/stable_entry.py [--workers 7] [--only SPY]
Writes research/search/round18.json, X1801_trades.csv.gz (gitignored? no: small, committed), appends the cell to ledger.csv, rewrites SEARCH.md.
"""
from __future__ import annotations

import argparse
import copy
import csv
import importlib.util
import json
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
HERE = ROOT / "research" / "search"
SPEC = json.loads((ROOT / "setups" / "search" / "X1801_v1.json").read_text())
RUN = "20261201-2159"
_s = importlib.util.spec_from_file_location("search_run", HERE / "run.py")
SR = importlib.util.module_from_spec(_s)
_s.loader.exec_module(SR)
DEV_END = SR.DEV_END
ENTRIES, STOPS = SPEC["menu"]["entry"], SPEC["menu"]["stop"]
STOP_K = {"as_is": None, "atr1": 1.0, "atr1_5": 1.5}
SE = SPEC["stable_entry"]


def variant_card(card: dict, stop_kind: str) -> dict | None:
    """The card with the variant's stop and targets (entry unchanged)."""
    k = STOP_K[stop_kind]
    if k is None:
        return card
    A = float((card.get("volatility") or {}).get("atr") or 0.0)
    if A <= 0:
        return None
    c = copy.deepcopy(card)
    side = 1 if c["side"] == "long" else -1
    e, st = c["entry"]["price"], c["stop"]["price"]
    st = min(st, e - k * A) if side > 0 else max(st, e + k * A)
    r = abs(e - st)
    c["stop"]["price"] = st
    c["targets"] = [{"price": e + side * r}, {"price": e + side * 2 * r}]
    return c


def stable_fill_bar(card: dict, after: pd.DataFrame) -> int | None:
    """Index in `after` of the bar a stable-entry limit fills on, or None (no confirmation, ran away, or not filled in time).
    after[0] is the bar after the signal (the confirmation bar); the limit rests from after[1] for valid_bars bars."""
    side = 1 if card["side"] == "long" else -1
    e = card["entry"]["price"]
    r = abs(e - card["stop"]["price"])
    if len(after) < 2 or r <= 0:
        return None
    lim = SE["max_run_r"] * r
    c0 = float(after["Close"].iloc[0])
    if not (0 < side * (c0 - e) <= lim):  # next bar must close beyond the level, but not already run past it
        return None
    lo, hi, cl = (after[k].to_numpy(float) for k in ("Low", "High", "Close"))
    for j in range(1, min(1 + SE["valid_bars"], len(after))):
        if (side > 0 and lo[j] <= e) or (side < 0 and hi[j] >= e):
            return j
        if side * (cl[j] - e) > lim:  # ran away before a fill: cancelled
            return None
    return None


def _one(sym: str) -> dict:
    from quantscreen.edge import data as ed
    from quantscreen.edge.replay import WINDOW, _window, build_snapshot, decide, load_params, simulate
    from quantscreen.edge.run import _events
    from quantscreen.engine.decision import time_stop
    p = load_params()
    p1 = copy.deepcopy(p)
    p1["setups"]["entry_valid_bars"] = 1
    calls = pd.read_csv(ROOT / "reports" / RUN / "calls.csv.gz", usecols=["as_of", "symbol", "action", "setup_id"])
    calls = calls[(calls["symbol"] == sym) & calls["action"].isin(["LONG", "SHORT"])]
    calls = calls[pd.to_datetime(calls["as_of"], utc=True) < DEV_END]
    bars, ctx = ed.load(sym, derive_1h=True), ed.load_ctx(sym)
    t15, h1, d1 = bars["15m"], bars["1h"], bars["1d"]
    events = _events()
    ET = "America/New_York"
    rows, mism, busy = [], 0, {f"{a}|{b}": None for a in ENTRIES for b in STOPS}
    for at_s, setup in zip(calls["as_of"], calls["setup_id"]):
        at = pd.Timestamp(at_s)
        snapbars = {"15m": _window(t15, at, WINDOW["15m"], 15), "1h": _window(h1, at, WINDOW["1h"], 60),
                    "1d": d1[d1.index < at.tz_convert(ET).normalize()].iloc[-WINDOW["1d"] - 2:]}
        ctxb = {k: v[v.index < at.tz_convert(ET).normalize()].iloc[-WINDOW["ctx"] - 2:] for k, v in ctx.items()}
        try:
            snap = build_snapshot(sym, "trade", as_of=at, bars=snapbars, ctx_bars=ctxb, events=events, basis=0.0)
            card = decide(snap, p, edge={"setups": {}}, assume_edge=True)
        except Exception:
            continue
        if card["action"] not in ("LONG", "SHORT") or card.get("setup_id") != setup:
            mism += 1  # the card is rebuilt from the same code and data; a difference would mean the data changed
            if card["action"] not in ("LONG", "SHORT"):
                continue
        card["time_stop_utc"] = time_stop(snap, p)["at_utc"]
        after = t15[t15.index >= at]
        for ek in ENTRIES:
            for sk in STOPS:
                vid = f"{ek}|{sk}"
                if busy[vid] is not None and at < busy[vid]:
                    continue
                c = variant_card(card, sk)
                if c is None:
                    continue
                if ek == "as_is":
                    res = simulate(c, after, sym, p)
                else:
                    j = stable_fill_bar(c, after)
                    if j is None:
                        continue
                    c2 = copy.deepcopy(c)
                    c2["entry"] = {"type": "limit", "price": c["entry"]["price"], "zone": [c["entry"]["price"]] * 2}
                    res = simulate(c2, after.iloc[j:], sym, p1)
                if not res.get("filled"):
                    continue
                busy[vid] = pd.Timestamp(res["exit_utc"]) + pd.Timedelta(minutes=15)
                rows.append({"variant": vid, "symbol": sym, "setup_id": setup, "side": card["side"], "signal_time": at_s,
                             "fill_time": res["fill_utc"], "exit_time": res["exit_utc"], "gross_r": res["gross_r"], "net_r": res["net_r"],
                             "cost_r": res["cost_r"], "risk_atr": res["risk_points"] / float(card["volatility"]["atr"]) if card["volatility"].get("atr") else None,
                             "exit_reason": res["exit_reason"]})
    return {"symbol": sym, "rows": rows, "calls": int(len(calls)), "mismatch": mism}


def random_pctl(record: pd.DataFrame, n_draws: int = 2000) -> float | None:
    """Share of random-entry samples (the replay's own random baseline, development years, same size) the record beats."""
    rnd = pd.read_csv(ROOT / "reports" / RUN / "random.csv")
    rnd = rnd[pd.to_datetime(rnd["as_of"], utc=True) < DEV_END]["net_r"].to_numpy(float)
    if not len(record) or not len(rnd):
        return None
    rng = np.random.default_rng(18)
    means = rng.choice(rnd, size=(n_draws, len(record)), replace=True).mean(axis=1)
    return round(float((means < record["net_r"].mean()).mean() * 100), 1)


def main(workers: int, only=None):
    from quantscreen.book import walkforward as W
    syms = only or SPEC["groups"]["cfd_proxies"]["markets"]
    with ProcessPoolExecutor(min(workers, len(syms))) as ex:
        outs = list(ex.map(_one, syms))
    t = pd.DataFrame([r for o in outs for r in o["rows"]])
    t = t[pd.to_datetime(t["exit_time"], utc=True) < DEV_END]
    t.to_csv(HERE / "X1801_trades.csv.gz", index=False)
    by_var = {v: {"trades": int(len(x)), "gross_r": round(float(x["gross_r"].mean()), 4), "cost_r": round(float(x["cost_r"].mean()), 4),
                  "net_r": round(float(x["net_r"].mean()), 4), "won_pct": round(float((x["net_r"] > 0).mean() * 100), 1),
                  "median_risk_atr": round(float(x["risk_atr"].median()), 2)} for v, x in t.groupby("variant")}
    if only:
        print(json.dumps(by_var, indent=1))
        return
    n_cells = SR.ledger_count() + 1
    conf = 1 - 0.05 / n_cells
    first = pd.to_datetime(t["signal_time"], utc=True).min()
    record, picks = W.walk(t, W.folds(True, first, DEV_END))
    s = SR.summary(record, conf)
    if len(record):
        s["cost_r"] = round(float(record["cost_r"].mean()), 4)
    pct = random_pctl(record) if len(record) else None
    fin = bool(s.get("trades", 0) >= 100 and s.get("ci_strict") and s["ci_strict"][0] > 0 and pct is not None and pct > 90)
    cell = {"id": SPEC["id"], "name": SPEC["name"], "group": "cfd_proxies", "timeframe": "15m", "record": s, "random_pctl": pct, "finalist": fin,
            "current_pick": W.current_pick(t, DEV_END), "picks": picks,
            "by_market": {m: SR.summary(x, 0.95) for m, x in record.groupby("symbol")} if len(record) else {},
            "all_history_dev": by_var,
            "rebuild_check": {o["symbol"]: {"calls": o["calls"], "mismatch": o["mismatch"]} for o in outs}}
    res = {"round": 18, "protocol": SR.PROTO["id"], "dev_end": SR.PROTO["dev_end"], "cells_in_search": n_cells, "strict_level": round(conf, 5),
           "built": str(pd.Timestamp.now(tz="UTC"))[:16], "cells": [cell]}
    (HERE / "round18.json").write_text(json.dumps(res, indent=1, default=str))
    with SR.LEDGER.open("a", newline="") as fh:
        csv.DictWriter(fh, fieldnames=["round", "id", "group", "trades", "net_r", "finalist"]).writerow(
            {"round": 18, "id": SPEC["id"], "group": "cfd_proxies", "trades": s.get("trades", 0), "net_r": s.get("net_r"), "finalist": fin})
    SR.write_md()
    print(json.dumps({"by_variant": by_var, "record": s, "random_pctl": pct, "finalist": fin, "rebuild": cell["rebuild_check"]}, indent=1, default=str))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--workers", type=int, default=7)
    ap.add_argument("--only", nargs="*", help="markets for a quick check; writes nothing")
    a = ap.parse_args()
    main(a.workers, a.only)

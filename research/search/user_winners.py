"""Strategy search round 20: X2001 (setups/search/X2001_v1.json, committed before this ran).

The live decision engine's LONG / SHORT cards on the 8 CFD proxies (development years only, before 2024-01-01), rebuilt at the
times the 1 Dec replay (reports/20261201-2159/calls.csv.gz) logged them, narrowed to the user's winning features (setups x window)
and simulated with three exits. Same fill and cost code as the replay (edge.replay.simulate).

python research/search/user_winners.py [--workers 7] [--only SPY]
Writes research/search/round20.json, X2001_trades.csv.gz (committed), appends the cell to ledger.csv, rewrites SEARCH.md.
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

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
HERE = ROOT / "research" / "search"
SPEC = json.loads((ROOT / "setups" / "search" / "X2001_v1.json").read_text())
RUN = "20261201-2159"
_s = importlib.util.spec_from_file_location("search_run", HERE / "run.py")
SR = importlib.util.module_from_spec(_s)
_s.loader.exec_module(SR)
DEV_END = SR.DEV_END
M = SPEC["menu"]
USER2 = {"level_break_retest_reentry", "range_reversion_reentry"}
QUICK = {"quick1r_75m": 1.0, "quick1_5r_75m": 1.5}
HOLD = pd.Timedelta(minutes=75)
ET = "America/New_York"


def in_setups(setup: str, kind: str) -> bool:
    return setup in USER2 if kind == "user2" else str(setup).endswith("_reentry")


def in_window(at: pd.Timestamp, kind: str) -> bool:
    if kind == "any":
        return True
    t = at.tz_convert(ET)
    m = t.hour * 60 + t.minute
    return 9 * 60 + 30 <= m < 11 * 60 + 30


def exit_card(card: dict, at: pd.Timestamp, kind: str) -> dict:
    """The card with the variant's exit (entry and stop unchanged)."""
    if kind == "as_is":
        return card
    c = copy.deepcopy(card)
    side = 1 if c["side"] == "long" else -1
    e, st = c["entry"]["price"], c["stop"]["price"]
    tgt = e + side * QUICK[kind] * abs(e - st)
    c["targets"] = [{"price": tgt}, {"price": tgt}]  # target 1 = target 2: all out at once
    c["time_stop_utc"] = str(min(pd.Timestamp(c["time_stop_utc"]), at + HOLD))
    return c


def _one(sym: str) -> dict:
    from quantscreen.edge import data as ed
    from quantscreen.edge.replay import WINDOW, _window, build_snapshot, decide, load_params, simulate
    from quantscreen.edge.run import _events
    from quantscreen.engine.decision import time_stop
    p = load_params()
    calls = pd.read_csv(ROOT / "reports" / RUN / "calls.csv.gz", usecols=["as_of", "symbol", "action", "setup_id"])
    calls = calls[(calls["symbol"] == sym) & calls["action"].isin(["LONG", "SHORT"])]
    calls = calls[(pd.to_datetime(calls["as_of"], utc=True) < DEV_END) & calls["setup_id"].astype(str).str.endswith("_reentry")]
    bars, ctx = ed.load(sym, derive_1h=True), ed.load_ctx(sym)
    t15, h1, d1 = bars["15m"], bars["1h"], bars["1d"]
    events = _events()
    vids = [f"{a}|{b}|{c}" for a in M["setups"] for b in M["window"] for c in M["exit"]]
    rows, mism, busy = [], 0, {v: None for v in vids}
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
            mism += 1
            if card["action"] not in ("LONG", "SHORT"):
                continue
        sid = card.get("setup_id") or setup
        card["time_stop_utc"] = time_stop(snap, p)["at_utc"]
        after = t15[t15.index >= at]
        for v in vids:
            sk, wk, xk = v.split("|")
            if not (in_setups(sid, sk) and in_window(at, wk)):
                continue
            if busy[v] is not None and at < busy[v]:
                continue
            res = simulate(exit_card(card, at, xk), after, sym, p)
            if not res.get("filled"):
                continue
            busy[v] = pd.Timestamp(res["exit_utc"]) + pd.Timedelta(minutes=15)
            rows.append({"variant": v, "symbol": sym, "setup_id": sid, "side": card["side"], "signal_time": at_s,
                         "fill_time": res["fill_utc"], "exit_time": res["exit_utc"], "gross_r": res["gross_r"], "net_r": res["net_r"],
                         "cost_r": res["cost_r"], "exit_reason": res["exit_reason"]})
    return {"symbol": sym, "rows": rows, "calls": int(len(calls)), "mismatch": mism}


def main(workers: int, only=None):
    from quantscreen.book import walkforward as W
    _r = importlib.util.spec_from_file_location("stable_entry", HERE / "stable_entry.py")
    SE = importlib.util.module_from_spec(_r)
    _r.loader.exec_module(SE)
    syms = only or SPEC["groups"]["cfd_proxies"]["markets"]
    with ProcessPoolExecutor(min(workers, len(syms))) as ex:
        outs = list(ex.map(_one, syms))
    t = pd.DataFrame([r for o in outs for r in o["rows"]])
    t = t[pd.to_datetime(t["exit_time"], utc=True) < DEV_END]
    by_var = {v: {"trades": int(len(x)), "gross_r": round(float(x["gross_r"].mean()), 4), "cost_r": round(float(x["cost_r"].mean()), 4),
                  "net_r": round(float(x["net_r"].mean()), 4), "won_pct": round(float((x["net_r"] > 0).mean() * 100), 1)}
              for v, x in t.groupby("variant")}
    if only:
        print(json.dumps(by_var, indent=1))
        return
    t.to_csv(HERE / "X2001_trades.csv.gz", index=False)
    n_cells = SR.ledger_count() + 1
    conf = 1 - 0.05 / n_cells
    first = pd.to_datetime(t["signal_time"], utc=True).min()
    record, picks = W.walk(t, W.folds(True, first, DEV_END))
    s = SR.summary(record, conf)
    if len(record):
        s["cost_r"] = round(float(record["cost_r"].mean()), 4)
    pct = SE.random_pctl(record) if len(record) else None
    fin = bool(s.get("trades", 0) >= 100 and s.get("ci_strict") and s["ci_strict"][0] > 0 and pct is not None and pct > 90)
    cell = {"id": SPEC["id"], "name": SPEC["name"], "group": "cfd_proxies", "timeframe": "15m", "record": s, "random_pctl": pct, "finalist": fin,
            "current_pick": W.current_pick(t, DEV_END), "picks": picks,
            "by_market": {m: SR.summary(x, 0.95) for m, x in record.groupby("symbol")} if len(record) else {},
            "all_history_dev": by_var,
            "rebuild_check": {o["symbol"]: {"calls": o["calls"], "mismatch": o["mismatch"]} for o in outs}}
    res = {"round": 20, "protocol": SR.PROTO["id"], "dev_end": SR.PROTO["dev_end"], "cells_in_search": n_cells, "strict_level": round(conf, 5),
           "built": str(pd.Timestamp.now(tz="UTC"))[:16], "cells": [cell]}
    (HERE / "round20.json").write_text(json.dumps(res, indent=1, default=str))
    with SR.LEDGER.open("a", newline="") as fh:
        csv.DictWriter(fh, fieldnames=["round", "id", "group", "trades", "net_r", "finalist"]).writerow(
            {"round": 20, "id": SPEC["id"], "group": "cfd_proxies", "trades": s.get("trades", 0), "net_r": s.get("net_r"), "finalist": fin})
    SR.write_md()
    print(json.dumps({"by_variant": by_var, "record": s, "random_pctl": pct, "finalist": fin, "rebuild": cell["rebuild_check"]}, indent=1, default=str))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--workers", type=int, default=7)
    ap.add_argument("--only", nargs="*", help="markets for a quick check; writes nothing")
    a = ap.parse_args()
    main(a.workers, a.only)

"""Short-term daily trial (research/forward_short.json and any later research/forward_short_*.json): frozen daily strategies on every
index market they were tested on, virtually traded until each is SIGNIFICANT, DROPPED or still TESTING at fixed checkpoints.

python -m research.forward_short [refresh] -> backtests/research/short_forward.json (+ frozen closed trades). Nightly in book.yml.
Virtual only: never a trade call. Between checkpoints every number is progress, not evidence."""
from __future__ import annotations

import json
import sys
import warnings
from pathlib import Path
from statistics import NormalDist

import numpy as np
import pandas as pd

warnings.filterwarnings("ignore")

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "backtests" / "research" / "short_forward.json"
FROZEN = ROOT / "backtests" / "research" / "forward" / "short_frozen.csv.gz"
KEY = ["strategy", "market", "signal_time"]
US = ("^GSPC", "^NDX", "^DJI", "^RUT")
RATE_FROM = "2015-01-01"  # the backtest trade rate behind each estimated date


def preregs() -> list:
    return [json.loads(f.read_text()) for f in sorted((ROOT / "research").glob("forward_short*.json"))]


def sim(sid: str, cell: dict, sym: str) -> pd.DataFrame:
    """Every trade (open ones too, exit_reason end_of_data) of one frozen strategy on one market, costs in net_r."""
    from research.batch2 import opex_week, pre_holiday
    from research.batch3 import high52
    from research.forward_best import _sim
    from research.replicate import FROZEN as RF
    from research.replicate import daily_strategy
    if sid in RF:
        t = daily_strategy(sid, sym, keep_open=True)
    elif sid == "N3":
        t = _sim("N3", sym)
    elif sid == "B2":
        t = opex_week(sym, False)
    elif sid == "C2":
        t = high52(sym)
    elif sid == "B1":
        t = pre_holiday(sym, "2d", "SPY") if sym in US else pd.DataFrame()
    elif sid == "D1":
        from research.batch4 import pre_holiday_own
        t = pre_holiday_own(sym)
    elif cell.get("lab"):  # a backtest-lab strategy (research/lab/strategies.py) with its frozen variant
        t = lab_sim(cell["lab"], cell["variant"], sym)
    elif cell.get("module"):  # a later cell: a research/strategies plug-in with its frozen variant
        t = plugin(cell["module"], cell["variant"], sym)
    else:
        raise KeyError(f"no simulator for {sid}")
    return t.assign(strategy=sid, market=sym) if len(t) else t


def plugin(module: str, variant: str, sym: str) -> pd.DataFrame:
    import importlib
    from research.harness import data as D
    from research.harness import sim as S
    mod = importlib.import_module(f"research.strategies.{module}")
    v = next(x for x in mod.grid() if x["id"] == variant)
    df = D.daily(sym)
    if df.empty or len(df) < 300:
        return pd.DataFrame()
    if hasattr(mod, "simulate"):
        rows = mod.simulate(df, v, sym)
    else:
        rows = []
        orders = []
        for sg in mod.signals(df, v, sym):
            st = mod.stops_targets(df, dict(sg), v)
            ex = mod.exits(df, dict(sg), v) if st else None
            if st:
                o = {**sg, **st, **(ex or {})}
                for k in ("_x", "_d", "_l", "_s"):
                    o.pop(k, None)
                orders.append(o)
        rows = S.run(df, orders, sym, atr_col="atr")
    t = pd.DataFrame(rows)
    return S.add_costs(t) if len(t) else t


def lab_sim(lab_id: str, variant: str, sym: str) -> pd.DataFrame:
    from research.harness import data as D
    from research.harness import sim as S
    from research.lab import strategies as L
    st = next(x for x in L.STRATS if x["id"] == lab_id)
    v = next(x for x in L.variants(st) if L.vid(x) == variant)
    df = D.daily(sym)
    if df.empty or len(df) < 300:
        return pd.DataFrame()
    t = pd.DataFrame(S.run(df, st["fn"](df, v, sym), sym, atr_col="atr"))
    return S.add_costs(t) if len(t) else t


def markets(pre: dict, cell: dict) -> list:
    ms = list(pre["markets"])
    return [m for m in ms if m in US] if str(cell.get("markets", "all")).startswith("US") else ms


def clustered(r: np.ndarray, days: np.ndarray, z: float) -> tuple:
    """Mean and the day-clustered normal interval (trades on one day move together)."""
    g = pd.DataFrame({"r": r, "d": days}).groupby("d")["r"].agg(["sum", "count"])
    n = g["count"].sum()
    m = g["sum"].sum() / n
    se = np.sqrt(((g["sum"] - m * g["count"]) ** 2).sum()) / n
    return float(m), float(m - z * se), float(m + z * se)


def judge(t: pd.DataFrame, checkpoints: list, z: float) -> dict:
    """t: closed trades in the order they closed. Each reached checkpoint looks at exactly its first N trades (frozen, so the result
    never changes later). The first SIGNIFICANT or DROPPED verdict is final."""
    looks, status = [], "TESTING"
    n = len(t)
    for c in checkpoints:
        if n < c:
            break
        s = t.iloc[:c]
        m, lo, hi = clustered(s["net_r"].to_numpy(float), pd.to_datetime(s["signal_time"], utc=True).dt.strftime("%Y-%m-%d").to_numpy(), z)
        v = "SIGNIFICANT" if lo > 0 else "DROPPED" if (hi < 0 or (c >= 400 and m < 0)) else "TESTING"
        looks.append({"checkpoint": c, "avg_r": round(m, 4), "interval": [round(lo, 4), round(hi, 4)], "verdict": v})
        if v != "TESTING":
            status = v
            break
    nxt = next((c for c in checkpoints if c > n), None) if status == "TESTING" else None
    return {"status": status, "looks": looks, "next_checkpoint": nxt}


def backtest_rate(sid: str, cell: dict, pre: dict, start: pd.Timestamp) -> dict:
    """The same rule on the same markets, 2015 to the trial's start: trades a year, average, spread, and the trades an edge of that size
    would need to clear the trial's strict bar (ignoring same-day clustering, so a floor). In-sample for most cells: a guide, not a forecast."""
    parts = [sim(sid, cell, s) for s in markets(pre, cell)]
    t = pd.concat([p for p in parts if len(p)], ignore_index=True) if any(len(p) for p in parts) else pd.DataFrame()
    if t.empty:
        return {}
    st = pd.to_datetime(t["signal_time"], utc=True)
    t = t[(st >= pd.Timestamp(RATE_FROM, tz="UTC")) & (st < start) & (t["exit_reason"] != "end_of_data")]
    if t.empty:
        return {}
    yrs = (start - pd.Timestamp(RATE_FROM, tz="UTC")).days / 365.25
    r = t["net_r"].to_numpy(float)
    return {"trades_per_year": round(len(r) / yrs, 1), "avg_r": round(float(r.mean()), 4), "sd_r": round(float(r.std()), 3), "trades": int(len(r))}


def refresh(log=print) -> None:
    import time
    from quantscreen.data.store import BarStore
    from quantscreen.data.yahoo import YahooBars
    st, y = BarStore(), YahooBars()
    syms = sorted({m for pre in preregs() for m in pre["markets"]} | {"SPY"})
    for s in syms:
        try:
            st.update(s, "1d", y)
        except Exception as e:  # noqa: BLE001
            log(f"  {s}: {type(e).__name__}")
        time.sleep(0.6)


def run(log=print) -> dict:
    pres = preregs()
    k = sum(len(p["cells"]) for p in pres)
    cps = pres[0]["significance"]["checkpoints"]
    alpha = 0.05 / (k * len(cps))
    z = NormalDist().inv_cdf(1 - alpha / 2)
    old = pd.read_csv(FROZEN) if FROZEN.exists() else pd.DataFrame()
    new, opn, cells = [], [], []
    for pre in pres:
        start = pd.Timestamp(pre["start"], tz="UTC")
        for sid, cell in pre["cells"].items():
            parts = []
            for s in markets(pre, cell):
                try:
                    parts.append(sim(sid, cell, s))
                except Exception as e:  # noqa: BLE001
                    log(f"  {sid} {s}: {type(e).__name__}: {str(e)[:60]}")
            cur = pd.concat([p for p in parts if len(p)], ignore_index=True) if any(len(p) for p in parts) else pd.DataFrame()
            if len(cur):
                cur = cur[pd.to_datetime(cur["fill_time"], utc=True) >= start]
                opn.append(cur[cur["exit_reason"] == "end_of_data"])
                new.append(cur[cur["exit_reason"] != "end_of_data"].assign(prereg=pre["id"]))
            cells.append((pre, sid, cell, start))
    cur = pd.concat([x for x in new if len(x)], ignore_index=True) if any(len(x) for x in new) else pd.DataFrame()
    if len(cur):
        for c in ("signal_time", "fill_time", "exit_time"):
            cur[c] = pd.to_datetime(cur[c], utc=True).astype(str)
        cur = cur.drop(columns=[c for c in cur.columns if c.endswith("_i")], errors="ignore")
        if len(old):
            seen = set(map(tuple, old[KEY].astype(str).to_numpy()))
            cur = cur[[tuple(x) not in seen for x in cur[KEY].astype(str).to_numpy()]]
    allt = pd.concat([old, cur], ignore_index=True) if len(old) else cur
    if len(allt):
        FROZEN.parent.mkdir(parents=True, exist_ok=True)
        allt.to_csv(FROZEN, index=False)
    opn = pd.concat([x for x in opn if len(x)], ignore_index=True) if any(len(x) for x in opn) else pd.DataFrame()
    rows = []
    for pre, sid, cell, start in cells:
        g = allt[allt["strategy"] == sid].sort_values(["exit_time", "signal_time", "market"]) if len(allt) else pd.DataFrame()
        r = g["net_r"].to_numpy(float) if len(g) else np.array([])
        j = judge(g, cps, z) if len(g) else {"status": "TESTING", "looks": [], "next_checkpoint": cps[0]}
        bt = backtest_rate(sid, cell, pre, start)
        est = None
        if j["next_checkpoint"] and bt.get("trades_per_year"):
            est = str((pd.Timestamp.now(tz="UTC") + pd.Timedelta(days=365.25 * (j["next_checkpoint"] - len(r)) / bt["trades_per_year"])).date())
        need = None
        if bt.get("avg_r", 0) > 0 and bt.get("sd_r"):
            need = int(np.ceil((z * bt["sd_r"] / bt["avg_r"]) ** 2))
        rows.append({"id": sid, "name": cell["name"], "hold": cell["hold"], "prereg": pre["id"], "start": pre["start"],
                     "markets": len(markets(pre, cell)), "closed": int(len(r)),
                     "open": int((opn["strategy"] == sid).sum()) if len(opn) else 0,
                     "total_r": round(float(r.sum()), 2) if len(r) else None, "avg_r_so_far": round(float(r.mean()), 4) if len(r) else None,
                     "won_pct": round(float((r > 0).mean() * 100), 1) if len(r) else None,
                     "signal_days": int(pd.to_datetime(g["signal_time"], utc=True).dt.floor("D").nunique()) if len(g) else 0,
                     **j, "next_checkpoint_est": est, "backtest": bt, "trades_needed_if_backtest_edge_holds": need})
        log(f"short {sid}: {len(r)} closed, {j['status']}, next checkpoint {j['next_checkpoint']} ~{est}")
    vt = [{"strategy": x["strategy"], "group": "short", "name": next((c["name"] for _, s2, c, _ in cells if s2 == x["strategy"]), None),
           "symbol": x["market"], "side": int(x["side"]), "signal_time": str(x["signal_time"]), "fill_time": str(x["fill_time"]),
           "exit_time": str(x["exit_time"]), "fill": float(x["fill"]), "stop": float(x["stop"]), "net_r": float(x["net_r"]),
           "gross_r": float(x["gross_r"]), "exit_reason": x["exit_reason"], "timeframe": "1d", "prefix": "short"} for _, x in allt.iterrows()] if len(allt) else []
    out = {"built": str(pd.Timestamp.now(tz="UTC"))[:16], "preregs": [p["id"] for p in pres], "strategies": k, "checkpoints": cps,
           "confidence": round(1 - alpha, 5), "z": round(z, 3), "cells": rows, "virtual_trades": vt,
           "note": ("Virtual trades only, fills on or after each file's start. Under the next checkpoint every figure is progress, not evidence. "
                    "SIGNIFICANT means the strict interval (corrected for every strategy and every checkpoint) is above 0R after costs at a "
                    "checkpoint; it is still not a trade call without the user's go-ahead. Estimated dates assume the 2015-2026 backtest trade rate.")}
    OUT.write_text(json.dumps(out, indent=1, default=str))
    return out


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "refresh":
        refresh()
    print(json.dumps({k: v for k, v in run().items() if k != "virtual_trades"}, indent=1, default=str)[:4000])

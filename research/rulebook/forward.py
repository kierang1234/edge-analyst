"""Virtual trades for the rulebook's PROMISING strategies (research/forward_rulebook.json): python -m research.rulebook.forward run
-> backtests/research/my_forward.json (+ frozen closed trades). Same rules (core.u17 / core.h1) and simulator as the backtest."""
from __future__ import annotations

import json
import warnings
from pathlib import Path

import numpy as np
import pandas as pd

warnings.filterwarnings("ignore")

from research.forward import band  # noqa: E402
from research.harness import sim as SIM  # noqa: E402
from research.harness.protocol import day_ci  # noqa: E402
from research.rulebook import core as K  # noqa: E402
from research.rulebook.ctx import Ctx  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
PRE = json.loads((ROOT / "research" / "forward_rulebook.json").read_text())
START = pd.Timestamp(PRE["start"], tz="UTC")
OUT = ROOT / "backtests" / "research" / "my_forward.json"
FROZEN = ROOT / "backtests" / "research" / "forward" / "rulebook_frozen.csv.gz"
KEY = ["strategy", "market", "side", "signal_time"]


def yahoo_5m(sym: str) -> pd.DataFrame:
    import yfinance as yf
    df = yf.Ticker(sym).history(period="60d", interval="5m", prepost=False, auto_adjust=False)
    df.index = df.index.tz_convert("UTC")
    df = df[df.index + pd.Timedelta(minutes=5) <= pd.Timestamp.now(tz="UTC")][["Open", "High", "Low", "Close", "Volume"]]
    ny = df.index.tz_convert("America/New_York")
    m = ny.hour * 60 + ny.minute
    return df[(m >= 570) & (m < 960)]


def backtest_r(sid: str) -> np.ndarray:
    d = ROOT / "research" / "results" / "2026-11-29" / "rulebook"
    if sid == "H1":
        f = d / "phase3_H1_record.csv.gz"
        return pd.read_csv(f)["net_r"].to_numpy(float) if f.exists() else np.array([])
    f = d / f"{sid}_as_written_record.csv.gz"
    return pd.read_csv(f)["net_r"].to_numpy(float) if f.exists() else np.array([])


def run(frames: dict | None = None, log=print) -> dict:
    frames = frames or {s: yahoo_5m(s) for s in ("QQQ", "SPY")}
    cxs = {}
    for s, df in frames.items():
        c = Ctx(s, "5m", df=df)
        c.df["atr_bar"] = c.a
        cxs[s] = c
    rows = []
    for cell in PRE["cells"]:
        fn = {"U17": K.u17, "H1": K.h1}[cell["id"]]
        for s in cell["markets"]:
            cx = {"5m": cxs[s], "partner": cxs["SPY" if s == "QQQ" else "QQQ"]}
            ods = [o for o in fn(cx, cell["variant"]) if cxs[s].idx[o["i"]] >= START]
            for od in ods:
                od["keep"] = ("meta",)
            t = SIM.run(cxs[s].df, ods, s, delay=1, atr_col="atr_bar")
            if t:
                t = SIM.add_costs(pd.DataFrame(t)).assign(strategy=cell["id"], market=s)
                rows.append(t)
    cur = pd.concat(rows, ignore_index=True) if rows else pd.DataFrame(columns=KEY + ["net_r", "exit_reason"])
    closed = cur[cur["exit_reason"] != "end_of_data"].copy()
    for k in ("signal_time", "fill_time", "exit_time"):
        if k in closed:
            closed[k] = pd.to_datetime(closed[k], utc=True).astype(str)
    if "meta" in closed:
        closed["meta"] = closed["meta"].map(lambda m: json.dumps(m, default=float))
    old = pd.read_csv(FROZEN) if FROZEN.exists() else pd.DataFrame()
    if len(old) and len(closed):
        seen = set(map(tuple, old[KEY].astype(str).to_numpy()))
        closed = closed[[tuple(x) not in seen for x in closed[KEY].astype(str).to_numpy()]]
    allt = pd.concat([old, closed.drop(columns=[c for c in closed.columns if c.endswith("_i")], errors="ignore")], ignore_index=True) if len(old) else closed
    if len(allt):
        FROZEN.parent.mkdir(parents=True, exist_ok=True)
        allt.to_csv(FROZEN, index=False)
    cells = []
    for cell in PRE["cells"]:
        g = allt[allt["strategy"] == cell["id"]] if len(allt) else allt
        r = g["net_r"].to_numpy(float) if len(g) else np.array([])
        bt = backtest_r(cell["id"])
        c = {"id": cell["id"], "name": K.NAMES[cell["id"]], "closed": int(len(r)), "backtest_avg_r": round(float(bt.mean()), 4) if len(bt) else None}
        if len(r):
            lo, hi = band(bt, len(r)) if len(bt) > 20 and bt.std() > 0 else (None, None)
            days = pd.to_datetime(g["signal_time"], utc=True).dt.date.to_numpy()
            c.update({"win_pct": round(float((r > 0).mean() * 100), 1), "avg_r": round(float(r.mean()), 4),
                      "ci95": day_ci(r, days) if len(r) >= 10 else (None, None), "last20": round(float(r[-20:].mean()), 4),
                      "last50": round(float(r[-50:].mean()), 4),
                      "vs_backtest": None if lo is None else ("better" if r.mean() > hi else "worse" if r.mean() < lo else "in line")})
        c["status"] = "TESTING" if len(r) < 30 else ("VALIDATED" if c.get("avg_r", 0) > 0 and c.get("vs_backtest") in ("in line", "better") else "TESTING")
        cells.append(c)
    trades = []
    if len(allt):
        for _, x in allt.tail(40).iterrows():
            trades.append({k: x.get(k) for k in ("strategy", "market", "side", "signal_time", "fill_time", "fill", "stop", "exit_time", "exit_reason", "net_r")})
    vt = [{"strategy": x["strategy"], "group": "rulebook", "name": K.NAMES.get(x["strategy"]), "symbol": x["market"], "side": int(x["side"]),
           "signal_time": str(x["signal_time"]), "fill_time": str(x["fill_time"]), "exit_time": str(x["exit_time"]), "fill": float(x["fill"]),
           "stop": float(x["stop"]), "net_r": float(x["net_r"]), "gross_r": float(x["gross_r"]), "exit_reason": x["exit_reason"],
           "timeframe": "5m", "prefix": "rb"} for _, x in allt.iterrows()] if len(allt) else []
    out = {"built": str(pd.Timestamp.now(tz="UTC"))[:16], "prereg": "research/forward_rulebook.json", "start": PRE["start"],
           "data_to": str(max(df.index.max() for df in frames.values())) if frames else None, "cells": cells, "recent": trades, "virtual_trades": vt}
    OUT.write_text(json.dumps(out, indent=1, default=str))
    log(f"rulebook forward: {len(allt)} closed virtual trades")
    return out


if __name__ == "__main__":
    run()

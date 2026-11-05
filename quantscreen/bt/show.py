"""Print trades bar by bar so they can be checked by hand:
python -m quantscreen.bt show orb_1h --sample 3 | --best 5 --worst 5"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from ..data.store import BarStore
from .run import RUNS


def latest_trades(setup: str) -> pd.DataFrame:
    runs = sorted((RUNS / setup).glob("*/trades.csv"))
    if not runs:
        raise SystemExit(f"No trades for {setup}: run it first")
    return pd.read_csv(runs[-1], parse_dates=["signal_time", "fill_time", "exit_time"])


def show_trade(t: pd.Series, store: BarStore, tf: str) -> str:
    df = store.load(t["symbol"], tf)
    if tf in ("15m", "1h"):
        df = df[df["Session"] == "regular"]
    sgn = 1 if t["side"] == "long" else -1
    i0 = df.index.get_indexer([pd.Timestamp(t["signal_time"])])[0]
    i1 = df.index.get_indexer([pd.Timestamp(t["exit_time"])])[0]
    et = (lambda x: x.tz_convert("America/New_York").strftime("%Y-%m-%d %H:%M")) if tf in ("15m", "1h") else (lambda x: x.strftime("%Y-%m-%d"))
    L = [f"{t['setup']} {t['symbol']} {t['side'].upper()}  signal {et(pd.Timestamp(t['signal_time']))}  entry ref {t['entry_ref']:.4f}  "
         f"stop {t['stop']:.4f}  risk {t['risk']:.4f}  -> {t['exit_reason']}, gross {t['gross_r']:+.3f}R, net {t['net_r_shares']:+.3f}R "
         f"(cost {(t['gross_r'] - t['net_r_shares']) * t['risk']:.4f} = {t['gross_r'] - t['net_r_shares']:.3f}R)  legs {t['legs']}",
         f"{'bar':<17}{'open':>11}{'high':>11}{'low':>11}{'close':>11}  note"]
    for k in range(max(i0, 0), i1 + 1):
        b = df.iloc[k]
        note = []
        if k == i0:
            note.append("signal (bar complete)")
        if df.index[k] == pd.Timestamp(t["fill_time"]):
            note.append(f"FILL {t['fill']:.4f}")
        filled = df.index[k] >= pd.Timestamp(t["fill_time"])
        if filled and ((b.Low <= t["stop"]) if sgn > 0 else (b.High >= t["stop"])):
            note.append("touches stop")
        fav = (b.High - t["entry_ref"]) / t["risk"] if sgn > 0 else (t["entry_ref"] - b.Low) / t["risk"]
        note.append(f"best {fav:+.2f}R")
        if k == i1:
            note.append("EXIT")
        L.append(f"{et(df.index[k]):<17}{b.Open:>11.4f}{b.High:>11.4f}{b.Low:>11.4f}{b.Close:>11.4f}  {', '.join(note)}")
    return "\n".join(L)


def show(setup: str, tf: str, sample: int = 0, best: int = 0, worst: int = 0, seed: int = 0) -> str:
    t = latest_trades(setup)
    picks = []
    if sample:
        picks += list(t.sample(min(sample, len(t)), random_state=seed).index)
    if best:
        picks += list(t.nlargest(best, "net_r_shares").index)
    if worst:
        picks += list(t.nsmallest(worst, "net_r_shares").index)
    store = BarStore()
    return "\n\n".join(show_trade(t.loc[i], store, tf) for i in dict.fromkeys(picks))

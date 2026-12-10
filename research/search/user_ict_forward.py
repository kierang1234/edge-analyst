"""Live virtual test of the user's ICT model (research/forward_user_ict.json, registered 10 Dec 2026, from 2026-12-11).

python -m research.search.user_ict_forward      (nightly in GitHub Actions, book.yml; Yahoo data, no Mac needed)
-> backtests/research/user_ict_forward.json (+ frozen closed trades backtests/research/forward/user_ict_frozen.csv.gz).

The backtest's own rule code (research/search/user_ict.py: orders, aux_readings, daily_stop) on rulebook Ctx objects built from Yahoo's
completed bars instead of the Mac's Alpaca store. fill_ctx() mirrors research/rulebook/ctx.Ctx._htf / _levels / _bias. Paper only."""
from __future__ import annotations

import json
import warnings
from pathlib import Path

import numpy as np
import pandas as pd

warnings.filterwarnings("ignore")

ROOT = Path(__file__).resolve().parents[2]
PRE = json.loads((ROOT / "research" / "forward_user_ict.json").read_text())
START = pd.Timestamp(PRE["start"])
# later registrations (research/forward_user_ict_*.json, e.g. X3204 from 11 Dec 2026): their cells join with their own start
for _f in sorted((ROOT / "research").glob("forward_user_ict_*.json")):
    _x = json.loads(_f.read_text())
    PRE["cells"] = PRE["cells"] + [{**c, "start": _x["start"], "prereg": f"research/{_f.name}"} for c in _x["cells"]]
OUT = ROOT / "backtests" / "research" / "user_ict_forward.json"
FROZEN = ROOT / "backtests" / "research" / "forward" / "user_ict_frozen.csv.gz"
KEY = ["strategy", "market", "side", "signal_time"]


def variant(cell: dict) -> dict:
    from research.search import user_ict as U
    if cell["variant"] == "as_written":
        return U.VARIANTS["as_written"]
    spec, name = cell["variant"].split(":")
    return {"X3203": U.VARIANTS_X3203, "X3204": U.VARIANTS_X3204}[spec][name]


# ------------------------------------------------------------------ Yahoo data (completed bars only)
def yahoo(sym: str) -> tuple:
    import yfinance as yf
    from quantscreen.data.fresh import closed_daily
    from research.rulebook.forward import yahoo_5m
    now = pd.Timestamp.now(tz="UTC")
    m5 = yahoo_5m(sym)
    h = yf.Ticker(sym).history(period="730d", interval="1h", prepost=False, auto_adjust=False)
    h.index = h.index.tz_convert("UTC")
    ny = h.index.tz_convert("America/New_York")
    tod = ny.hour * 60 + ny.minute
    h = h[(tod >= 570) & (tod < 960)]
    tod = tod[(tod >= 570) & (tod < 960)]
    length = np.where(tod >= 930, 30, 60)
    h = h[h.index + pd.to_timedelta(length, unit="m") <= now][["Open", "High", "Low", "Close", "Volume"]]
    d = closed_daily(yf.Ticker(sym).history(period="2y", interval="1d", auto_adjust=False))
    d = d[(d["High"] > d["Low"]) & (d["Close"] > 0)][["Open", "High", "Low", "Close", "Volume"]].copy()
    d.index = pd.DatetimeIndex(d.index.tz_localize(None) if d.index.tz is not None else d.index).normalize()
    return m5, h, d


def four_hour(h1: pd.DataFrame) -> pd.DataFrame:
    """4h bars from completed 1h bars: 09:30-13:30 and 13:30-16:00 New York (as research/harness/data.four_hour)."""
    ny = h1.index.tz_convert("America/New_York")
    blk = np.where(ny.hour * 60 + ny.minute < 13 * 60 + 30, 0, 1)
    g = h1.groupby([pd.to_datetime(ny.date), blk])
    out = pd.DataFrame({"Open": g["Open"].first(), "High": g["High"].max(), "Low": g["Low"].min(), "Close": g["Close"].last(),
                        "ts": g["Close"].apply(lambda x: x.index[0])})
    return out.reset_index(drop=True).set_index("ts").sort_index()


def fill_ctx(ctx, h1: pd.DataFrame, daily: pd.DataFrame) -> None:
    """The stored-data parts of a rulebook Ctx (higher timeframes, levels, daily bias) from given frames."""
    from quantscreen.engine import smc as S
    from research.rulebook.ctx import htf_asof
    ctx.htf = {}
    for name, b in (("1h", h1), ("4h", four_hour(h1))):
        if b is None or b.empty:
            continue
        ho, hh, hl, hc = (b[k].to_numpy(float) for k in ("Open", "High", "Low", "Close"))
        sw = S.confirmed_swings(hh, hl)
        tr = S.structure_trend(ho, hh, hl, hc)
        if name == "4h":
            nyb = b.index.tz_convert("America/New_York")
            close = np.where(nyb.hour * 60 + nyb.minute < 13 * 60 + 30, 240, 150)
            close_t = b.index + pd.to_timedelta(close, unit="m")
            pos = np.searchsorted(close_t.values, ctx.idx.values, side="right") - 1
            get = lambda v, pos=pos: np.where(pos >= 0, np.asarray(v, float)[np.maximum(pos, 0)], np.nan)  # noqa: E731
        else:
            get = lambda v, b=b: htf_asof(ctx.idx, b.index, 60, v)  # noqa: E731
        ctx.htf[name] = {k: get(sw[k]) for k in ("sh", "sh_prev", "sl", "sl_prev")}
        ctx.htf[name]["trend"] = get(tr)
    dix = daily.index.values
    wk = daily[["High", "Low"]].resample("W-FRI").agg({"High": "max", "Low": "min"}).shift(1)
    ctx.days = {}
    for s0, s1 in zip(ctx.day_start, ctx.day_end):
        day = pd.Timestamp(ctx.date[s0])
        lv = {}
        k = np.searchsorted(dix, np.datetime64(day), side="left") - 1  # the last COMPLETED session before this day
        if k >= 0:
            lv["PDH"], lv["PDL"] = float(daily["High"].iloc[k]), float(daily["Low"].iloc[k])
        w = wk[wk.index < day]
        if len(w):
            lv["PWH"], lv["PWL"] = float(w.iloc[-1]["High"]), float(w.iloc[-1]["Low"])
        for name in ("1h", "4h"):
            if name in ctx.htf:
                for k in ("sh", "sh_prev", "sl", "sl_prev"):
                    v = ctx.htf[name][k][s0]
                    if np.isfinite(v):
                        lv[f"{name}_{k}"] = float(v)
        am = np.flatnonzero((ctx.tod[s0:s1 + 1] >= 570) & (ctx.tod[s0:s1 + 1] < 720)) + s0
        if len(am):
            lv["_am"] = (float(ctx.h[am].max()), float(ctx.l[am].min()), int(am[-1]))
        ctx.days[s0] = lv
    b = S.daily_bias(daily["Close"])  # value at x uses closes up to x; day D takes the last value before D
    bv, bi = np.asarray(b, float), b.index.values
    pos = np.searchsorted(bi, ctx.date.astype("datetime64[ns]"), side="left") - 1
    ctx.bias = np.where(pos >= 0, bv[np.maximum(pos, 0)], 0.0)


def pad_daily(daily: pd.DataFrame, dates) -> pd.DataFrame:
    """Add an empty row for each 5m session the daily history doesn't have yet (today, before its bar is complete), so the
    backtest's 'previous session' lookups (shift(1) then the day) still find the last completed session."""
    idx = daily.index.union(pd.DatetimeIndex(sorted({pd.Timestamp(x) for x in dates})))
    return daily.reindex(idx)


# ------------------------------------------------------------------ run
def market_trades(sym: str, frames: tuple) -> pd.DataFrame:
    from research.harness import sim as SIM
    from research.rulebook.ctx import Ctx
    from research.search import user_ict as U
    m5, h1, daily = frames
    ctx = Ctx(sym, "5m", df=m5)
    fill_ctx(ctx, h1, daily)
    ctx.df["atr_bar"] = ctx.a
    fomc = {pd.Timestamp(x) for x in pd.read_csv(ROOT / "research" / "lab" / "fomc_dates.csv")["decision_date"]}
    aux = U.aux_readings(ctx.df, pad_daily(daily, ctx.date), fomc, U._skip_days(sym, ctx.date))
    out = []
    for cell in PRE["cells"]:
        st = max(START, pd.Timestamp(cell.get("start", START)))
        ods = U.orders(ctx, aux, variant(cell), start=st, end=pd.Timestamp("2100-01-01"))
        rows = SIM.run(ctx.df, ods, sym, delay=0, atr_col="atr_bar")
        if rows:
            t = SIM.add_costs(pd.DataFrame(rows))
            out.append(t.assign(strategy=cell["id"], market=sym, group=cell["id"], variant=cell["variant"]))
    return pd.concat(out, ignore_index=True) if out else pd.DataFrame()


def status(r: np.ndarray, days: np.ndarray, was_dropped: bool) -> dict:
    from research.harness.protocol import day_ci
    n = len(r)
    if was_dropped or (n >= 30 and r.mean() < 0):
        return {"status": "DROPPED", "why": "average below 0R from the 30th closed trade (sticky)"}
    if n >= 100:
        lo, _ = day_ci(r[:100], days[:100])
        return {"status": "KEPT" if lo is not None and lo > 0 else "DROPPED", "why": "judged once at 100 closed trades (day-blocked 95% interval)"}
    return {"status": "TESTING", "why": "under 30 closed trades: too few to judge" if n < 30 else "30-99 trades: progress, not evidence"}


def run(frames: dict | None = None, log=print) -> dict:
    from research.harness.protocol import day_ci
    from research.search import user_ict as U
    frames = frames or {s: yahoo(s) for s in PRE["markets"]}
    parts = [market_trades(s, f) for s, f in frames.items()]
    cur = pd.concat([p for p in parts if len(p)], ignore_index=True) if any(len(p) for p in parts) else pd.DataFrame()
    closed = cur[cur["exit_reason"] != "end_of_data"].copy() if len(cur) else cur
    if len(closed):
        closed["fill_time"] = pd.to_datetime(closed["fill_time"], utc=True)
        closed["exit_time"] = pd.to_datetime(closed["exit_time"], utc=True)
        closed = U.daily_stop(closed)
        for k in ("signal_time", "fill_time", "exit_time"):
            closed[k] = pd.to_datetime(closed[k], utc=True).astype(str)
        closed["meta"] = closed["meta"].map(lambda m: json.dumps(m, default=float))
        closed = closed.drop(columns=[c for c in closed.columns if c.endswith("_i")], errors="ignore")
    old = pd.read_csv(FROZEN) if FROZEN.exists() else pd.DataFrame()
    if len(old) and len(closed):
        seen = set(map(tuple, old[KEY].astype(str).to_numpy()))
        closed = closed[[tuple(x) not in seen for x in closed[KEY].astype(str).to_numpy()]]
    allt = pd.concat([old, closed], ignore_index=True) if len(old) else closed
    if len(allt):
        allt = allt.sort_values("exit_time").reset_index(drop=True)
        FROZEN.parent.mkdir(parents=True, exist_ok=True)
        allt.to_csv(FROZEN, index=False)
    prev = json.loads(OUT.read_text()) if OUT.exists() else {}
    dropped_before = {c["id"] for c in prev.get("cells", []) if c.get("status") == "DROPPED"}
    cells = []
    for cell in PRE["cells"]:
        g = allt[allt["strategy"] == cell["id"]] if len(allt) else pd.DataFrame()
        r = g["net_r"].to_numpy(float) if len(g) else np.array([])
        days = pd.to_datetime(g["signal_time"], utc=True).dt.date.astype(str).to_numpy() if len(g) else np.array([])
        c = {"id": cell["id"], "name": cell["name"], "closed": int(len(r)), "development": cell["development"],
             **status(r, days, cell["id"] in dropped_before)}
        if len(r):
            c.update({"win_pct": round(float((r > 0).mean() * 100), 1), "avg_r": round(float(r.mean()), 4), "total_r": round(float(r.sum()), 3),
                      "ci95": day_ci(r, days) if len(r) >= 10 else (None, None), "last20": round(float(r[-20:].mean()), 4),
                      "by_market": {m: [int(len(x)), round(float(x["net_r"].mean()), 3)] for m, x in g.groupby("market")}})
        cells.append(c)
    vt = [{"strategy": x["strategy"], "group": "cfd_proxies", "name": next(c["name"] for c in PRE["cells"] if c["id"] == x["strategy"]),
           "symbol": x["market"], "side": int(x["side"]), "signal_time": str(x["signal_time"]), "fill_time": str(x["fill_time"]),
           "exit_time": str(x["exit_time"]), "fill": float(x["fill"]), "stop": float(x["stop"]), "net_r": float(x["net_r"]),
           "gross_r": float(x["gross_r"]), "exit_reason": x["exit_reason"], "timeframe": "5m", "prefix": "uict"} for _, x in allt.iterrows()] if len(allt) else []
    recent = [{k: x.get(k) for k in ("strategy", "market", "side", "signal_time", "fill", "stop", "exit_time", "exit_reason", "net_r")}
              for _, x in allt.tail(30).iterrows()] if len(allt) else []
    out = {"built": str(pd.Timestamp.now(tz="UTC"))[:16], "prereg": "research/forward_user_ict.json", "start": PRE["start"],
           "markets": PRE["markets"], "data_to": {s: str(f[0].index.max()) for s, f in frames.items() if len(f[0])},
           "cells": cells, "recent": recent, "virtual_trades": vt,
           "note": "Your ICT model, traded virtually on new data from 11 Dec 2026 (US100, US500, gold, oil via ETF proxies, Yahoo 5m). Same "
                   "rules and simulator as the backtest, Trading 212 costs. It sets up rarely (about 1-3 trades a year a market in 2016-2023), "
                   "so this will take a long time: under 30 trades is too few to judge; judged once at 100. Paper only."}
    OUT.write_text(json.dumps(out, indent=1, default=str))
    counts = ", ".join(f"{c['id']} {c['closed']}" for c in cells)
    log(f"user ICT forward: {len(allt)} closed virtual trades ({counts})")
    return out


if __name__ == "__main__":
    run()

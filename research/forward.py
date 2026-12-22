"""Research forward test (research/forward_research.json): the PROMISING daily cells trade virtually from 30 Nov 2026.

python -m research.forward refresh   # daily bars for the cells' markets (Yahoo, polite)
python -m research.forward run       # signals, virtual trades, stats -> backtests/research/forward.json (+ frozen trades)
python -m research.forward freeze-model   # once: the E35 meta-model from development records only

Same simulator, fills and costs as the backtest (research/harness). Virtual only: nothing here places an order.
"""
from __future__ import annotations

import argparse
import importlib
import json
import sys
import warnings
from pathlib import Path

import numpy as np
import pandas as pd

warnings.filterwarnings("ignore")

from research.harness import costs as C  # noqa: E402
from research.harness import data as D  # noqa: E402
from research.harness import protocol as P  # noqa: E402
from research.harness import sim as S  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
PRE = json.loads((ROOT / "research" / "forward_research.json").read_text())
START = pd.Timestamp(PRE["start"], tz="UTC")
OUT = ROOT / "backtests" / "research" / "forward.json"
FROZEN = ROOT / "backtests" / "research" / "forward" / "frozen.csv.gz"
MODEL = ROOT / "research" / "forward_meta_model.json"
RESULTS = ROOT / "research" / "results" / "2026-11-29"
ACCOUNT_EUR, RISK_PCT = 10_000.0, 0.5  # display only: Part A risk (0.5% a trade); the user's own size lives in the Risk dialog
KEY = ["strategy", "symbol", "side", "signal_time"]
SYMBOLS = ["QQQ", "SPY", "DIA", "IWM", "TLT", "^VIX", "^VIX3M"]


def refresh(log=print) -> int:
    import time
    from quantscreen.data.store import BarStore
    from quantscreen.data.yahoo import YahooBars
    st, y, n = BarStore(), YahooBars(), 0
    for s in SYMBOLS:
        try:
            n += st.update(s, "1d", y) or 0
        except Exception as e:  # noqa: BLE001
            log(f"  {s}: {type(e).__name__}: {str(e)[:80]}")
        time.sleep(0.6)
    return n


def _cell_trades(cell: dict) -> tuple:
    """-> (closed + open trades since START, today's callouts) for one frozen cell."""
    mod = importlib.import_module(f"research.strategies.{cell['module']}")
    v = next(x for x in mod.grid() if x["id"] == cell["variant"])
    trades, calls = [], []
    for sym in D.members(cell["group"]):
        df = D.daily(sym)
        if df.empty:
            continue
        n = len(df)
        sigs = [s for s in mod.signals(df, v, sym) if df.index[s["i"]] >= START]
        orders = []
        for sg in sigs:
            st = mod.stops_targets(df, dict(sg), v)
            ex = mod.exits(df, dict(sg), v) if st is not None else None
            if st is None or ex is None:
                continue
            if sg.get("type", "market") == "market" and sg["i"] == n - 1:  # signalled on the last completed close: fills at the next open
                a = float(df["atr"].iloc[-1])
                last = float(df["Close"].iloc[-1])
                calls.append({"strategy": cell["id"], "symbol": sym, "side": "long" if sg["side"] > 0 else "short",
                              "signal_date": str(df.index[-1].date()), "entry": "next session's open",
                              "stop_distance": round(st.get("stop_dist") or 0, 4),
                              "stop_if_filled_at_last_close": round(last - sg["side"] * (st.get("stop_dist") or 0), 4),
                              "atr": round(a, 4), "exit": _exit_words(cell, v)})
                continue
            o = {**sg, **st, **ex}
            o.pop("_d", None), o.pop("_x", None), o.pop("_l", None), o.pop("_s", None)
            orders.append(o)
        for t in S.run(df, orders, sym, delay=0, atr_col="atr"):
            t["open"] = t["exit_reason"] == "end_of_data"
            trades.append(t)
    if not trades:
        return pd.DataFrame(), calls
    t = pd.DataFrame(trades)
    t = S.add_costs(t)
    t["strategy"], t["group"], t["variant"] = cell["id"], cell["group"], cell["variant"]
    return t, calls


def _exit_words(cell, v) -> str:
    x = v.get("exit") or v.get("hold") or ""
    return {"pdh": "sell at the next open after a close above the previous day's high; max 5 days",
            "sma5": "sell at the next open after a close above the 5-day average; max 5 days",
            "extreme5": "out at the next open after a close beyond the 5-day extreme; max 5 days",
            "r2": "2R target; max 5 days", "week5": "out at the close of the 5th day", "day3": "out at the close of trading day 3"}.get(x, str(x))


NYSE_HOLIDAYS = pd.to_datetime([  # NYSE's published closures (full days)
    "2026-01-01", "2026-01-19", "2026-02-16", "2026-04-03", "2026-05-25", "2026-06-19", "2026-07-03", "2026-09-07", "2026-11-26",
    "2026-12-25", "2027-01-01", "2027-01-18", "2027-02-15", "2027-03-26", "2027-05-31", "2027-06-18", "2027-07-05", "2027-09-06",
    "2027-11-25", "2027-12-24"])


def trading_days(a, b) -> pd.DatetimeIndex:
    d = pd.bdate_range(a, b)
    return d[~d.isin(NYSE_HOLIDAYS)]


def scheduled_callouts(today: pd.Timestamp) -> list:
    """E24 / E48 enter on calendar days: list the next entries so they can be placed in advance."""
    out = []
    days = trading_days(today, today + pd.Timedelta(days=70))
    months = pd.Series(days, index=days).groupby(days.to_period("M"))
    seq = list(months)
    for k, (per, ds) in enumerate(seq):
        ds = list(ds)
        if len(ds) < 3 or k + 1 >= len(seq):
            continue
        nxt = list(seq[k + 1][1])
        if len(nxt) < 3:  # the 70-day window ends in that month's first days (crashed the whole nightly step on 22 Dec 2026)
            continue
        cell = next(c for c in PRE["cells"] if c["id"] == "E24")
        entry = ds[-2] if cell["variant"].startswith("second_last") else ds[-1]
        if entry >= today.normalize():
            out.append({"strategy": "E24", "symbol": "QQQ, SPY, DIA, IWM", "side": "long", "entry": f"the open of {entry.date()}",
                        "exit": f"the close of {nxt[2].date()} (trading day 3)", "stop": "3 ATR(14) from the fill"})
        if len(ds) >= 5 and ds[-5] >= today.normalize():
            out.append({"strategy": "E48", "symbol": "SPY, QQQ", "side": "decided at the close of " + str(ds[-5].date()),
                        "entry": f"the open of {ds[-3].date()}", "exit": f"the close of {ds[-1].date()}",
                        "stop": "2 ATR(14); short if SPY led TLT by more than 2% month to date, long if it lagged by more"})
    return out[:4]


def freeze(new_closed: pd.DataFrame) -> pd.DataFrame:
    """Closed forward trades stay as first counted (Yahoo revises recent bars)."""
    old = pd.read_csv(FROZEN) if FROZEN.exists() else pd.DataFrame()
    if new_closed.empty:
        return old
    nc = new_closed.copy()
    for k in ("signal_time", "fill_time", "exit_time"):
        nc[k] = pd.to_datetime(nc[k], utc=True).astype(str)
    if not old.empty:
        seen = set(map(tuple, old[KEY].astype(str).to_numpy()))
        nc = nc[[tuple(x) not in seen for x in nc[KEY].astype(str).to_numpy()]]
    allt = pd.concat([old, nc], ignore_index=True) if not old.empty else nc
    FROZEN.parent.mkdir(parents=True, exist_ok=True)
    allt.to_csv(FROZEN, index=False)
    return allt


def backtest_record(cid: str) -> np.ndarray:
    name = {"E20": "e20_dip_buy_indices", "E22": "e22_weekly_pullback_indices", "E24": "e24_turn_of_month_indices",
            "E21a": "e21a_trend_short_indices", "E48": "e48_month_end_spy_qqq"}.get(cid, cid + "_indices")
    f = RESULTS / "trades" / f"{name}_record.csv.gz"
    return pd.read_csv(f)["net_r"].to_numpy(float) if f.exists() else np.array([])


def band(bt: np.ndarray, n: int, reps: int = 4000) -> tuple:
    if len(bt) < 20 or n < 1:
        return (None, None)
    rng = np.random.default_rng(5)
    m = bt[rng.integers(0, len(bt), (reps, n))].mean(1)
    return float(np.percentile(m, 5)), float(np.percentile(m, 95))


def cell_stats(cid: str, t: pd.DataFrame) -> dict:
    bt = backtest_record(cid)
    done = t[~t["open"].astype(bool)] if len(t) else t
    r = done["net_r"].to_numpy(float) if len(done) else np.array([])
    n = len(r)
    out = {"id": cid, "closed": n, "open": int(t["open"].astype(bool).sum()) if len(t) else 0,
           "backtest": {"trades": len(bt), "avg_r": round(float(bt.mean()), 4) if len(bt) else None,
                        "win_pct": round(float((bt > 0).mean() * 100), 1) if len(bt) else None}}
    if n:
        lo, hi = band(bt, n)
        cur = 0
        for x in r[::-1]:
            if x > 0:
                break
            cur += 1
        days = pd.to_datetime(done["signal_time"], utc=True).dt.date.to_numpy()
        ci = P.day_ci(r, days) if n >= 10 else (None, None)
        win, loss = r[r > 0].sum(), -r[r <= 0].sum()
        out.update({"win_pct": round(float((r > 0).mean() * 100), 1), "avg_r": round(float(r.mean()), 4), "ci95": ci,
                    "profit_factor": round(float(win / loss), 2) if loss > 0 else None,
                    "max_dd_r": round(float((np.maximum.accumulate(np.r_[0, np.cumsum(r)]) - np.r_[0, np.cumsum(r)]).max()), 2),
                    "current_losing_run": cur, "last20": round(float(r[-20:].mean()), 4), "last50": round(float(r[-50:].mean()), 4),
                    "band_5_95": [lo, hi],
                    "vs_backtest": None if lo is None else ("better" if r.mean() > hi else "worse" if r.mean() < lo else "in line"),
                    "equity_eur": round(float(r.sum() * ACCOUNT_EUR * RISK_PCT / 100), 2)})
    if n < 30:
        out["status"] = "TESTING"
        out["status_note"] = f"{n} closed trades: too few to judge (30 needed)"
    else:
        lo30, _ = band(bt, 30)
        last30 = float(r[-30:].mean())
        if lo30 is not None and last30 < lo30:
            out["status"] = "AVOID"
        elif r.mean() > 0 and out.get("vs_backtest") in ("in line", "better"):
            out["status"] = "VALIDATED"
            out["status_note"] = "flagged for you: 30+ trades in line with the backtest and positive. Live cards are not switched."
        else:
            out["status"] = "TESTING"
        if n >= 100:
            out["status_note"] = "100 trades reached: judge once against validation_v3's pass rules"
    return out


def derived(allt: pd.DataFrame) -> pd.DataFrame:
    """E34 (confirmed by another cell within 1 trading day) and E35 (frozen meta-model thresholds) from the forward trades."""
    if allt.empty:
        return allt
    t = allt.copy()
    t["d"] = pd.to_datetime(t["signal_time"], utc=True).dt.normalize()
    base = t[t["strategy"].isin(["E20", "E22", "E24", "E48"])]
    keep = []
    for (sym, side), g in base.groupby(["symbol", "side"]):
        for _, r in g.iterrows():
            o = g[(g["strategy"] != r["strategy"])]
            if any(len(pd.bdate_range(min(a, r["d"]), max(a, r["d"]))) <= 2 for a in o["d"]):
                keep.append(r)
    out = []
    if keep:
        e34 = pd.DataFrame(keep).sort_values("signal_time").drop_duplicates(["symbol", "d"]).assign(strategy="E34")
        out.append(e34)
    if MODEL.exists():
        from research.tier3 import features
        m = json.loads(MODEL.read_text())
        for parent in ("E20", "E22"):
            g = t[t["strategy"] == parent]
            if g.empty or parent not in m:
                continue
            g = g.assign(signal_time=pd.to_datetime(g["signal_time"], utc=True))
            F = features(g).to_numpy(float)
            mm = m[parent]
            z = (F - np.array(mm["mu"])) / np.array(mm["sd"])
            p = 1 / (1 + np.exp(-(z @ np.array(mm["w"]) + mm["b"])))
            g = g.assign(prob=p)
            for th in (0.5, 0.55, 0.6):
                out.append(g[g["prob"] >= th].assign(strategy=f"E35_{parent}_p{th}"))
    return pd.concat(out, ignore_index=True).drop(columns=["d"], errors="ignore") if out else pd.DataFrame()


def portfolio(allt: pd.DataFrame) -> dict:
    """One account: max 3 open, max 1 per market, no new trade the day after a -2R day (forward_research 'portfolio')."""
    if allt.empty:
        return {"trades": 0}
    t = allt[allt["strategy"].isin([c["id"] for c in PRE["cells"]])].copy()
    t["fill_time"] = pd.to_datetime(t["fill_time"], utc=True)
    t["exit_time"] = pd.to_datetime(t["exit_time"], utc=True)
    t = t.sort_values("fill_time")
    taken, day_r, blocked = [], {}, set()
    for _, r in t.iterrows():
        d = r["fill_time"].date()
        if d in blocked:
            continue
        live = [x for x in taken if x["exit_time"] > r["fill_time"]]
        if len(live) >= 3 or any(x["symbol"] == r["symbol"] for x in live):
            continue
        taken.append(r)
        if not r["open"]:
            ed = r["exit_time"].date()
            day_r[ed] = day_r.get(ed, 0) + r["net_r"]
            if day_r[ed] <= -2:
                blocked.add(ed + pd.Timedelta(days=1))
    r = np.array([x["net_r"] for x in taken if not x["open"]])
    return {"trades": len(taken), "closed": int(len(r)), "avg_r": round(float(r.mean()), 4) if len(r) else None,
            "total_r": round(float(r.sum()), 3) if len(r) else 0.0, "equity_eur": round(float(r.sum() * ACCOUNT_EUR * RISK_PCT / 100), 2),
            "rules": PRE["portfolio"]}


def journal_rows(allt: pd.DataFrame) -> list:
    """Closed trades in the shape live_scan.forward_fields reads (copied into the journal hourly as source 'paper')."""
    rows = []
    for _, r in allt.iterrows():
        if r["open"]:
            continue
        rows.append({"strategy": r["strategy"], "group": r["group"], "name": "research " + r["strategy"], "symbol": r["symbol"],
                     "side": int(r["side"]), "signal_time": str(r["signal_time"]), "fill_time": str(r["fill_time"]),
                     "exit_time": str(r["exit_time"]), "fill": float(r["fill"]), "stop": float(r["stop"]), "net_r": float(r["net_r"]),
                     "gross_r": float(r["gross_r"]), "exit_reason": r["exit_reason"], "timeframe": "1d", "prefix": "res"})
    return rows


def run(log=print) -> dict:
    parts, calls = [], []
    for cell in PRE["cells"]:
        t, c = _cell_trades(cell)
        calls += c
        if len(t):
            parts.append(t)
    cur = pd.concat(parts, ignore_index=True) if parts else pd.DataFrame(columns=KEY + ["open", "net_r"])
    closed = cur[~cur["open"].astype(bool)] if len(cur) else cur
    frozen = freeze(closed.drop(columns=[c for c in closed.columns if c.endswith("_i")], errors="ignore"))
    if len(frozen):
        frozen["open"] = False
    opn = cur[cur["open"].astype(bool)] if len(cur) else cur
    allt = pd.concat([frozen, opn], ignore_index=True) if len(frozen) or len(opn) else cur
    if len(allt):
        allt = allt.assign(signal_time=pd.to_datetime(allt["signal_time"], utc=True).astype(str))
    der = derived(allt)
    every = pd.concat([allt, der], ignore_index=True) if len(der) else allt
    ids = [c["id"] for c in PRE["cells"]] + ["E34"] + [f"E35_{p}_p{th}" for p in ("E20", "E22") for th in (0.5, 0.55, 0.6)]
    stats = [cell_stats(i, every[every["strategy"] == i] if len(every) else every) for i in ids]
    ranked = [s for s in stats if s["closed"] >= 30]
    best = max(ranked, key=lambda s: s["avg_r"]) if ranked else None
    open_rows = []
    for _, r in opn.iterrows():
        last = D.daily(r["symbol"])["Close"].iloc[-1]
        fin = C.financing_price(r["symbol"], r["fill"], int(r["nights"]), int(r["side"]))
        units = ACCOUNT_EUR * RISK_PCT / 100 / r["risk"]
        open_rows.append({"strategy": r["strategy"], "symbol": r["symbol"], "side": "long" if r["side"] > 0 else "short",
                          "fill_time": str(r["fill_time"]), "fill": round(float(r["fill"]), 4), "stop": round(float(r["stop"]), 4),
                          "mark_r": round(float(r["side"] * (last - r["fill"]) / r["risk"]), 3), "nights": int(r["nights"]),
                          "financing_r": round(float(fin / r["risk"]), 4), "financing_eur": round(float(fin * units), 2)})
    out = {"built": str(pd.Timestamp.now(tz="UTC"))[:16], "prereg": "research/forward_research.json", "start": PRE["start"],
           "data_to": str(D.daily("SPY").index[-1].date()), "cells": stats, "best_now": best and {"id": best["id"], "avg_r": best["avg_r"],
                                                                                                  "ci95": best.get("ci95"), "closed": best["closed"]},
           "best_note": "Best strategy right now: the highest live average among cells with 30+ closed trades, with its interval; none has 30 yet."
           if not best else "Highest live average among cells with 30+ closed trades; read the interval before trusting a streak.",
           "callouts": calls, "scheduled": scheduled_callouts(pd.Timestamp.now().normalize()), "open": open_rows, "portfolio": portfolio(every), "virtual_trades": journal_rows(every),
           "sizing": f"display sizes at a €{ACCOUNT_EUR:,.0f} account and {RISK_PCT}% risk (Part A); TRIAL, virtual only"}
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(out, indent=1, default=str))
    log(f"research forward: {len(frozen)} closed (frozen), {len(opn)} open, {len(calls)} callouts for the next open")
    return out


def freeze_model(log=print) -> None:
    """The E35 model, trained once on the development records (every trade exited before START). Never retrained."""
    from research.tier3 import features, load, logit_fit
    m = {}
    for parent, mid in (("E20", "e20_dip_buy"), ("E22", "e22_weekly_pullback")):
        t = load(RESULTS, mid, "indices")
        t = t[t["exit_time"] < START]
        F = features(t)
        ok = F.notna().all(axis=1)
        X, y = F[ok].to_numpy(float), (t.loc[ok, "net_r"] > 0).astype(float).to_numpy()
        mu, sd = X.mean(0), X.std(0) + 1e-9
        w, b = logit_fit((X - mu) / sd, y)
        m[parent] = {"mu": mu.tolist(), "sd": sd.tolist(), "w": w.tolist(), "b": float(b), "trained_on": int(ok.sum()),
                     "features": list(F.columns)}
    MODEL.write_text(json.dumps({**m, "written": "2026-11-29, from development records only", "note": "frozen; never retrained"}, indent=1))
    log(f"wrote {MODEL}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["refresh", "run", "freeze-model"])
    a = ap.parse_args()
    if a.cmd == "refresh":
        print(f"{refresh()} new bars")
    elif a.cmd == "run":
        run()
    else:
        freeze_model()
    sys.exit(0)

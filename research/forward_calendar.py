"""Virtual trades for the replicated calendar / trend strategies (research/forward_calendar.json).
python -m research.forward_calendar [refresh] -> backtests/research/calendar_forward.json (+ frozen closed trades)."""
from __future__ import annotations

import json
import sys
import warnings
from pathlib import Path

import numpy as np
import pandas as pd

warnings.filterwarnings("ignore")

from research.harness import costs as C  # noqa: E402
from research.harness import data as D  # noqa: E402
from research.harness.helpers import month_positions  # noqa: E402
from research.replicate import daily_strategy, trend  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
PRE = json.loads((ROOT / "research" / "forward_calendar.json").read_text())
START = pd.Timestamp(PRE["start"], tz="UTC")
OUT = ROOT / "backtests" / "research" / "calendar_forward.json"
FROZEN = ROOT / "backtests" / "research" / "forward" / "calendar_frozen.csv.gz"
KEY = ["strategy", "market", "signal_time"]
ACCOUNT_EUR, RISK_PCT = 10_000.0, 0.5


def refresh(log=print):
    import time
    from quantscreen.data.store import BarStore
    from quantscreen.data.yahoo import YahooBars
    st, y = BarStore(), YahooBars()
    for s in PRE["markets"]:
        try:
            st.update(s, "1d", y)
        except Exception as e:  # noqa: BLE001
            log(f"{s}: {type(e).__name__}")
        time.sleep(0.6)


def state(sym: str) -> dict:
    """Where each strategy stands on this market after the last completed day (for callouts)."""
    df = D.daily(sym)
    if df.empty:
        return {}
    c = df["Close"]
    ok = bool(c.iloc[-1] > c.rolling(210).mean().iloc[-1] and c.iloc[-1] > c.shift(252).iloc[-1])
    first, left = month_positions(df.index)
    last = df.index[-1]
    days = pd.bdate_range(last + pd.Timedelta(days=1), last + pd.Timedelta(days=45))
    if sym in ("^GSPC", "^NDX", "^DJI", "^RUT"):
        from research.forward import NYSE_HOLIDAYS
        days = days[~days.isin(NYSE_HOLIDAYS)]
    by_m = pd.Series(days, index=days).groupby(days.to_period("M"))
    nxt = None
    for per, ds in by_m:
        ds = list(ds)
        if per == last.to_period("M") and len(ds) >= 2:
            nxt = ds[-2]
        elif per != last.to_period("M") and len(ds) >= 2 and nxt is None:
            nxt = ds[-2]
        if nxt is not None:
            break
    return {"trend_condition_now": "above" if ok else "below", "last_close": round(float(c.iloc[-1]), 2), "data_to": str(last.date()),
            "next_turn_of_month_entry": None if nxt is None else str(pd.Timestamp(nxt).date())}


def run(log=print) -> dict:
    parts = []
    for sym in PRE["markets"]:
        for t in (daily_strategy("E24", sym, keep_open=True), trend(sym, keep_open=True)):
            if len(t):
                t = t[pd.to_datetime(t["signal_time"], utc=True) >= START]
                if len(t):
                    parts.append(t)
    cur = pd.concat(parts, ignore_index=True) if parts else pd.DataFrame(columns=KEY + ["exit_reason", "net_r"])
    opn = cur[cur["exit_reason"] == "end_of_data"] if len(cur) else cur
    closed = cur[cur["exit_reason"] != "end_of_data"].copy() if len(cur) else cur
    for k in ("signal_time", "fill_time", "exit_time"):
        if k in closed:
            closed[k] = pd.to_datetime(closed[k], utc=True).astype(str)
    old = pd.read_csv(FROZEN) if FROZEN.exists() else pd.DataFrame()
    if len(old) and len(closed):
        seen = set(map(tuple, old[KEY].astype(str).to_numpy()))
        closed = closed[[tuple(x) not in seen for x in closed[KEY].astype(str).to_numpy()]]
    allt = pd.concat([old, closed.drop(columns=[c for c in closed.columns if c.endswith("_i")], errors="ignore")], ignore_index=True) if len(old) else closed
    if len(allt):
        FROZEN.parent.mkdir(parents=True, exist_ok=True)
        allt.to_csv(FROZEN, index=False)
    rep = json.loads((ROOT / "backtests" / "research" / "replication.json").read_text())["results"]
    cells = []
    for sid in ("E24", "TREND"):
        g = allt[allt["strategy"] == sid] if len(allt) else allt
        r = g["net_r"].to_numpy(float) if len(g) else np.array([])
        cells.append({"id": sid, "name": {"E24": "Turn of the month", "TREND": "Monthly index trend (long hold)"}[sid], "closed": int(len(r)),
                      "open": int((opn["strategy"] == sid).sum()) if len(opn) else 0,
                      "win_pct": round(float((r > 0).mean() * 100), 1) if len(r) else None, "avg_r": round(float(r.mean()), 4) if len(r) else None,
                      "replication": {k: {"trades": v["trades"], "avg_r": v["avg_r"], "ci95": v["ci95"], "verdict": v["verdict"]} for k, v in rep[sid].items()},
                      "status": "TESTING" if len(r) < 30 else "TESTING (30+)", "hold": "Multi-day (about 4 days)" if sid == "E24" else "Long hold (months)"})
    open_rows = []
    for _, x in opn.iterrows():
        last = float(D.daily(x["market"])["Close"].iloc[-1])
        fin = C.financing_price(x["market"], x["fill"], int(x["nights"]), int(x["side"]))
        units = ACCOUNT_EUR * RISK_PCT / 100 / x["risk"]
        open_rows.append({"strategy": x["strategy"], "market": PRE["markets"][x["market"]], "fill_time": str(x["fill_time"])[:10],
                          "fill": round(float(x["fill"]), 2), "stop": round(float(x["stop"]), 2), "mark_r": round(float((last - x["fill"]) / x["risk"]), 3),
                          "nights": int(x["nights"]), "financing_r": round(float(fin / x["risk"]), 4), "financing_eur": round(float(fin * units), 2)})
    vt = [{"strategy": x["strategy"], "group": "calendar", "name": x["strategy"], "symbol": PRE["markets"].get(x["market"], x["market"]),
           "side": int(x["side"]), "signal_time": str(x["signal_time"]), "fill_time": str(x["fill_time"]), "exit_time": str(x["exit_time"]),
           "fill": float(x["fill"]), "stop": float(x["stop"]), "net_r": float(x["net_r"]), "gross_r": float(x["gross_r"]),
           "exit_reason": x["exit_reason"], "timeframe": "1d", "prefix": "cal"} for _, x in allt.iterrows()] if len(allt) else []
    out = {"built": str(pd.Timestamp.now(tz="UTC"))[:16], "prereg": "research/forward_calendar.json", "start": PRE["start"], "cells": cells,
           "open": open_rows, "markets": {PRE["markets"][s]: state(s) for s in PRE["markets"]}, "virtual_trades": vt,
           "sizing": f"display sizes at a €{ACCOUNT_EUR:,.0f} account and {RISK_PCT}% risk; TRIAL, virtual only"}
    OUT.write_text(json.dumps(out, indent=1, default=str))
    log(f"calendar forward: {len(allt)} closed, {len(opn)} open")
    return out


if __name__ == "__main__":
    if "refresh" in sys.argv:
        refresh()
    run()

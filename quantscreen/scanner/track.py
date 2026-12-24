"""What each ENTRY alert went on to do, in R after costs, whether it was taken or not. The backtest's own rules (simulate.after_entry): bought or sold
2 minutes after the alert, and a minute that touches both stop and target counts as a loss. Prices are the full US tape, 15 minutes late."""
from __future__ import annotations

from types import SimpleNamespace

import numpy as np
import pandas as pd

from ..data.sessions import ET, ny_close
from . import patterns as P
from . import simulate as M

LATE = pd.Timedelta(minutes=16)
WHY = {"stop": "stopped out", "stop before fill": "stopped out before the 2 minutes were up", "target": "target reached", "time": "closed at the time limit"}


def follow(a: dict, d1: pd.DataFrame, cfg: dict, now: pd.Timestamp) -> dict | None:
    """d1: 1m candles from the entry's session on. None = not over yet. Else outcome (won, lost, no trade), r, exit_utc, result."""
    d1 = d1[P.label_sessions(d1.index, "1m") == "regular"]
    t = pd.Timestamp(a["entry_utc"])
    if not len(d1) or d1.index[-1] < t:
        return None
    m, p = M.Minutes.of(d1), a["payload"]
    k = max(int(np.searchsorted(m.t, t.as_unit("ns").value, side="right")) - 1, 0)
    if m.dates[m.day[k]] != t.tz_convert(ET).date():
        return None
    hold, left = cfg["hold_sessions"][a["tf"]], len(m.dates) - m.day[k]
    done = left > hold or left == hold and now >= ny_close(m.dates[-1]).tz_convert("UTC") + LATE
    if not done and m.t[-1] < t.as_unit("ns").value + cfg["fill_delay_min"] * M.MIN:
        return None                                               # the candles don't reach the fill yet
    s, c = SimpleNamespace(side=a["side"], entry=p["entry"], stop=p["stop"], target=p["target"], tf=a["tf"]), cfg["markets"][a["market"]]
    x = M.after_entry(m, s, k, t.as_unit("ns").value, cfg, p["cost_pct"], c["long_yr"], c["short_yr"])
    if x["status"] != "traded":
        if x["status"] == "expired" and not done:
            return None
        why = "price reached the target within 2 minutes, before it could be bought or sold" if x["status"] == "missed" else "too close to the end of the session"
        return {"outcome": "no trade", "r": None, "exit_utc": now.isoformat(), "result": {"why": why}}
    if x["why"] == "time" and not done:
        return None
    return {"outcome": "won" if x["r"] > 0 else "lost", "r": round(x["r"], 4), "exit_utc": x["exit_time"].isoformat(),
            "result": {"why": WHY[x["why"]], "fill": round(x["fill"], 4), "fill_utc": x["entry_time"].isoformat(), "r_before_costs": round(x["r_gross"], 4), "cost_r": round(x["cost_r"], 4)}}


def settle(store, candles, cfg: dict, now: pd.Timestamp, log=print) -> int:
    """candles(market, start, end) -> 1m candles. Returns how many alerts got their result."""
    n = 0
    for a in store.rows("state = 'ENTRY' AND outcome IS NULL"):
        try:
            x = follow(a, candles(a["market"], pd.Timestamp(a["entry_utc"]).floor("D"), now), cfg, now)
        except Exception as e:  # noqa: BLE001  (tried again next time)
            log(f"Result for {a['id']} waits: {type(e).__name__}")
            continue
        if x:
            store.save({**a, **x})
            n += 1
            log(f"Result: {a['id']} {x['outcome']}" + (f" {x['r']:+.2f}R" if x["r"] is not None else "") + f", {x['result']['why']}")
    return n

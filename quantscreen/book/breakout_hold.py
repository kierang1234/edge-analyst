"""X2501, the breakout long hold on the 180 ETFs (Trading 212 Invest shares). Label TRIAL: it passed its walk-forward, its one look at
the locked 2024-2026 years and a one-look replication on unseen markets (research/RESULTS.md), but since 2010 most of its gain is US
stock funds, and its virtual record only starts 7 Dec 2026 (validation/forward_lab_r25.json).

Rule (setups/search/X2501_v1.json, variant base, unchanged): a close above the highest high of the previous 20 sessions; buy at the next
open; stop 3 ATR(14) below; trailing stop 4 ATR from the best price of earlier bars; out at the close of the 252nd bar at the latest. One
position per ETF at a time. Real shares, no CFD.

`build()` replays the rule on each ETF's completed daily bars with the backtest engine (bt.engine.run_orders: the same fills, stop-first
and trail) and reports: BUY (the last completed close is a breakout and nothing is held: buy at the next open), HOLD (a position the rule
still holds, with the stop for the next session), SOLD (closed in the last 5 sessions). Written into backtests/book/signals.json by the
nightly job (`book signals --save`), key `breakout_hold`."""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
SPEC = ROOT / "setups" / "search" / "X2501_v1.json"
SOLD_DAYS = 5


def markets() -> list:
    from .etf_trend import markets as m
    return m()


def record() -> dict:
    """Measured results from the search's files (in-sample walk-forward, locked years, unseen-market replication)."""
    out = {}
    S = ROOT / "research" / "search"
    try:
        for c in json.loads((S / "round25.json").read_text())["cells"]:
            r = c["record"]
            out[f"walk_forward_{c['group']}"] = {k: r.get(k) for k in ("trades", "from", "to", "net_r", "won_pct", "ci95")}
    except Exception:
        pass
    try:
        h = json.loads((S / "holdout_X2501_etfs_wide.json").read_text())
        out["locked_years"] = {"trades": h["trades"], "from": "2024-01-01", "to": "2026-11-20", "net_r": h["net_r"], "won_pct": h["won_pct"],
                               "ci95": h["ci95"], "note": "+0.24R without the T-bill ETFs; 2025 carries it; no better than random holds"}
    except Exception:
        pass
    try:
        rep = json.loads((ROOT / "backtests" / "research" / "replicate_x2501.json").read_text())["families"]
        out["unseen_markets"] = {k: {x: v.get(x) for x in ("trades", "from", "to", "net_r", "ci95", "verdict")} | {"from_2010_net_r": (v.get("from_2010") or {}).get("net_r")}
                                 for k, v in rep.items()}
    except Exception:
        pass
    return out


def state(df: pd.DataFrame, spec: dict, cfg: dict, peers: pd.DataFrame, today: pd.Timestamp | None = None) -> dict | None:
    """One ETF's state from completed daily bars (index UTC dates)."""
    from ..bt.engine import run_orders
    from ..bt.rules import atr, orders_for
    df = df.dropna(subset=["Open", "High", "Low", "Close"])
    df = df[df["High"] > df["Low"]]
    if len(df) < 260:
        return None
    df.attrs.update(symbol="", group="etfs_wide")
    e = cfg["entry"]
    orders = orders_for(df, {**cfg, "_peer_closes": peers})
    a = atr(df)
    for od in orders:
        od["atr"] = float(a[od["i"]]) if not np.isnan(a[od["i"]]) else None
    trades = run_orders(df, orders, [], "", "X2501", ("shares",))
    idx = df.index
    last = len(df) - 1
    h, c = df["High"].to_numpy(float), df["Close"].to_numpy(float)
    atr_now = float(a[last])
    base = {"last_bar": str(idx[last].date()), "last_close": round(float(c[last]), 4), "atr": round(atr_now, 4)}
    open_t = next((t for t in trades if "end_of_data" in str(t["exit_reason"])), None)
    if open_t is not None:
        j = int(t_i(open_t, idx, "fill_time"))
        sig = next(od for od in orders if od["i"] == int(t_i(open_t, idx, "signal_time")))
        stop0 = float(open_t["stop"])
        trail = float(sig["trail"])
        stop_next = max(stop0, float(h[j:last + 1].max()) - trail)  # the engine's trail for the next bar: best of earlier bars - 4 ATR
        risk = float(open_t["risk"])
        end_bar = j + int(e.get("max_days", 252)) - 1
        return {**base, "action": "HOLD", "entry_date": str(idx[j].date()), "fill": round(float(open_t["fill"]), 4),
                "first_stop": round(stop0, 4), "stop_next": round(stop_next, 4), "open_r": round(float((c[last] - float(open_t["fill"])) / risk), 2),
                "bars_held": last - j + 1, "time_exit_in_bars": max(0, end_bar - last)}
    # a breakout on the last completed close with nothing held -> buy at the next open (the engine skips the last bar: no next bar yet)
    n = int(e.get("channel", 20))
    top = float(h[last - n:last].max())
    if c[last] > top and not np.isnan(atr_now):
        return {**base, "action": "BUY", "breakout_above": round(top, 4), "stop_if_filled_at_close": round(float(c[last] - e.get("stop_atr", 3) * atr_now), 4),
                "stop_atr": e.get("stop_atr", 3), "trail_atr": e.get("trail_atr", 4)}
    today = (today or pd.Timestamp.now(tz="UTC"))
    recent = [t for t in trades if pd.Timestamp(t["exit_time"]) >= idx[max(0, last - SOLD_DAYS + 1)]]
    if recent:
        t = recent[-1]
        return {**base, "action": "SOLD", "exit_date": str(pd.Timestamp(t["exit_time"]).date()), "exit_reason": str(t["exit_reason"]),
                "entry_date": str(pd.Timestamp(t["fill_time"]).date()), "net_r": round(float(t["net_r_shares"]), 2)}
    return {**base, "action": "OUT", "breakout_above": round(top, 4)}


def t_i(t: dict, idx: pd.DatetimeIndex, key: str) -> int:
    return int(idx.get_loc(pd.Timestamp(t[key])))


def build(store=None, log=print) -> dict:
    from ..data.store import BarStore
    from .walkforward import base_cfg
    store = store or BarStore()
    spec = json.loads(SPEC.read_text())
    cfg = base_cfg(spec)  # raises if the rule changed after registration
    try:
        peers = pd.concat({p: store.load(p, "1d")["Close"] for p in cfg["entry"]["peers"]}, axis=1)
    except Exception:
        peers = pd.DataFrame({p: pd.Series(dtype=float) for p in cfg["entry"]["peers"]})
    rows, missing = [], []
    for s in markets():
        try:
            st = state(store.load(s, "1d"), spec, cfg, peers)
        except Exception as ex:
            log(f"  {s}: {type(ex).__name__}: {str(ex)[:60]}")
            st = None
        if st is None:
            missing.append(s)
            continue
        rows.append({"market": s, **st})
    order = {"BUY": 0, "SOLD": 1, "HOLD": 2, "OUT": 3}
    rows.sort(key=lambda r: (order[r["action"]], r["market"]))
    return {"id": "X2501", "name": "Breakout long hold on ETFs (Invest)", "label": "TRIAL",
            "why_label": "passed its walk-forward, one look at 2024-2026 and a one-look replication on unseen markets, but since 2010 most of "
                         "the gain is US stock funds and its own live record starts 7 Dec 2026: not proven, paper first",
            "how": "Buy an ETF at the next open after it closes above its highest high of the previous 20 sessions. Stop 3 ATR below; then a "
                   "trailing stop 4 ATR below the best price so far; sell after a year at the latest. One position per ETF. Real shares in "
                   "Trading 212 Invest (no nightly CFD fee).",
            "instrument": "Trading 212 Invest: buy the shares (not a CFD)",
            "last_bar": max((r["last_bar"] for r in rows), default=None),
            "counts": {a: sum(r["action"] == a for r in rows) for a in order}, "rows": [r for r in rows if r["action"] != "OUT"],
            "missing": missing, "record": record(),
            "note": "From completed daily bars. Backtest fills were at the next open: a later fill is at a different price, and the stop "
                    "moves with it (3 ATR below the fill). Currencies lost money in every era since 2010; T-bill ETFs (BIL, SHV) have "
                    "stops so tight that their R figures mean little. Today's ETFs only (survivorship)."}

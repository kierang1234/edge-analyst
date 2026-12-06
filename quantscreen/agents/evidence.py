"""The evidence pack: every number the agents see, calculated here in code from completed bars and the setup list. The models only
read it; they never calculate prices, levels or R.

build(setup, snap=None) -> dict (JSON-safe). `snap` is quantscreen.engine.snapshot.build_snapshot's output (closed bars per timeframe);
it's fetched when not given. Anything that can't be computed is written as null with a reason, never guessed."""
from __future__ import annotations

import math

import numpy as np
import pandas as pd

TFS = ("1d", "1h", "15m")


def _num(x, nd=4):
    try:
        x = float(x)
    except (TypeError, ValueError):
        return None
    return None if not math.isfinite(x) else round(x, nd)


def stoch_rsi_k(close: pd.Series, rsi_n: int = 14, stoch_n: int = 14, k: int = 3) -> float | None:
    c = close.astype(float)
    d = c.diff()
    up = d.clip(lower=0).ewm(alpha=1 / rsi_n, adjust=False).mean()
    dn = (-d.clip(upper=0)).ewm(alpha=1 / rsi_n, adjust=False).mean()
    rsi = 100 - 100 / (1 + up / dn.replace(0, np.nan))
    lo, hi = rsi.rolling(stoch_n).min(), rsi.rolling(stoch_n).max()
    st = (rsi - lo) / (hi - lo).replace(0, np.nan) * 100
    v = st.rolling(k).mean()
    return _num(v.iloc[-1], 1) if len(v) else None


def tf_summary(df: pd.DataFrame | None) -> dict:
    """Trend, structure, momentum and volume on one timeframe's completed bars."""
    if df is None or len(df) < 30:
        return {"available": False, "why": "fewer than 30 completed bars"}
    c, h, l = df["Close"].astype(float), df["High"].astype(float), df["Low"].astype(float)
    e21, e50 = c.ewm(span=21, adjust=False).mean(), c.ewm(span=50, adjust=False).mean()
    tr = pd.concat([h - l, (h - c.shift()).abs(), (l - c.shift()).abs()], axis=1).max(axis=1)
    atr = tr.ewm(alpha=1 / 14, adjust=False).mean()
    out = {"available": True, "last_bar_open_utc": str(df.index[-1]), "close": _num(c.iloc[-1]),
           "ema21": _num(e21.iloc[-1]), "ema50": _num(e50.iloc[-1]), "atr14": _num(atr.iloc[-1]),
           "trend": "up" if c.iloc[-1] > e21.iloc[-1] > e50.iloc[-1] else "down" if c.iloc[-1] < e21.iloc[-1] < e50.iloc[-1] else "mixed",
           "stoch_rsi_k": stoch_rsi_k(c), "high_20": _num(h.tail(20).max()), "low_20": _num(l.tail(20).min())}
    try:
        from ..engine.smc.blocks import structure_trend
        st = structure_trend(*(df[k].to_numpy(float) for k in ("Open", "High", "Low", "Close")))
        out["structure"] = {1: "bullish (last BOS up)", -1: "bearish (last BOS down)"}.get(int(st[-1]), "none")
    except Exception:
        out["structure"] = None
    if "Volume" in df and df["Volume"].tail(21).sum() > 0:
        v = df["Volume"].astype(float)
        avg = v.iloc[-21:-1].mean()
        out["volume_vs_20avg"] = _num(v.iloc[-1] / avg, 2) if avg > 0 else None
    else:
        out["volume_vs_20avg"] = None
        out["volume_note"] = "no volume on this feed"
    return out


def session_levels(df15: pd.DataFrame | None, price: float | None) -> dict:
    """Today's (New York trading day) Asia and London highs/lows from 15m bars, only once each session has ended."""
    if df15 is None or len(df15) < 10:
        return {"available": False, "why": "no 15m bars"}
    from ..engine.smc.blocks import SESSIONS_ET, session_levels as lv
    t = lv(df15)
    if t.empty:
        return {"available": False, "why": "no session bars"}
    day = t.index.get_level_values(0).max()
    closed_to = df15.index[-1] + pd.Timedelta(minutes=15)  # the last completed bar's close
    out = {"available": True, "trading_day": str(pd.Timestamp(day).date())}
    for s in ("asia", "london"):
        (h1, m1) = SESSIONS_ET[s][1]
        base = pd.Timestamp(pd.Timestamp(day).date()).tz_localize("America/New_York")
        end = (base - pd.Timedelta(days=1) if s == "asia" else base) + pd.Timedelta(hours=h1, minutes=m1)  # Asia ends at midnight ET
        if (day, s) in t.index and end <= closed_to:
            hi, lo = float(t.loc[(day, s), "high"]), float(t.loc[(day, s), "low"])
            out[s] = {"high": _num(hi), "low": _num(lo),
                      "price_vs": None if price is None else ("above high" if price > hi else "below low" if price < lo else "inside")}
        else:
            out[s] = None
    return out


SETUP_KEYS = ("key", "source", "strategy", "name", "market", "symbol", "side", "timeframe", "status", "order", "entry", "stop", "t1", "t2",
              "r_t1", "r_t2", "cost_r", "invalidation", "valid_until", "engine_action", "verdict", "history_text", "family_label",
              "yours_text", "yours_caution", "quality_passed", "alert", "alert_why", "price")


def reward_risk(setup: dict) -> float | None:
    """The best target's R after costs (the setup list's own r_t2, else r_t1)."""
    for k in ("r_t2", "r_t1"):
        v = _num(setup.get(k), 2)
        if v is not None:
            return v
    return None


def build(setup: dict, snap: dict | None = None) -> dict:
    ev = {"setup": {k: setup.get(k) for k in SETUP_KEYS if k in setup}, "rr_after_costs": reward_risk(setup)}
    ev["quality_checks"] = [{"check": q.get("check"), "ok": q.get("ok")} for q in (setup.get("quality") or [])]
    ev["live_record"] = setup.get("live")
    ctx = setup.get("context") or {}
    ev["backdrop"] = ctx.get("backdrop")
    ev["events"] = ctx.get("events") or []
    ev["headlines"] = ctx.get("news") or []
    ev["filings"] = ctx.get("filings") or []
    ev["filings_note"] = "SEC Form 4 / congress / contracts, dated by when they became public; context only (not tested on indices)"
    if snap is None:
        try:
            from ..engine.snapshot import build_snapshot
            snap = build_snapshot(setup.get("symbol") or setup.get("market"), "trade")
        except Exception as e:  # noqa: BLE001
            snap = None
            ev["bars_error"] = f"{type(e).__name__}"
    bars = (snap or {}).get("bars") or {}
    ev["timeframes"] = {tf: tf_summary(bars.get(tf)) for tf in TFS}
    price = _num(setup.get("price") or setup.get("entry"))
    ev["sessions"] = session_levels(bars.get("15m"), price)
    ev["data"] = {k: (snap or {}).get("data", {}).get(k) for k in ("source", "status", "stale", "badge")} if snap else {"status": "no bars"}
    ev["feed"] = (snap or {}).get("feed")
    ev["note"] = ("All numbers were calculated by code from completed bars. R figures are after estimated Trading 212 costs. "
                  "Past records are not forecasts; win rates exist only where history_text gives them.")
    return ev

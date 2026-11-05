"""Edge Breakout's score (github.com/kierang1234/edge-breakout, app.py score() and swing_levels()),
rebuilt at each day's close from daily bars, then traded with the app's own swing plan.

Rebuilt as in the app: relative volume (full day vs the prior 50-day average), above VWAP (from
hourly bars, so only where hourly history exists), 20-day-high break, 52-week high, float rotation
and share count, 5-day volume build-up, 20-day up/down volume, and the penalties for big gains,
stretch above the 8-day EMA, fading from the high, and price under $2.
Can't be rebuilt from history, so scored as zero: 30-minute volume acceleration, 5-minute spikes,
short interest, earnings dates. Share count is today's (look-ahead), and the app scans the whole
market's movers while this tests a fixed list of large stocks (survivorship bias).
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from ..data.store import BarStore
from ..data.yahoo import YahooBars
from ..journal.stats import summarise
from .engine import run_orders
from .run import save, universe
from .split import holdout_start, load_dev


def _shares(sym: str):
    try:
        from ..providers import YahooProvider
        return (YahooProvider(sym).info() or {}).get("sharesOutstanding")
    except Exception:
        return None


def _daily_vwap(h1: pd.DataFrame) -> pd.Series:
    if h1.empty:
        return pd.Series(dtype=float)
    r = h1[h1["Session"] == "regular"]
    tp = (r["High"] + r["Low"] + r["Close"]) / 3
    d = r.index.tz_convert("America/New_York").date
    g = pd.DataFrame({"pv": tp * r["Volume"], "v": r["Volume"], "d": d}).groupby("d").sum()
    s = g["pv"] / g["v"].replace(0, np.nan)
    s.index = pd.DatetimeIndex(pd.to_datetime(s.index)).tz_localize("UTC")
    return s


def score_frame(df: pd.DataFrame, vwap: pd.Series, shares) -> pd.DataFrame:
    h, l, c, v = df["High"], df["Low"], df["Close"], df["Volume"]
    vol50 = v.shift(1).rolling(50).mean()
    rvol = v / vol50
    buildup = v.shift(1).rolling(5).mean() / vol50
    up = c.diff() > 0
    upv = (v * up).shift(1).rolling(20).sum()
    dnv = (v * (c.diff() < 0)).shift(1).rolling(20).sum()
    updown = upv / dnv.replace(0, np.nan)
    high20 = h.shift(1).rolling(20).max()
    brk = h > high20
    pct52 = (c / h.rolling(252, min_periods=50).max() - 1) * 100
    ema8 = c.ewm(span=8, adjust=False).mean()
    ext = (c / ema8 - 1) * 100
    ch = (c / c.shift(1) - 1) * 100
    rng_ = (h - l).replace(0, np.nan)
    fade = ((h - c) / rng_ * 100).fillna(0)
    vw = vwap.reindex(df.index)
    above = np.where(vw.isna(), np.nan, (c > vw).astype(float))
    rot = v / shares if shares else pd.Series(np.nan, index=df.index)
    pts = np.zeros(len(df))
    pts += np.select([rvol >= 10, rvol >= 5, rvol >= 3, rvol >= 2], [30, 24, 16, 8], 0)
    pts += np.where(above == 1, 8, np.where(above == 0, -6, 0))
    pts += np.where(brk, 10, 0)
    pts += np.where(pct52 >= -3, 6, 0)
    pts += np.select([rot >= 1, rot >= .3], [10, 6], 0)
    if shares:
        pts += 8 if shares < 20e6 else 5 if shares < 60e6 else 0
    pts += np.where(buildup >= 1.5, 6, 0)
    pts += np.where(updown >= 1.5, 5, 0)
    pts += np.select([ch >= 60, ch >= 30], [-12, -5], 0)
    pts += np.where(ext >= 25, -8, 0)
    pts += np.where((fade >= 50) & (ch > 0), -6, 0)
    pts += np.where(c < 2, -5, 0)
    score = np.clip(np.round(pts), 0, 100)
    tr = pd.concat([h - l, (h - c.shift()).abs(), (l - c.shift()).abs()], axis=1).max(axis=1)
    out = pd.DataFrame({"score": score, "change": ch, "vol": v, "close": c, "high": h, "brk": brk, "high20": high20,
                        "low10": l.shift(1).rolling(10).min(), "atr": tr.shift(1).rolling(14).mean(), "ext": ext, "ema8": ema8,
                        "vwap_known": ~vw.isna()}, index=df.index)
    out["verdict"] = np.where(out["score"] >= 65, "Primed", np.where(out["score"] >= 45, "Building", "Weak"))
    return out


def swing_order(i: int, r, valid_days: int) -> dict:
    """swing_levels() from the app, as an order signalled at day i's close."""
    atr = r.atr if r.atr > 0 else r.close * 0.05
    pivot = r.high if r.brk else r.high20
    entry, typ = max(pivot, r.close) * 1.003, "stop"
    stop = max(r.low10, entry - 2.5 * atr)
    if r.ext >= 25:  # too stretched: the app waits for a pullback to the 8-day EMA
        entry, typ = r.ema8 * 1.01, "limit"
        stop = entry - 1.5 * atr
    risk = entry - stop
    if risk <= 0 or risk / entry > 0.15:
        stop = entry * 0.88
    return {"i": i, "side": 1, "type": typ, "entry": entry, "stop": stop, "valid_until": i + valid_days,
            "exit_by": None, "atr": atr}


def run_breakout_score(cfg: dict, store: BarStore | None = None) -> dict:
    store = store or BarStore()
    yb = YahooBars()
    syms = universe(cfg["universe"])
    all_trades, fwd_rows, kept = [], [], 0
    for s in syms:
        for tf in ("1d", "1h"):
            if store.last_ts("yahoo", s, tf) is None:
                try:
                    store.update(s, tf, yb)
                except Exception:
                    pass
        d = load_dev(s, "1d", store)
        if len(d) < 300:
            continue
        kept += 1
        sf = score_frame(d, _daily_vwap(load_dev(s, "1h", store)), _shares(s))
        ok = (sf["change"] > 1) & (sf["vol"] > 300_000) & (sf["close"].between(1, 200)) & sf["atr"].notna() & sf["high20"].notna()
        o, c = d["Open"].to_numpy(float), d["Close"].to_numpy(float)
        for bucket in ("Primed", "Building", "Weak"):
            idx = np.nonzero((ok & (sf["verdict"] == bucket)).to_numpy()[:-1])[0]
            orders = [swing_order(int(i), sf.iloc[i], cfg["entry"]["valid_days"]) | {"max_bars": cfg["exit"]["max_bars"]} for i in idx]
            for t in run_orders(d, orders, cfg["targets"], s, cfg["id"], tuple(cfg["costs"]), daily=True):
                t["bucket"] = bucket
                t["score"] = float(sf["score"].iloc[t["signal_i"]])
                all_trades.append(t)
            for i in idx:
                if i + 5 < len(d):
                    fwd_rows.append({"bucket": bucket, "fwd1": c[i + 1] / o[i + 1] - 1, "fwd5": c[i + 5] / o[i + 1] - 1,
                                     "vwap_known": bool(sf["vwap_known"].iloc[i])})
    t = pd.DataFrame(all_trades)
    f = pd.DataFrame(fwd_rows)
    res = {"setup": cfg["id"], "timeframe": "1d", "hypothesis": cfg["hypothesis"], "symbols": kept, "kind": "buckets",
           "holdout_start": str(holdout_start("1d", store)), "trades": int(len(t)),
           "data_from": str(t["fill_time"].min()) if len(t) else None, "data_to": str(t["fill_time"].max()) if len(t) else None,
           "omitted": ["30-min volume acceleration", "5-min volume spikes", "short interest", "earnings dates"],
           "caveats": ["share count is today's (look-ahead)", "VWAP only where hourly bars exist (~last 3 years)",
                       "fixed list of large US stocks, not the app's whole-market movers (survivorship bias)"]}
    cost = 0.0006
    res["buckets"] = []
    for b in ("Primed", "Building", "Weak"):
        g = t[t["bucket"] == b] if len(t) else t
        fb = f[f["bucket"] == b] if len(f) else f
        row = {"bucket": b, "signals": int(len(fb)), "trades": int(len(g))}
        if len(g):
            row["gross"] = summarise(g["gross_r"].to_numpy())
            row["net_shares"] = summarise(g["net_r_shares"].to_numpy())
        if len(fb):
            row["fwd1_net_pct"] = round(float((fb["fwd1"] - cost).mean() * 100), 3)
            row["fwd5_net_pct"] = round(float((fb["fwd5"] - cost).mean() * 100), 3)
            row["fwd5_up_pct"] = round(float((fb["fwd5"] > cost).mean() * 100), 1)
        res["buckets"].append(row)
    if len(t):
        res["expectancy"] = {"gross": round(float(t["gross_r"].mean()), 4), "shares": round(float(t["net_r_shares"].mean()), 4)}
    return save(cfg, res, t)

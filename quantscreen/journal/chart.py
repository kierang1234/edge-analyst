"""Chart data for one journal plan: the bars it was settled on (same feed, timeframe and price shift),
EMAs, the plan's levels and markers for when it was made, filled and closed, plus measurements of the
path price took (bars held, best/worst excursion, closest approach for plans that never filled)."""
from __future__ import annotations

import time

import pandas as pd

from .explain import _px, feed_for
from .settle import TF_SECONDS, _after_creation, _bars

_CACHE: dict = {}  # (feed, tf) -> (fetched_at, bars)
_CACHE_S = 300
BEFORE = {"15m": 40, "1d": 60}  # bars of context shown before the plan was made
AFTER = {"15m": 30, "1d": 20}   # and after it closed


def _cached_bars(feed: str, tf: str, fetch=_bars) -> pd.DataFrame:
    hit = _CACHE.get((feed, tf))
    if hit and time.time() - hit[0] < _CACHE_S:
        return hit[1]
    df = fetch(feed, tf, 0.0)
    _CACHE[(feed, tf)] = (time.time(), df)
    return df


def _ema(s: pd.Series, n: int) -> pd.Series:
    return s.ewm(span=n, adjust=False).mean()


def _pos(idx: pd.DatetimeIndex, ts: int | None) -> int | None:
    """Index of the bar containing a UTC time (the last bar opening at or before it)."""
    if ts is None:
        return None
    k = idx.searchsorted(pd.Timestamp(ts, unit="s", tz="UTC"), side="right") - 1
    return int(k) if k >= 0 else None


def _covers(idx: pd.DatetimeIndex, k: int | None, ts: int | None, tf: str) -> bool:
    """Is there a bar for that time (not just the last bar before a gap, e.g. a trade outside the feed's hours)?"""
    if k is None or ts is None:
        return False
    span = TF_SECONDS.get(tf, 900) * (1.5 if tf == "1d" else 1)
    return idx[k].timestamp() <= ts < idx[k].timestamp() + span


def path_stats(p: dict, bars: pd.DataFrame) -> dict:
    """Measured from the bars: bars held, best/worst move in R (for trades you closed yourself, which
    weren't settled bar by bar), and how close a never-filled plan came to its entry."""
    out: dict = {}
    entry, stop = p.get("entry"), p.get("stop")
    if entry is None or stop is None or bars.empty:
        return out
    risk = abs(entry - stop) or None
    sgn = 1 if p.get("direction") == "long" else -1
    if p.get("triggered") and p.get("trigger_utc") and p.get("exit_utc"):
        tf = p.get("settle_tf") or "15m"
        a, b = _pos(bars.index, p["trigger_utc"]), _pos(bars.index, p["exit_utc"])
        if not (_covers(bars.index, a, p["trigger_utc"], tf) and _covers(bars.index, b, p["exit_utc"], tf)):
            out["no_bars"] = True  # the feed has no bars for when it was open: don't measure from the wrong ones
        elif b >= a:
            out["bars_held"] = b - a + 1
            seg = bars.iloc[a:b + 1]
            fill = p.get("fill_price") or entry
            if risk:
                fav = (seg["High"].max() - fill) if sgn > 0 else (fill - seg["Low"].min())
                adv = (fill - seg["Low"].min()) if sgn > 0 else (seg["High"].max() - fill)
                out["mfe_r"], out["mae_r"] = round(float(max(0.0, fav / risk)), 3), round(float(max(0.0, adv / risk)), 3)
    elif p.get("exit_reason") == "not_triggered" and risk:
        after = _after_creation(bars, p["created_utc"], p.get("settle_tf") or "15m").iloc[: p.get("trigger_window_bars") or 1]
        if len(after):
            if p.get("entry_type") == "limit":  # needed price to come back to the entry
                gap = (after["Low"].min() - entry) if sgn > 0 else (entry - after["High"].max())
            else:  # stop entry: needed price to push through it
                gap = (entry - after["High"].max()) if sgn > 0 else (after["Low"].min() - entry)
            out["closest_r"] = round(float(max(0.0, gap / risk)), 3)
    return out


def plan_chart(p: dict, fetch=_bars) -> dict:
    tf = p.get("settle_tf") or "15m"
    feed = p.get("price_feed") or p.get("market")
    if p.get("source") in ("manual", "import") and not p.get("price_shift"):
        feed = feed_for(feed)  # older hand entries stored the market name ("US100") as the feed
    raw = _cached_bars(feed, tf, fetch)
    if raw is None or raw.empty:
        return {"error": f"No price history for {feed}."}
    df = raw + (p.get("price_shift") or 0.0)
    close = df["Close"]
    df = df.assign(e8=_ema(close, 8), e21=_ema(close, 21), e50=_ema(close, 50))
    made = _pos(df.index, p["created_utc"])
    if made is None:
        span = "60 days" if tf == "15m" else "its history"
        return {"error": f"This plan is older than the {tf} price history available for {feed} ({span}), so it can't be drawn."}
    end_ts = p.get("exit_utc") or (p.get("settled_utc") if p.get("status") == "settled" else None)
    end = _pos(df.index, end_ts) if end_ts else len(df) - 1
    end = max(made, end if end is not None else len(df) - 1)
    lo, hi = max(0, made - BEFORE[tf]), min(len(df), end + AFTER[tf] + 1)
    win = df.iloc[lo:hi]
    rows = [{"t": int(ts.timestamp()), "o": round(float(r.Open), 6), "h": round(float(r.High), 6), "l": round(float(r.Low), 6),
             "c": round(float(r.Close), 6), "e8": round(float(r.e8), 6), "e21": round(float(r.e21), 6), "e50": round(float(r.e50), 6)}
            for ts, r in win.iterrows()]
    def bar_t(ts):
        k = _pos(df.index, ts)
        return int(df.index[k].timestamp()) if _covers(df.index, k, ts, tf) else None
    long_ = p.get("direction") == "long"
    markers = [{"time": bar_t(p["created_utc"]), "position": "belowBar" if long_ else "aboveBar", "shape": "circle", "color": "#8b8b8b", "text": "Plan made"}]
    if p.get("triggered") and p.get("trigger_utc"):
        markers.append({"time": bar_t(p["trigger_utc"]), "position": "belowBar" if long_ else "aboveBar",
                        "shape": "arrowUp" if long_ else "arrowDown", "color": "#2f7ef5", "text": f"Entry {_px(p.get('fill_price') or p['entry'])}"})
    if p.get("exit_utc") and p.get("exit_price") is not None:
        r = p.get("realised_r") or 0
        markers.append({"time": bar_t(p["exit_utc"]), "position": "aboveBar" if long_ else "belowBar",
                        "shape": "square", "color": "#22a06b" if r > 0 else "#e5484d", "text": f"Exit ({p.get('exit_reason')}) {r:+.2f}R"})
    missing = [{"Plan": "plan made"}.get(m["text"].split()[0], m["text"].split()[0]) for m in markers if not m["time"]]
    markers = sorted([m for m in markers if m["time"]], key=lambda m: m["time"])
    lines = [{"price": p["entry"], "title": "Entry", "color": "#2f7ef5"}, {"price": p["stop"], "title": "Stop", "color": "#e5484d"},
             {"price": p["tp1"], "title": "Target 1", "color": "#22a06b"}]
    if p.get("tp2"):
        lines.append({"price": p["tp2"], "title": "Target 2", "color": "#22a06b"})
    note = f"{tf} bars from {feed}" + (f", shifted {p['price_shift']:+g} to the plan's price basis" if p.get("price_shift") else "")
    if p.get("source") in ("manual", "import"):
        note += ". Your broker's prices can differ from this feed by a few points (spread, CFD basis), so the lines may sit slightly off the candles"
    if missing:
        note += f". {feed} has no {tf} bars at the time of: {', '.join(missing)} (outside its trading hours), so those aren't marked"
    return {"tf": tf, "feed": feed, "intraday": tf != "1d", "bars": rows, "markers": markers, "lines": lines,
            "note": note + ".", "path": path_stats(p, df), "bar_seconds": TF_SECONDS.get(tf)}

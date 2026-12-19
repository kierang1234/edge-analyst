"""Settle open plans from later bars.

Entry: market = the next bar's open; stop = the first bar that trades through the entry (fills at the
entry, or at the open if price gapped through it); limit = the first bar that touches the entry (or
better, if it gapped). Not filled within the trigger window: not_triggered.
After the fill, bar by bar: a bar touching both the stop and TP1 counts as stopped; a gap through the
stop fills at that bar's open. Neither within max_hold_bars: closed at the last bar's close.
R is measured against the planned risk |entry - stop|; realised R subtracts the cost.
"""
from __future__ import annotations

import time

import numpy as np
import pandas as pd

from .db import Journal

TF_SECONDS = {"15m": 900, "1d": 86400}


def session_name(ts: pd.Timestamp) -> str:
    """Trading session at a UTC time, in New York terms."""
    et = ts.tz_convert("America/New_York")
    m = et.hour * 60 + et.minute
    if et.dayofweek >= 5:
        return "weekend"
    if 570 <= m < 960:
        return "US regular"
    if 960 <= m < 1200:
        return "US post-market"
    if 180 <= m < 570:
        return "London / US pre-market"
    return "Asia"


def _after_creation(bars: pd.DataFrame, created_utc: int, settle_tf: str) -> pd.DataFrame:
    created = pd.Timestamp(created_utc, unit="s", tz="UTC")
    if settle_tf == "1d":  # daily bars: the next session after the day the plan was made (New York date)
        day = created.tz_convert("America/New_York").date()
        return bars[np.asarray(bars.index.date) > day]
    return bars[bars.index >= created]


# 19 Dec 2026 (strategy lab plumbing check): Yahoo's 15m bars for thin ETF proxies arrive late or are revised during the session
# (CORN, 18 Dec: 12 virtual shorts were settled at 17:xx UTC from a 17:30 bar that opened above their stops, 0R gross; the revised
# bars fill them at the 17:15 bar and stop them at 17:30, about -1R gross each). Live-scanner virtual trades (source 'paper', flat
# by exit_by_utc) therefore settle only once the session has been closed this long. Other plans settle as before.
PAPER_SETTLE_DELAY_S = 2 * 3600


def settle_plan(plan: dict, bars: pd.DataFrame, now: pd.Timestamp | None = None) -> dict | None:
    """bars: completed bars on the plan's price basis (UTC index; daily bars stamped with their date).
    Returns the settlement fields, or None while the plan is still running."""
    if bars.empty or bars.index[0].timestamp() > plan["created_utc"]:
        return {"status": "settled", "exit_reason": "no_data", "triggered": 0}  # history doesn't reach back that far
    after = _after_creation(bars, plan["created_utc"], plan["settle_tf"])
    sgn = 1 if plan["direction"] == "long" else -1
    entry, stop, tp1 = plan["entry"], plan["stop"], plan["tp1"]
    risk = abs(entry - stop)
    o, h, l, c = (after[k].to_numpy(float) for k in ("Open", "High", "Low", "Close"))
    fav, adv, op = (h, l, o) if sgn > 0 else (-l, -h, -o)  # in "long" terms
    e, s_, t1 = sgn * entry, sgn * stop, sgn * tp1
    # optional (live paper setups): flat by exit_by_utc, i.e. only bars opening before it count, closed at the last one's close
    cap = plan.get("exit_by_utc")
    n = len(after) if not cap else int((after.index < pd.Timestamp(int(cap), unit="s", tz="UTC")).sum())
    now = now or pd.Timestamp.now(tz="UTC")
    if cap and plan.get("source") == "paper" and now.timestamp() < int(cap) + PAPER_SETTLE_DELAY_S:
        return None  # live-scanner virtual trades settle only from the finished session's bars (see PAPER_SETTLE_DELAY_S)
    capped = bool(cap) and (n < len(after) or now.timestamp() >= int(cap))  # no more bars can count
    # --- fill
    win = plan["trigger_window_bars"]
    k, fill = None, None
    for i in range(min(win, n)):
        if plan["entry_type"] == "market":
            k, fill = i, op[i]
        elif plan["entry_type"] == "stop" and fav[i] >= e:
            k, fill = i, max(e, op[i])
        elif plan["entry_type"] == "limit" and adv[i] <= e:
            k, fill = i, min(e, op[i])
        if k is not None:
            break
    if k is None:
        if n >= win or capped:
            return {"status": "settled", "triggered": 0, "exit_reason": "not_triggered", "settled_utc": int(time.time())}
        return None
    # --- manage the trade
    hold = plan["max_hold_bars"]
    end = min(k + hold, n)
    scale = bool(plan.get("scale_half")) and plan.get("tp2") is not None
    t2 = sgn * plan["tp2"] if scale else None
    mfe = mae = 0.0
    exit_px, reason, j = None, None, None
    half = None  # scale-out: the price the first half closed at (tp1)
    for i in range(k, end):
        mfe = max(mfe, (fav[i] - fill) / risk)
        mae = max(mae, (fill - adv[i]) / risk)
        ref = op[i] if i > k else fill  # the first price this bar could exit at
        if adv[i] <= s_:  # stop first, even if the target was also touched in this bar
            exit_px = min(s_, ref)  # a gap through the stop fills at the worse price
            reason, j = ("tp1+stop" if half is not None else "stop"), i
            break
        if half is None and fav[i] >= t1:
            if not scale:
                exit_px, reason, j = max(t1, ref), "tp1", i  # the target is a limit: a gap past it fills at the better price
                break
            half = max(t1, ref)
        if half is not None and fav[i] >= t2:
            exit_px, reason, j = max(t2, ref), "tp2", i
            break
    if reason is None:
        if end - k < hold and not capped:
            return None  # still running
        j = end - 1
        exit_px, reason = sgn * c[j], ("tp1+time" if half is not None else "time")
    gross = (exit_px - fill) / risk if half is None else 0.5 * (half - fill) / risk + 0.5 * (exit_px - fill) / risk
    return {"status": "settled", "triggered": 1, "trigger_utc": int(after.index[k].timestamp()), "fill_price": float(sgn * fill),
            "exit_utc": int(after.index[j].timestamp()), "exit_price": float(sgn * exit_px), "exit_reason": reason,
            "gross_r": round(float(gross), 4), "realised_r": round(float(gross - (plan.get("cost_points") or 0) / risk), 4),
            "mfe_r": round(float(mfe), 3), "mae_r": round(float(mae), 3),
            "session": session_name(after.index[k]), "settled_utc": int(time.time())}


def _bars(feed: str, settle_tf: str, shift: float) -> pd.DataFrame:
    from ..providers import YahooProvider
    y = YahooProvider(feed)
    df = y.prices("60d", "15m") if settle_tf == "15m" else y.prices("max", "1d")
    df = df[["Open", "High", "Low", "Close"]].dropna()
    if settle_tf == "1d":
        idx = pd.DatetimeIndex(df.index.tz_localize(None).normalize() if df.index.tz is not None else df.index.normalize())
        df.index = idx.tz_localize("UTC")
        today = pd.Timestamp.now(tz="America/New_York")
        if len(df) and df.index[-1].date() >= today.date() and today.hour < 17:
            df = df.iloc[:-1]  # today's session isn't finished
    else:
        df.index = df.index.tz_convert("UTC")
        df = df[df.index + pd.Timedelta(seconds=TF_SECONDS["15m"]) <= pd.Timestamp.now(tz="UTC")]
    return df + shift


def settle_open(j: Journal, fetch=_bars, source: str | None = None) -> dict:
    """Settle every open plan it can (only one source's, if given). fetch(feed, settle_tf, shift) -> bars (swappable for tests)."""
    open_ = j.plans("status='open' AND source=?", (source,), limit=5000) if source else j.plans("status='open'", limit=5000)
    open_ = sorted(open_, key=lambda p: (str(p["price_feed"]), str(p["settle_tf"])))  # one market's bars in memory at a time
    cache: dict = {}
    done = still = failed = 0
    for p in open_:
        feed = p["price_feed"]
        if p.get("source") in ("manual", "import") and not p.get("price_shift"):
            from .explain import feed_for
            feed = feed_for(feed)  # older hand entries stored the market name ("US100"), which has no bars
        key = (feed, p["settle_tf"])
        try:
            if key not in cache:
                cache.clear()  # plans are grouped by market: the previous market's bars are no longer needed
                cache[key] = fetch(feed, p["settle_tf"], 0.0)
            res = settle_plan(p, cache[key] + (p["price_shift"] or 0.0))
        except Exception:
            failed += 1
            continue
        if res is None:
            still += 1
        else:
            j.update_plan(p["id"], **res)
            done += 1
    return {"settled": done, "still_open": still, "failed": failed}

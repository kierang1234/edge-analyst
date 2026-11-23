"""Closed candles and data freshness (Phase 1).

Signals use closed candles only: a bar counts once its period has ended. A forming candle may be drawn on a chart,
never used in a call. Every bar set the dashboards use carries a freshness record: source, fetch time, last bar,
expected feed delay, age, and a status: live / delayed / stale / closed. Intraday calls are downgraded to
"WAIT: data stale" when the newest data is older than one bar of the trigger timeframe plus one 5-minute bar.
"""
from __future__ import annotations

import pandas as pd

TF_MIN = {"1m": 1, "5m": 5, "15m": 15, "1h": 60, "1H": 60, "4h": 240, "4H": 240}
ET = "America/New_York"

# Typical delay of Yahoo's feed by instrument type (minutes): CME / COMEX / NYMEX futures ~10, European cash
# indices and the VIX ~15. US stocks, ETFs, FX and crypto are close to real time.
def expected_delay(source: str) -> int:
    s = (source or "").upper()
    if s.endswith("=F"):
        return 10
    if s in ("^GDAXI", "^FTSE", "^VIX", "^STOXX50E", "^FCHI", "^N225", "^HSI"):
        return 15
    return 0


def closed_intraday(df: pd.DataFrame, tf: str, now: pd.Timestamp | None = None) -> pd.DataFrame:
    """Drop bars whose period hasn't ended (index = bar open time, timezone-aware)."""
    if df is None or df.empty:
        return df
    now = now if now is not None else pd.Timestamp.now(tz="UTC")
    end = df.index + pd.Timedelta(minutes=TF_MIN[tf])
    return df[end <= now.tz_convert(df.index.tz)]


def closed_daily(df: pd.DataFrame, now: pd.Timestamp | None = None, close_hour_et: int = 17) -> pd.DataFrame:
    """Drop today's daily bar until the session is over (17:00 ET covers US cash at 16:00 and the CME futures day)."""
    if df is None or df.empty:
        return df
    now_et = (now if now is not None else pd.Timestamp.now(tz="UTC")).tz_convert(ET)
    idx = df.index.tz_convert(ET) if df.index.tz is not None else df.index.tz_localize(ET)
    today = now_et.normalize().date()
    forming = (idx.date >= today) & (now_et.hour < close_hour_et) if now_et.weekday() < 5 else idx.date > today
    return df[~pd.Series(forming, index=df.index).to_numpy()]


def closed_period(df: pd.DataFrame, now: pd.Timestamp | None = None) -> pd.DataFrame:
    """Weekly ('W-FRI') or monthly ('ME') bars labelled with the period's END date: drop the one still running."""
    if df is None or df.empty:
        return df
    today = (now if now is not None else pd.Timestamp.now(tz="UTC")).tz_convert(ET).tz_localize(None).normalize()
    idx = df.index.tz_localize(None) if df.index.tz is not None else df.index
    return df[idx.normalize() < today]


def freshness(last_bar_open: pd.Timestamp | None, source: str, trigger_tf: str = "15m",
              now: pd.Timestamp | None = None, market_open: bool = True, fetched: pd.Timestamp | None = None,
              last_closed_end: pd.Timestamp | None = None) -> dict:
    """How old the newest data is and what that means for a call. last_bar_open: the newest bar of the finest
    timeframe fetched (5m), forming or not; its age is measured from its open time. last_closed_end: when the newest
    CLOSED trigger-timeframe bar (the one signals use) ended. A live feed whose last closed trigger bar is older than the
    limit (the first bar of a session still forming, e.g. 09:30-09:45 New York after a weekend gap) is "waiting": the
    calls would be built on the previous session's prices, so they pause (found 23 Nov 2026: NVDA +26% at the open
    while the card showed Friday's close as Live)."""
    now = now if now is not None else pd.Timestamp.now(tz="UTC")
    delay = expected_delay(source)
    limit = TF_MIN[trigger_tf] + 5
    if last_bar_open is None:
        return {"source": source, "status": "stale", "age_min": None, "expected_delay_min": delay, "stale": True,
                "badge": "No data", "fetched_utc": (fetched or now).isoformat(timespec="seconds")}
    age = max(0.0, (now - last_bar_open.tz_convert("UTC")).total_seconds() / 60)
    if not market_open:
        status, badge = "closed", f"Market closed: last data {age / 60:.1f} h old" if age >= 90 else f"Market closed: last data {age:.0f} min old"
    elif age > limit:
        status, badge = "stale", f"Stale: {age:.0f} min old, calls paused"
    elif last_closed_end is not None and (now - last_closed_end.tz_convert("UTC")).total_seconds() / 60 > limit:
        gap = (now - last_closed_end.tz_convert("UTC")).total_seconds() / 60
        when = f"{gap / 60:.1f} h" if gap >= 90 else f"{gap:.0f} min"
        status, badge = "waiting", f"Waiting for the first closed {trigger_tf} bar: the last one ended {when} ago, calls paused"
    elif age > 6:
        status, badge = "delayed", f"Delayed {age:.0f} min" + (" (exchange delay)" if delay else "")
    else:
        status, badge = "live", "Live"
    return {"source": source, "status": status, "age_min": round(age, 1), "expected_delay_min": delay,
            "stale_after_min": limit, "trigger_tf": trigger_tf, "stale": status in ("stale", "closed", "waiting"),
            "last_bar_utc": last_bar_open.tz_convert("UTC").isoformat(timespec="minutes"),
            "fetched_utc": (fetched or now).isoformat(timespec="seconds"), "badge": badge,
            **({"last_closed_utc": last_closed_end.tz_convert("UTC").isoformat(timespec="minutes")} if last_closed_end is not None else {})}

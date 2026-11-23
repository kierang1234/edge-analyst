"""Everything the engine may look at, as it stood at one moment.

`build_snapshot(symbol, mode, as_of=None)` is the only place the engine's data comes from, live or in a replay:
- bars per timeframe from the analysis feed (index futures shifted to the cash level, cash for stocks), CLOSED by as_of;
- the market backdrop's daily bars (QQQ, SPY, VIX, 10-year yield, dollar index, the stock's sector ETF), closed by as_of;
- scheduled events from the calendar (dates are announced in advance; filings by their public date);
- the trading cost row, the freshness record, and the instrument spec.
With as_of set, no bar that opens at or after as_of is kept, and no bar that hadn't closed by then (`guard()` checks this).
Pre-loaded bars (`bars=`, `ctx_bars=`) let the backtester replay without downloading, through the same code.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from concurrent.futures import ThreadPoolExecutor

from ..data.fresh import TF_MIN, freshness
from ..data.sessions import clock, market_open
from ..instruments import resolve

ET = "America/New_York"
TF_FETCH = {"15m": ("60d", "15m"), "1h": ("730d", "1h"), "1d": ("max", "1d"), "1w": ("max", "1d")}
# The engine sees the same number of recent bars live and in a replay (enough for EMA 200 and 100-bar percentiles)
WINDOW = {"15m": 700, "1h": 700, "1d": 400, "1w": 300, "ctx": 300}
CTX = ["QQQ", "SPY", "^VIX", "^TNX", "DX-Y.NYB", "EURUSD=X"]


class LookAhead(AssertionError):
    """A bar from after as_of reached the engine."""


def _tf_min(tf: str) -> int:
    return {"1d": 1440, "1w": 10080}.get(tf) or TF_MIN[tf]


def cut(df: pd.DataFrame, tf: str, as_of: pd.Timestamp) -> pd.DataFrame:
    """Bars that had closed by as_of. Daily bars close at 17:00 ET (covers US cash at 16:00 and the CME day)."""
    if df is None or df.empty:
        return df
    idx = df.index if df.index.tz is not None else df.index.tz_localize(ET)
    if tf in ("1d", "1w"):  # a day closes at 17:00 ET; a week (stamped Monday) on Friday at 17:00 ET
        end = idx.tz_convert(ET).normalize() + pd.Timedelta(days=4 if tf == "1w" else 0, hours=17)
    else:
        end = idx + pd.Timedelta(minutes=_tf_min(tf))
    out = df[np.asarray(end <= as_of)]
    if out.index.tz is None:
        out = out.tz_localize(ET)
    return out


def guard(snap: dict) -> None:
    """Raise LookAhead if any bar in the snapshot hadn't closed by its as_of. Tests and the replay call this."""
    a = snap["as_of"]
    for name, group in (("bars", snap["bars"]), ("ctx_bars", snap.get("ctx_bars") or {})):
        for key, df in group.items():
            if df is None or df.empty:
                continue
            tf = key if name == "bars" else "1d"
            if not cut(df, tf, a).index.equals(df.index):
                raise LookAhead(f"{name}[{key}] has bars after as_of {a}")


def _yahoo(sym: str, period: str, interval: str) -> pd.DataFrame:
    from ..providers import YahooProvider
    df = YahooProvider(sym).prices(period, interval)
    rep = list(df.attrs.get("volume_repaired_at") or [])
    df = df[["Open", "High", "Low", "Close", "Volume"]].dropna(subset=["Close"]).copy()
    if df.index.tz is None:
        df.index = df.index.tz_localize(ET)
    df.attrs["volume_repaired_at"] = rep
    return df


def _basis(spec: dict) -> float:
    """Cash minus futures over recent overlapping 5-minute bars, so futures levels read at the cash index's level."""
    try:
        c, f = _yahoo(spec["cash"], "5d", "5m"), _yahoo(spec["fut"], "5d", "5m")
        j = c[["Close"]].join(f[["Close"]], how="inner", lsuffix="_c", rsuffix="_f").iloc[-240:]
        return float((j["Close_c"] - j["Close_f"]).median()) if len(j) >= 10 else 0.0
    except Exception:
        return 0.0


def _shift(df: pd.DataFrame, b: float) -> pd.DataFrame:
    if not b:
        return df
    out = df.copy()
    for k in ("Open", "High", "Low", "Close"):
        out[k] = out[k] + b
    return out


def sector_of(symbol: str) -> str | None:
    from ..context import sector_etf
    try:
        return sector_etf(symbol)
    except Exception:
        return None


def build_snapshot(symbol: str, mode: str = "trade", as_of: pd.Timestamp | str | None = None, bars: dict | None = None,
                   ctx_bars: dict | None = None, events: list | None = None, basis: float | None = None) -> dict:
    live = as_of is None
    now = pd.Timestamp.now(tz="UTC")
    as_of = now if live else pd.Timestamp(as_of)
    as_of = as_of.tz_localize("UTC") if as_of.tz is None else as_of.tz_convert("UTC")
    spec = resolve(symbol)
    feed = spec.get("fut") or spec["cash"]
    is_stock = spec["kind"] not in ("index", "commodity", "fx", "crypto")
    tfs = ("15m", "1h", "1d") if mode == "trade" else ("1d", "1w")

    raw = {}
    if bars is None:
        # one feed for every timeframe (futures shifted to the cash level), so live and replay agree; fetched in parallel
        with ThreadPoolExecutor(max_workers=4) as ex:
            fb = ex.submit(_basis, spec) if (spec.get("fut") and basis is None) else None
            jobs = {tf: ex.submit(_yahoo, feed, *TF_FETCH[tf]) for tf in tfs}
            b = fb.result() if fb else (basis or 0.0)
            for tf, j in jobs.items():
                df = j.result()
                raw[tf] = df if feed == spec["cash"] else _shift(df, b)
        if "1w" in raw:
            d = raw["1w"]
            raw["1w"] = d.resample("W-FRI").agg({"Open": "first", "High": "max", "Low": "min", "Close": "last", "Volume": "sum"}).dropna()
            raw["1w"].index = raw["1w"].index - pd.Timedelta(days=4)  # stamp each week with its Monday (bar open)
    else:
        b, raw = (basis or 0.0), dict(bars)
    newest = None
    if live and mode == "trade":  # how fresh the feed is, to 5 minutes
        try:
            newest = _yahoo(feed, "1d", "5m").index[-1]
        except Exception:
            newest = raw["15m"].index[-1] if len(raw.get("15m", [])) else None
    repaired = [t for t in (raw.get("15m").attrs.get("volume_repaired_at") or [] if raw.get("15m") is not None else [])
                if pd.Timestamp(t).tz_convert(ET).date() == as_of.tz_convert(ET).date()]
    closed = {tf: cut(df, tf, as_of).iloc[-WINDOW[tf]:] for tf, df in raw.items()}

    sector = sector_of(spec["symbol"]) if is_stock and ctx_bars is None else None
    if ctx_bars is None:
        names = CTX + ([sector] if sector else []) + ([spec["symbol"]] if is_stock and mode == "trade" else [])

        def one(sym):
            try:
                return sym, _yahoo(sym, "2y", "1d")
            except Exception:
                return sym, None
        with ThreadPoolExecutor(max_workers=8) as ex:
            ctx_bars = {k: v for k, v in ex.map(one, names) if v is not None}
    ctx_closed = {s: cut(df, "1d", as_of).iloc[-WINDOW["ctx"]:] for s, df in ctx_bars.items()}

    if events is None:
        try:
            from ..altdata.snapshot import load_for_site
            events = (load_for_site() or {}).get("events", [])
        except Exception:
            events = []

    from ..data.costs import cost_row
    trigger = "15m" if mode == "trade" else "1d"
    open_now = market_open(as_of, spec["session"], spec["kind"])
    if live:
        c15 = closed.get("15m")
        last_closed = c15.index[-1] + pd.Timedelta(minutes=15) if c15 is not None and len(c15) else None
        fresh = freshness(newest, feed if mode == "trade" else spec["cash"], "15m", as_of, open_now, last_closed_end=last_closed) if mode == "trade" else \
            {"source": spec["cash"], "status": "live", "stale": False, "badge": "Daily bars (closed sessions)"}
    else:
        fresh = {"source": f"replay of {feed}", "status": "replay", "stale": False, "badge": f"Replay as of {as_of:%Y-%m-%d %H:%M} UTC"}
    snap = {"symbol": spec["symbol"], "name": spec["name"], "spec": spec, "mode": mode, "as_of": as_of, "live": live,
            "feed": feed, "basis": b, "bars": closed, "ctx_bars": ctx_closed, "sector": sector, "is_stock": is_stock,
            "events": events, "cost": cost_row(spec["symbol"]), "market_open": open_now,
            "data": fresh, "clock": clock(as_of), "trigger_tf": trigger}
    if repaired:  # bad volume prints today (see data/integrity.py): RVOL and volume factors can't be trusted
        snap["data"] = {**snap["data"], "volume_repaired_today": repaired}
    guard(snap)
    return snap

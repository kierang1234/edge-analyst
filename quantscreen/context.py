"""Market context (Phase 1): the backdrop every call is made against, from closed daily bars.

QQQ and SPY trend (daily and 1-hour bias scores), VIX level and change, the US 10-year yield and the dollar index
direction over 5 sessions, and for a stock its sector ETF and relative strength against it and QQQ over 20 sessions.
Descriptive only: none of this has been tested as a predictor; the decision engine (Phase 2) decides how to use it.
Cached for 5 minutes. Anything that can't be fetched says so instead of being filled in.
"""
from __future__ import annotations

import threading
import time

import pandas as pd

from .bias import _label, score_frame
from .data.fresh import closed_daily, closed_intraday
from .providers import YahooProvider

TTL_S = 300
_CACHE: dict = {}
_LOCK = threading.Lock()

SECTOR_ETF = {"Technology": "XLK", "Communication Services": "XLC", "Consumer Cyclical": "XLY", "Consumer Defensive": "XLP",
              "Healthcare": "XLV", "Financial Services": "XLF", "Industrials": "XLI", "Energy": "XLE", "Utilities": "XLU",
              "Real Estate": "XLRE", "Basic Materials": "XLB"}
# Company profiles are often blocked from cloud servers, so the names you trade most are mapped here.
KNOWN_SECTOR = {**{t: "SMH" for t in ("NVDA", "AMD", "AVGO", "INTC", "MU", "QCOM", "TXN", "AMAT", "LRCX", "KLAC", "ADI", "MRVL",
                                       "NXPI", "MCHP", "ON", "ASML", "ARM", "TSM", "SMCI")},
                **{t: "XLK" for t in ("AAPL", "MSFT", "ADBE", "CRM", "ORCL", "INTU", "NOW", "PANW", "CRWD", "FTNT", "PLTR", "SNPS", "CDNS")},
                **{t: "XLC" for t in ("GOOGL", "GOOG", "META", "NFLX", "TMUS", "EA", "TTWO", "WBD")},
                **{t: "XLY" for t in ("AMZN", "TSLA", "BKNG", "SBUX", "MAR", "ABNB", "LULU", "ROST", "ORLY")},
                "BE": "XLI", "COST": "XLP", "PEP": "XLP"}
VIX_BUCKETS = ((15, "calm"), (20, "normal"), (25, "elevated"), (999, "high"))


def _daily(sym: str) -> pd.DataFrame:
    d = YahooProvider(sym).prices("1y")
    d = d.copy()
    if d.index.tz is None:
        d.index = d.index.tz_localize("America/New_York")
    return closed_daily(d.dropna(subset=["Close"]))


def _chg(d: pd.DataFrame, n: int) -> float | None:
    return round(float(d["Close"].iloc[-1] / d["Close"].iloc[-1 - n] - 1) * 100, 2) if len(d) > n else None


def _trend(sym: str) -> dict:
    d = _daily(sym)
    h = YahooProvider(sym).prices("60d", "1h").dropna(subset=["Close"])
    h = closed_intraday(h, "1h")
    day, hour = score_frame(d.iloc[-300:], "Daily"), score_frame(h.iloc[-300:], "1H")
    return {"symbol": sym, "close": round(float(d["Close"].iloc[-1]), 2), "as_of": str(d.index[-1].date()),
            "daily": day.get("score"), "daily_bias": day.get("bias"), "hourly": hour.get("score"), "hourly_bias": hour.get("bias"),
            "chg_1d_pct": _chg(d, 1), "chg_5d_pct": _chg(d, 5)}


def _direction(sym: str, name: str, unit: str = "") -> dict:
    d = _daily(sym)
    c5 = _chg(d, 5)
    word = "rising" if (c5 or 0) > 0.25 else "falling" if (c5 or 0) < -0.25 else "flat"
    return {"symbol": sym, "name": name, "level": round(float(d["Close"].iloc[-1]), 2), "unit": unit, "chg_5d_pct": c5,
            "direction": word, "as_of": str(d.index[-1].date())}


def _vix() -> dict:
    d = _daily("^VIX")
    lvl = float(d["Close"].iloc[-1])
    return {"level": round(lvl, 2), "chg_1d_pct": _chg(d, 1), "bucket": next(b for lim, b in VIX_BUCKETS if lvl < lim),
            "as_of": str(d.index[-1].date()), "note": "Yahoo's VIX is about 15 minutes delayed; closed daily bars are used"}


def sector_etf(ticker: str) -> str | None:
    t = ticker.upper()
    if t in KNOWN_SECTOR:
        return KNOWN_SECTOR[t]
    try:
        return SECTOR_ETF.get((YahooProvider(t).info() or {}).get("sector"))
    except Exception:
        return None


def relative_strength(ticker: str, etf: str | None, n: int = 20) -> dict:
    """The stock's n-session return minus its sector ETF's and minus QQQ's, in percentage points."""
    out = {"window_sessions": n}
    try:
        r = _chg(_daily(ticker), n)
        out["return_pct"] = r
        for name, sym in (("vs_sector", etf), ("vs_qqq", "QQQ")):
            if sym and r is not None:
                o = _chg(_daily(sym), n)
                out[name] = round(r - o, 2) if o is not None else None
    except Exception as e:
        out["error"] = f"unavailable ({type(e).__name__})"
    return out


def _safe(fn, *a):
    try:
        return fn(*a)
    except Exception as e:
        return {"error": f"unavailable ({type(e).__name__})"}


def market_context(ticker: str | None = None) -> dict:
    """The backdrop for one ticker (or just the market when ticker is None). Cached 5 minutes."""
    key = (ticker or "").upper()
    with _LOCK:
        hit = _CACHE.get(key)
        if hit and time.time() - hit[0] < TTL_S:
            return hit[1]
    out = {"qqq": _safe(_trend, "QQQ"), "spy": _safe(_trend, "SPY"), "vix": _safe(_vix),
           "us10y": _safe(_direction, "^TNX", "US 10-year yield", "%"), "dxy": _safe(_direction, "DX-Y.NYB", "Dollar index"),
           "built_utc": pd.Timestamp.now(tz="UTC").isoformat(timespec="seconds"),
           "note": "Closed daily bars (and closed 1-hour bars for the hourly bias). Descriptive context, untested as a predictor."}
    if key and key not in ("QQQ", "SPY", "US100", "US500", "US30", "US2000"):
        etf = sector_etf(key)
        out["sector"] = {"etf": etf, **(_safe(_trend, etf) if etf else {"error": "sector unknown"})}
        out["relative_strength"] = relative_strength(key, etf)
    out["summary"] = summary(out)
    with _LOCK:
        _CACHE[key] = (time.time(), out)
    return out


def summary(c: dict) -> list:
    """Plain lines, from the numbers above only."""
    lines = []
    q = c.get("qqq") or {}
    if "daily" in q:
        lines.append(f"QQQ: daily {q['daily_bias'].lower()} ({q['daily']:+.1f}), 1-hour {str(q.get('hourly_bias') or 'n/a').lower()}, "
                     f"{q['chg_1d_pct']:+.2f}% on the last closed day")
    v = c.get("vix") or {}
    if "level" in v:
        lines.append(f"VIX {v['level']:.1f} ({v['bucket']}), {v['chg_1d_pct']:+.1f}% on the day")
    for k in ("us10y", "dxy"):
        x = c.get(k) or {}
        if "level" in x:
            lines.append(f"{x['name']} {x['direction']} over 5 sessions ({x['chg_5d_pct']:+.2f}%)")
    rs = c.get("relative_strength") or {}
    if rs.get("vs_qqq") is not None:
        sec = c.get("sector") or {}
        lines.append(f"Relative strength, {rs['window_sessions']} sessions: {rs['vs_qqq']:+.1f} pts vs QQQ"
                     + (f", {rs['vs_sector']:+.1f} pts vs {sec.get('etf')}" if rs.get("vs_sector") is not None else ""))
    return lines

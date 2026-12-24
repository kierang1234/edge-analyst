"""Direction outlook by timeframe (direction_v1, research/direction/prereg.json): the chance a market is higher after 1 day / 1 week /
1 month / 3 months, and the range it usually stays inside. Completed daily bars only.

Descriptive only: it never changes a card, a gate, an alert or a virtual trade. A horizon whose test failed shows the plain past rise rate.
"""
from __future__ import annotations

import json
import threading
import time
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RESULT = ROOT / "backtests" / "research" / "direction.json"
HORIZONS = {"1 day": 1, "1 week": 5, "1 month": 21, "3 months": 63}
FEATURES = ["mom5", "mom21", "mom63", "mom252", "dist200", "above200", "rsi2", "from_high", "vol_ratio"]
PENALTY = 1e-3


def _rsi(c: pd.Series, n: int) -> pd.Series:
    d = c.diff()
    up = d.clip(lower=0).ewm(alpha=1 / n, adjust=False).mean()
    dn = (-d.clip(upper=0)).ewm(alpha=1 / n, adjust=False).mean()
    return (100 * up / (up + dn).replace(0, np.nan)).fillna(50)


def features(close: pd.Series) -> pd.DataFrame:
    """One row per completed bar, from bars up to and including it. Also `s` (EWMA daily vol) and `s_base` (full-history vol)."""
    c = close.astype(float)
    lc = np.log(c)
    r = lc.diff()
    vol = r.rolling(63, min_periods=63).std().replace(0, np.nan)
    out = pd.DataFrame(index=c.index)
    for n in (5, 21, 63, 252):
        out[f"mom{n}"] = (lc - lc.shift(n)) / (vol * np.sqrt(n))
    avg = c.rolling(200, min_periods=200).mean()
    out["dist200"] = np.log(c / avg) / (vol * np.sqrt(200))
    out["above200"] = (c > avg).astype(float).where(avg.notna())
    out["rsi2"] = (_rsi(c, 2) - 50) / 50
    out["from_high"] = np.log(c / c.rolling(252, min_periods=252).max()) / (vol * np.sqrt(252))
    out["vol_ratio"] = np.log(r.rolling(21, min_periods=21).std().replace(0, np.nan) / vol)
    out = out.clip(-4, 4)
    out["s"] = r.ewm(halflife=21, adjust=False, min_periods=63).std()
    out["s_base"] = r.expanding(min_periods=63).std()
    return out


def fit(X: np.ndarray, y: np.ndarray) -> dict:
    """L2 logistic regression by Newton steps; standardised on these rows."""
    mu, sd = X.mean(0), X.std(0)
    sd = np.where(sd > 0, sd, 1.0)
    Z = np.c_[np.ones(len(X)), (X - mu) / sd]
    pen = np.r_[0.0, np.full(X.shape[1], PENALTY)]
    w = np.zeros(Z.shape[1])
    w[0] = np.log(y.mean() / (1 - y.mean()))
    for _ in range(25):
        p = 1 / (1 + np.exp(-Z @ w))
        g = Z.T @ (p - y) / len(y) + pen * w
        H = (Z * (p * (1 - p))[:, None]).T @ Z / len(y) + np.diag(pen)
        step = np.linalg.solve(H, g)
        w -= step
        if np.abs(step).max() < 1e-8:
            break
    return {"mu": mu.tolist(), "sd": sd.tolist(), "w": w.tolist(), "base": float(y.mean()), "rows": int(len(y))}


def predict(m: dict, X: np.ndarray) -> np.ndarray:
    w = np.array(m["w"])
    return 1 / (1 + np.exp(-(w[0] + ((np.atleast_2d(X) - np.array(m["mu"])) / np.array(m["sd"])) @ w[1:])))


# ---- live ---------------------------------------------------------------------------------------------------------------------------
MARKETS = {"US500": "^GSPC", "US100": "^NDX", "US30": "^DJI", "US2000": "^RUT", "DE40": "^GDAXI", "UK100": "^FTSE", "JP225": "^N225",
           "EU50": "^STOXX50E", "GOLD": "GC=F", "SILVER": "SI=F", "OIL": "CL=F", "NATGAS": "NG=F"}
_LOCK = threading.Lock()
_CACHE: dict = {}
TTL_S = 1800


def group_of(symbol: str) -> str:
    if symbol.startswith("^"):
        return "indices"
    return "commodities" if symbol.endswith("=F") else "stocks"


def result() -> dict:
    return json.loads(RESULT.read_text())


def completed(close: pd.Series, now_utc: pd.Timestamp) -> pd.Series:
    """Drops a bar dated today (New York) until 17:00 New York."""
    ny = now_utc.tz_convert("America/New_York")
    d = pd.to_datetime(close.index).tz_localize(None).normalize()
    today = ny.tz_localize(None).normalize()
    return close[(d < today) | ((d == today) & (ny.hour >= 17))].dropna()


def outlook(close: pd.Series, group: str, res: dict) -> dict:
    """The outlook from one market's completed daily closes."""
    if len(close) < 260:
        return {"ok": False, "note": f"Needs 260 completed daily bars, has {len(close)}."}
    f = features(close).iloc[-1]
    if not np.isfinite(f[FEATURES + ["s"]].to_numpy(float)).all():
        return {"ok": False, "note": "Some readings are missing, so there is no outlook."}
    last, rows = float(close.iloc[-1]), []
    for name, h in HORIZONS.items():
        c = res["cells"][f"{group}|{name}"]
        tested = c["direction"]["verdict"] == "BEATS THE BASE RATE"
        p = float(predict(c["model"], f[FEATURES].to_numpy(float))[0]) if tested else c["model"]["base"]
        q10, q90 = c["range_q"]
        k = float(f["s"]) * np.sqrt(h)
        rows.append({"horizon": name, "sessions": h, "p_up": round(100 * p, 1), "base": round(100 * c["model"]["base"], 1), "tested": tested,
                     "verdict": c["direction"]["verdict"], "low": round(last * float(np.exp(q10 * k)), 4), "high": round(last * float(np.exp(q90 * k)), 4),
                     "low_pct": round(100 * (float(np.exp(q10 * k)) - 1), 1), "high_pct": round(100 * (float(np.exp(q90 * k)) - 1), 1),
                     "range_ok": c["range"]["verdict"] == "HOLDS"})
    return {"ok": True, "group": group, "last_close": round(last, 4), "as_of": str(pd.Timestamp(close.index[-1]).date()),
            "above200": bool(f["above200"]), "rows": rows}


def _yahoo(symbol: str) -> pd.Series:
    import yfinance as yf
    return yf.Ticker(symbol).history(period="5y", interval="1d", auto_adjust=True)["Close"]


def live(symbol: str, fetch=_yahoo, now: pd.Timestamp | None = None) -> dict:
    sym = MARKETS.get(symbol.upper(), symbol.upper())
    with _LOCK:
        hit = _CACHE.get(sym)
        if hit and time.time() - hit[0] < TTL_S:
            return hit[1]
        out = outlook(completed(fetch(sym), now or pd.Timestamp.now(tz="UTC")), group_of(sym), result())
        out.update(symbol=sym, market=next((k for k, v in MARKETS.items() if v == sym), sym))
        if out["ok"]:
            if len(_CACHE) > 200:
                _CACHE.clear()
            _CACHE[sym] = (time.time(), out)
        return out

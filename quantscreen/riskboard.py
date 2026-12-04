"""Risk board: TradingAgents' free risk maths (quantscreen/riskmath.py, ported, Apache-2.0) on the user's CFD markets.

Per market: volatility, 1-day VaR / expected shortfall, drawdown, Sharpe, beta to the S&P 500. Across markets: the correlation matrix
and in-sample minimum-variance / risk-parity weights. For the trades the user said they're in (journal plans taken = 1): the combined
risk if every stop is hit and the correlation-adjusted risk. Yahoo daily closes (completed sessions), cached 30 minutes.
Descriptive, in-sample statistics: none is a forecast, a signal or a trade call.
"""
from __future__ import annotations

import time

import pandas as pd

from . import riskmath

MARKETS = {"US100": "^NDX", "US500": "^GSPC", "US30": "^DJI", "US2000": "^RUT", "DE40": "^GDAXI", "UK100": "^FTSE",
           "GOLD": "GC=F", "SILVER": "SI=F", "OIL": "CL=F", "NATGAS": "NG=F", "EURUSD": "EURUSD=X", "GBPUSD": "GBPUSD=X"}
BENCH = "US500"
_CACHE: dict = {}
TTL = 1800


def closes(symbols: dict | None = None, period: str = "2y") -> pd.DataFrame:
    symbols = symbols or MARKETS
    key = ("closes", tuple(sorted(symbols.items())), period)
    hit = _CACHE.get(key)
    if hit and time.time() - hit[0] < TTL:
        return hit[1]
    import yfinance as yf
    df = yf.download(list(symbols.values()), period=period, interval="1d", auto_adjust=True, progress=False, threads=False)["Close"]
    if isinstance(df, pd.Series):
        df = df.to_frame(list(symbols.values())[0])
    df.index = pd.to_datetime(df.index).tz_localize(None)
    ny = pd.Timestamp.now(tz="America/New_York")
    if ny.hour < 17:
        df = df[df.index < ny.normalize().tz_localize(None)]  # completed sessions only
    # yfinance's download shares one global result table: a parallel download (e.g. the Big money panel) can add its tickers here
    df = df[[c for c in df.columns if c in set(symbols.values())]].rename(columns={v: k for k, v in symbols.items()})
    _CACHE[key] = (time.time(), df)
    return df


def tracked_trades(now: pd.Timestamp | None = None) -> list:
    """The trades the user said they're in (alert plans with taken = 1 in the last 20 hours)."""
    import json
    from .journal import Journal
    from .notify.reminders import LOOKBACK_S
    now = now or pd.Timestamp.now(tz="UTC")
    out = []
    for p in Journal().plans("source = ? AND created_utc > ? AND taken = 1", ("alert", int(now.timestamp()) - LOOKBACK_S), limit=50):
        snap = p.get("snapshot")
        try:
            snap = json.loads(snap) if isinstance(snap, str) else (snap or {})
        except ValueError:
            snap = {}
        risk = (snap.get("plan") or {}).get("risk_eur")
        out.append({"label": f"{'BUY' if p['direction'] == 'long' else 'SELL'} {p['market']}", "market": p["market"],
                    "side": 1 if p["direction"] == "long" else -1, "risk_eur": float(risk) if risk else 1.0, "risk_known": bool(risk)})
    return out


def trade_risk(trades: list, df: pd.DataFrame | None = None) -> dict:
    """combined_trade_risk on the board's markets; trades in markets outside the board count as uncorrelated."""
    if not trades:
        return {"trades": 0}
    df = closes() if df is None else df
    res = riskmath.combined_trade_risk(trades, {m: df[m] for m in df.columns})
    if not all(t.get("risk_known", True) for t in trades):
        res["note"] = "Some plans have no euro risk saved: each counts as 1 unit, so read the totals as units."
    return res


def board(with_trades: bool = True) -> dict:
    df = closes()
    if df.empty or len(df) < 60:
        return {"ok": False, "note": "No market data from Yahoo right now."}
    rows = []
    for m in MARKETS:
        if m not in df or df[m].dropna().shape[0] < 30:
            continue
        r = riskmath.risk_of(df[m].dropna().iloc[-253:], m)
        if "error" in r:
            continue
        beta = None
        if m != BENCH:
            rel = riskmath.relative_of(df[m].dropna().iloc[-253:], df[BENCH].dropna(), m, BENCH)
            beta = rel.get("beta") if "error" not in rel else None
        rows.append({"market": m, "symbol": MARKETS[m], "last_close": r["last_close"], "to": r["to"], "volatility_pct": r["volatility_pct"],
                     "volatility_20d_pct": r["volatility_20d_pct"], "var_95_1d_pct": r["var_95_1d_pct"],
                     "shortfall_95_1d_pct": r["shortfall_95_1d_pct"], "max_drawdown_pct": (r["max_drawdown"] or {}).get("depth_pct"),
                     "sharpe": r["sharpe"], "beta_to_us500": beta, "notes": r["notes"]})
    last = df.iloc[-253:]
    corr = riskmath.correlate({m: last[m] for m in last.columns if last[m].notna().sum() > 30})
    alloc = riskmath.allocations({m: last[m] for m in last.columns if last[m].notna().sum() > 30}, cap=0.35)
    out = {"ok": True, "as_of": str(pd.Timestamp.now(tz="UTC").floor("min")), "window": "last 252 completed sessions (Yahoo daily, adjusted)",
           "markets": rows, "correlation": corr, "allocations": alloc, "trades": None,
           "note": "Descriptive, in-sample statistics on the cash index / futures / FX rate behind each CFD (Yahoo). Not forecasts, "
                   "signals or trade calls. Maths ported from TradingAgents (Tauric Research, Apache-2.0)."}
    if with_trades:
        try:
            out["trades"] = trade_risk(tracked_trades(), df)
        except Exception as e:
            out["trades"] = {"trades": None, "note": f"journal unavailable ({type(e).__name__})"}
    return out


def warning_lines(new_market: str, new_side: int, others: list, df: pd.DataFrame | None = None) -> list:
    """For the TRACKING email: which other tracked trades move with (or against) this one."""
    if not others:
        return []
    me = {"label": f"{'BUY' if new_side > 0 else 'SELL'} {new_market}", "market": new_market, "side": new_side, "risk_eur": 1.0}
    res = trade_risk([me] + [{**o, "risk_eur": 1.0} for o in others], df)
    lines = [f"With {p['b']}: correlation {p['correlation']:+.2f} over the last year, so together they act as {p['acts_as']}."
             for p in res.get("pairs", []) if p["a"] == me["label"]]
    return lines

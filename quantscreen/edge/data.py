"""Historical data for the engine backtest, kept in the bar store (data/bars.db) and updated incrementally.

15m: Alpaca (IEX feed, years of history) when paper keys are in .env, else Yahoo (last 60 days). 1h: Yahoo (730 days).
Daily: Yahoo (full history). Index and crude markets use their futures (NQ=F, CL=F): Alpaca has no futures.
Survivorship bias: the stock list is today's Nasdaq-100 members; delisted names aren't available from these free sources.
"""
from __future__ import annotations

import pandas as pd

from ..data.alpaca import AlpacaBars
from ..data.store import BarStore
from ..data.universe import NASDAQ100_LIQUID
from ..data.yahoo import YahooBars
from ..instruments import resolve

ET = "America/New_York"
MORE = ["ASML", "PDD", "MELI", "ABNB", "ORLY", "CTAS", "MAR", "SNPS", "CDNS", "KLAC", "FTNT", "WDAY", "ADP", "CMCSA", "SBUX",
        "MDLZ", "REGN", "VRTX", "CSX", "PYPL"]
UNIVERSES = {
    "nasdaq100": ["QQQ"] + NASDAQ100_LIQUID + MORE + ["BE"],
    "core": ["QQQ", "US100", "OIL", "NVDA", "AAPL", "MSFT", "AMZN", "META", "TSLA", "BE"],
    "all": ["QQQ", "US100", "OIL"] + NASDAQ100_LIQUID + MORE + ["BE"],
    # 1 Dec 2026 (user's request: their CFD setups with 30+ backtest trades): the CFD markets' ETF stand-ins, Alpaca 15m from 2016
    "cfd_proxies": ["SPY", "QQQ", "DIA", "IWM", "GLD", "SLV", "USO", "UNG"],
}
CTX = ["QQQ", "SPY", "^VIX", "^TNX", "DX-Y.NYB", "EURUSD=X", "XLK", "XLC", "XLY", "XLP", "XLV", "XLF", "XLI", "XLE", "SMH"]
ALPACA_START = pd.Timestamp("2022-06-01", tz="UTC")
SURVIVORSHIP = ("Survivorship bias: today's Nasdaq-100 members only; removed or delisted names are missing from the free "
                "data, so stock results are biased upward.")


def feed_for(symbol: str) -> str:
    s = resolve(symbol)
    return s.get("fut") or s["cash"]


def _providers() -> dict:
    a = AlpacaBars()
    return {"yahoo": YahooBars(), "alpaca": a if a.available else None}


def update(symbols: list, log=print) -> dict:
    """Bring the store up to date for the symbols (15m, 1h, 1d) and the context markets (1d)."""
    store, prov = BarStore(), _providers()
    done = {}
    for sym in symbols:
        f = feed_for(sym)
        stock_like = not f.endswith("=F") and not f.startswith("^")
        for tf in ("15m", "1h", "1d"):
            p = prov["alpaca"] if (tf == "15m" and stock_like and prov["alpaca"]) else prov["yahoo"]
            try:
                if p is prov["alpaca"] and store.last_ts("alpaca", f, tf) is None:
                    # first Alpaca download: from ALPACA_START, not 2015 (years of 15m bars for ~50 stocks would take hours)
                    df = p.bars(f, tf, start=ALPACA_START)
                    done[(f, tf)] = store.write("alpaca", f, tf, df)
                    continue
                done[(f, tf)] = store.update(f, tf, p)
            except Exception as e:
                log(f"{f} {tf} ({p.name}): {type(e).__name__}: {str(e)[:100]}")
    for c in CTX:
        try:
            store.update(c, "1d", prov["yahoo"])
        except Exception as e:
            log(f"{c} 1d: {type(e).__name__}: {str(e)[:100]}")
    return done


def _daily_et(df: pd.DataFrame) -> pd.DataFrame:
    """Store daily bars are stamped at UTC midnight of their date: re-stamp at New York midnight of the same date."""
    if df.empty:
        return df
    out = df.copy()
    out.index = pd.DatetimeIndex(out.index.tz_convert(None).normalize()).tz_localize(ET)
    return out


def _hourly_from_15m(t15: pd.DataFrame) -> pd.DataFrame:
    """Regular-session 1h bars built from completed 15m bars (09:30, 10:30, ... New York), as Yahoo stamps them."""
    ny = t15.tz_convert(ET) if t15.index.tz is not None else t15
    agg = ny.resample("60min", offset="30min").agg({"Open": "first", "High": "max", "Low": "min", "Close": "last", "Volume": "sum"}).dropna()
    agg.index = agg.index.tz_convert("UTC")
    return agg


def load(symbol: str, start: pd.Timestamp | None = None, derive_1h: bool = False) -> dict:
    """Bars for one market as the engine sees them live: stocks regular session only, futures all hours.
    derive_1h (backtests only): where the stored 1h history starts later than the 15m history, the earlier 1h bars are built from 15m."""
    store, f = BarStore(), feed_for(symbol)
    stock_like = not f.endswith("=F") and not f.startswith("^")
    prov15 = "alpaca" if (stock_like and AlpacaBars().available and len(store.load(f, "15m", "alpaca"))) else "yahoo"
    out = {}
    for tf, prov in (("15m", prov15), ("1h", "yahoo"), ("1d", "yahoo")):
        df = store.load(f, tf, prov)
        if tf != "1d" and stock_like and "Session" in df:
            df = df[df["Session"] == "regular"]
        df = df[["Open", "High", "Low", "Close", "Volume"]]
        out[tf] = _daily_et(df) if tf == "1d" else df
    if derive_1h and len(out["15m"]) and (not len(out["1h"]) or out["1h"].index[0] > out["15m"].index[0] + pd.Timedelta(days=30)):
        built = _hourly_from_15m(out["15m"])
        first = out["1h"].index[0] if len(out["1h"]) else None
        out["1h"] = pd.concat([built[built.index < first] if first is not None else built, out["1h"]]).sort_index()
    out["provider_15m"] = prov15
    return out


def load_ctx(symbol: str) -> dict:
    store = BarStore()
    names = CTX + ([feed_for(symbol)] if not feed_for(symbol).endswith("=F") else [])
    out = {}
    for c in names:
        df = store.load(c, "1d", "yahoo")[["Open", "High", "Low", "Close", "Volume"]]
        if len(df):
            out[c] = _daily_et(df)
    if feed_for(symbol) in out:
        out[symbol] = out.pop(feed_for(symbol))
    return out

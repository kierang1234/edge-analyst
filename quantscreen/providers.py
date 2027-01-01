"""Data providers. Every provider returns financial statements in one normalized
schema (rows = fiscal period end, ascending; columns below) so the analytics
never care where the numbers came from.

Yahoo Finance needs no key. Alpha Vantage and Financial Modeling Prep are used
when ALPHAVANTAGE_API_KEY / FMP_API_KEY are set, and serve as cross-checks.
"""
from __future__ import annotations

import os
import pickle
import time
import warnings
from pathlib import Path

import numpy as np
import pandas as pd
import requests

warnings.filterwarnings("ignore")
import yfinance as yf  # noqa: E402

FIELDS = [
    "revenue", "net_income", "ebit", "operating_income", "unusual_items", "pretax_income", "tax", "operating_cf",
    "capex", "fcf", "receivables", "inventory", "current_assets",
    "current_liabilities", "total_assets", "total_debt", "cash", "equity",
    "net_ppe", "shares",
]

CACHE_DIR = Path(os.environ.get("QS_CACHE", Path.cwd() / ".cache"))


def _is_rate_limit(e: Exception) -> bool:
    return ("Too Many Requests" in str(e) or "Rate limit" in str(e) or "returned no data" in str(e)
            or type(e).__name__ == "YFRateLimitError")


_COOLDOWN: dict = {}  # data type -> time until which we don't ask Yahoo again
COOLDOWN_S = 600


def _kind(key: str) -> str:
    """Group cache keys by Yahoo data type: 'yf_px', 'yf_info', 'yf_opt', 'yf_holders', ..."""
    return "_".join(key.split("_")[:2])


RETRIES: list = []  # (utc, kind, attempt) each time Yahoo throttled us and we waited


def _retry(fn, kind: str = "", tries: int = 3):
    """Yahoo throttles cloud hosts. Back off and retry; if a data type stays blocked, stop
    asking for it for 10 minutes so pages don't wait on it."""
    if _COOLDOWN.get(kind, 0) > time.time():
        raise RuntimeError("Too Many Requests (cooling off)")
    for i in range(tries):
        try:
            return fn()
        except Exception as e:
            if not _is_rate_limit(e):
                raise
            if i == tries - 1:
                if kind and kind != "yf_px":  # never cool off prices: everything depends on them
                    _COOLDOWN[kind] = time.time() + COOLDOWN_S
                raise
            RETRIES.append((int(time.time()), kind, i + 1))
            del RETRIES[:-100]
            time.sleep((2, 5, 10)[i])


def _empty(val) -> bool:
    return isinstance(val, pd.DataFrame) and val.empty


def _cached(key: str, max_age_hours: float, fn):
    """Pickle cache so repeat lookups and backtests don't re-download. Empty results
    (often a silent rate-limit) are never cached."""
    CACHE_DIR.mkdir(exist_ok=True)
    path = CACHE_DIR / (key.replace("/", "_") + ".pkl")

    def fresh():
        return path.exists() and (time.time() - path.stat().st_mtime) < max_age_hours * 3600
    if fresh():
        with open(path, "rb") as f:
            return pickle.load(f)
    with _key_lock(key):  # two threads wanting the same download: the second waits and reads the first one's file
        if fresh():
            with open(path, "rb") as f:
                return pickle.load(f)
        kind = _kind(key)
        t0 = time.time()
        try:
            val = _retry(fn, kind, tries=3 if kind == "yf_px" else 2)
        except Exception as e:
            DL_TIMES.append((int(t0), key[:60], round(time.time() - t0, 2), f"error {type(e).__name__}", _during()))
            del DL_TIMES[:-200]
            raise
        DL_TIMES.append((int(t0), key[:60], round(time.time() - t0, 2), len(val) if hasattr(val, "__len__") else None, _during()))
        del DL_TIMES[:-200]
        if not _empty(val):
            tmp = path.with_suffix(".tmp")
            with open(tmp, "wb") as f:
                pickle.dump(val, f)
            tmp.replace(path)  # never leave a half-written file for another thread to read
        return val


DL_TIMES: list = []  # (utc, cache key, seconds, rows or error) of recent real downloads: /api/latency
_KEY_LOCKS: dict = {}


def _during() -> str:
    """Which web requests were running (the server's INFLIGHT) and which thread asked: tells what triggered a download."""
    import sys
    import threading
    srv = sys.modules.get("app.server")
    paths = sorted({v[0] for v in getattr(srv, "INFLIGHT", {}).values()}) if srv else []
    return f"{threading.current_thread().name} | " + ", ".join(paths)[:200]
_KEY_GUARD = __import__("threading").Lock()


def _key_lock(key: str):
    with _KEY_GUARD:
        return _KEY_LOCKS.setdefault(key, __import__("threading").Lock())


def _num(x):
    if x is None or x == "None" or x == "":
        return np.nan
    try:
        return float(x)
    except (TypeError, ValueError):
        return np.nan


def _finish(df: pd.DataFrame) -> pd.DataFrame:
    for c in FIELDS:
        if c not in df.columns:
            df[c] = np.nan
    df = df[FIELDS].sort_index()
    # capex is always stored as a positive spend; FCF derived if missing
    df["capex"] = df["capex"].abs()
    df["fcf"] = df["fcf"].fillna(df["operating_cf"] - df["capex"])
    return df


# --------------------------------------------------------------------- Yahoo
_YF_MAP = {
    "revenue": ["Total Revenue", "Operating Revenue"],
    "net_income": ["Net Income Common Stockholders", "Net Income",
                   "Net Income From Continuing Operation Net Minority Interest"],
    "ebit": ["EBIT", "Operating Income"],
    "operating_income": ["Operating Income", "Total Operating Income As Reported"],
    "unusual_items": ["Total Unusual Items"],
    "pretax_income": ["Pretax Income"],
    "tax": ["Tax Provision"],
    "operating_cf": ["Operating Cash Flow"],
    "capex": ["Capital Expenditure"],
    "fcf": ["Free Cash Flow"],
    "receivables": ["Accounts Receivable", "Receivables"],
    "inventory": ["Inventory"],
    "current_assets": ["Current Assets"],
    "current_liabilities": ["Current Liabilities"],
    "total_assets": ["Total Assets"],
    "total_debt": ["Total Debt"],
    "cash": ["Cash And Cash Equivalents",
             "Cash Cash Equivalents And Short Term Investments"],
    "equity": ["Stockholders Equity", "Common Stock Equity"],
    "net_ppe": ["Net PPE"],
    "shares": ["Diluted Average Shares", "Ordinary Shares Number", "Share Issued"],
}


class YahooProvider:
    name = "yahoo"

    def __init__(self, symbol: str):
        self.symbol = symbol.upper()
        self.t = yf.Ticker(self.symbol)

    def statements(self, freq: str = "annual") -> pd.DataFrame:
        def load():
            q = freq == "quarterly"
            frames = [self.t.quarterly_income_stmt if q else self.t.income_stmt,
                      self.t.quarterly_cashflow if q else self.t.cashflow,
                      self.t.quarterly_balance_sheet if q else self.t.balance_sheet]
            raw = pd.concat([f for f in frames if f is not None and not f.empty])
            raw = raw[~raw.index.duplicated()]
            out = {}
            for field, names in _YF_MAP.items():
                for n in names:
                    if n in raw.index and raw.loc[n].notna().any():
                        out[field] = raw.loc[n]
                        break
            df = pd.DataFrame(out)
            df.index = pd.to_datetime(df.index)
            return _finish(df.astype(float))
        return _cached(f"yf_{freq}_v{len(FIELDS)}_{self.symbol}", 24, load)

    def info(self) -> dict:
        return _cached(f"yf_info_{self.symbol}", 6, lambda: self.t.info or {})

    _PERIOD_DAYS = {"5d": 7, "1mo": 31, "3mo": 92, "6mo": 183, "1y": 366, "2y": 731, "5y": 1827, "10y": 3653}

    def prices(self, period: str = "max", interval: str = "1d") -> pd.DataFrame:
        def load(p=period, i=interval):
            df = self.t.history(period=p, interval=i, auto_adjust=True)
            if (df is None or df.empty) and i != "1d" and p.endswith("d") and p[:-1].isdigit() and int(p[:-1]) > 60:
                # a recently listed stock (e.g. NBIS) has less intraday history than asked for, and Yahoo then returns
                # nothing at all: retry with the shorter windows Yahoo always allows
                for shorter in ("365d", "180d", "60d"):
                    if int(shorter[:-1]) < int(p[:-1]):
                        df = self.t.history(period=shorter, interval=i, auto_adjust=True)
                        if df is not None and not df.empty:
                            break
            if (df is None or df.empty) and p == "5d" and i in ("2m", "5m", "15m", "30m", "60m", "90m", "1h"):
                # Yahoo answers a 5-day futures request with nothing around a holiday while the 1-month one has every bar (1 Jan 2027):
                # take that and keep the days asked for. The bars keep their own times, so the freshness checks still see their age.
                df = self.t.history(period="1mo", interval=i, auto_adjust=True)
                if df is not None and not df.empty:
                    df = df[df.index >= df.index[-1] - pd.Timedelta(days=self._PERIOD_DAYS["5d"])]
            if df is None or df.empty:  # yfinance sometimes returns empty instead of raising when throttled
                # Yahoo returns nothing both for a symbol it doesn't know and when it is throttling us
                raise RuntimeError(f"Yahoo returned no data for {self.symbol}: check the symbol, or try again in a minute "
                                   "(Yahoo also does this when it is rate-limiting)")
            return df
        if interval == "1d":
            # One full daily download per symbol, sliced for shorter periods: far fewer Yahoo calls
            full = _cached(f"yf_px_{self.symbol}_max_1d", 0.25, lambda: load("max", "1d"))
            days = self._PERIOD_DAYS.get(period)
            return full if days is None else full[full.index >= full.index[-1] - pd.Timedelta(days=days)]
        # Short bars go stale fast: 1 minute for 1m-5m, 3 minutes otherwise
        ttl = 1 / 60 if interval in ("1m", "2m", "5m") else 0.05
        df = _cached(f"yf_px_{self.symbol}_{period}_{interval}", ttl, load)
        if interval in ("5m", "15m", "30m", "60m", "1h", "90m"):
            from .data.integrity import clean_intraday_volume  # Yahoo sometimes sends impossible volume prints (20 Nov 2026)
            df = clean_intraday_volume(df)
        return df

    def earnings_history(self) -> pd.DataFrame:
        """Columns: eps_estimate, eps_actual, surprise_pct; index = announce time."""
        def load():
            ed = self.t.get_earnings_dates(limit=60)
            if ed is None or ed.empty:
                return pd.DataFrame(columns=["eps_estimate", "eps_actual", "surprise_pct"])
            ed = ed.rename(columns={"EPS Estimate": "eps_estimate",
                                    "Reported EPS": "eps_actual",
                                    "Surprise(%)": "surprise_pct"})
            return ed[["eps_estimate", "eps_actual", "surprise_pct"]].sort_index()
        return _cached(f"yf_earn_{self.symbol}", 24, load)

    def analyst_actions(self) -> pd.DataFrame:
        """Dated upgrades/downgrades and price-target changes (point-in-time)."""
        def load():
            ud = self.t.upgrades_downgrades
            if ud is None or ud.empty:
                return pd.DataFrame()
            return ud.sort_index()
        return _cached(f"yf_ud_{self.symbol}", 24, load)

    def estimate_trends(self) -> dict:
        def load():
            out = {}
            for k in ("eps_trend", "eps_revisions", "earnings_estimate"):
                try:
                    out[k] = getattr(self.t, k)
                except Exception:
                    out[k] = None
            return out
        return _cached(f"yf_est_{self.symbol}", 6, load)

    def option_chains(self, max_days: int = 45) -> list:
        def load():
            chains = []
            today = pd.Timestamp.today().normalize()
            for exp in (self.t.options or [])[:3]:  # nearest 3 expiries: enough signal, fewer calls
                if (pd.Timestamp(exp) - today).days > max_days:
                    break
                oc = self.t.option_chain(exp)
                chains.append((exp, oc.calls, oc.puts))
            return chains
        return _cached(f"yf_opt_{self.symbol}", 0.25, load)


# ------------------------------------------------------------- Alpha Vantage
class AlphaVantageProvider:
    name = "alphavantage"
    URL = "https://www.alphavantage.co/query"

    def __init__(self, symbol: str, key: str | None = None):
        self.symbol = symbol.upper()
        self.key = key or os.environ.get("ALPHAVANTAGE_API_KEY")

    @property
    def available(self) -> bool:
        return bool(self.key)

    def _get(self, function: str) -> dict:
        def load():
            for attempt in range(3):
                time.sleep(1.2)  # free/demo tiers allow ~1 request per second
                r = requests.get(self.URL, params={"function": function,
                                                   "symbol": self.symbol,
                                                   "apikey": self.key}, timeout=30)
                r.raise_for_status()
                data = r.json()
                msg = data.get("Information") or data.get("Note")
                if not msg:
                    return data
                if "per second" not in msg:
                    break
            raise RuntimeError(msg)
        return _cached(f"av_{function}_{self.symbol}", 24, load)

    def statements(self, freq: str = "annual") -> pd.DataFrame:
        key = "annualReports" if freq == "annual" else "quarterlyReports"
        rows = {}
        for fn in ("INCOME_STATEMENT", "CASH_FLOW", "BALANCE_SHEET"):
            for rep in self._get(fn).get(key, []):
                rows.setdefault(rep["fiscalDateEnding"], {}).update(rep)
        recs = {}
        for d, r in rows.items():
            debt = _num(r.get("shortLongTermDebtTotal"))
            if np.isnan(debt):
                debt = np.nansum([_num(r.get("shortTermDebt")), _num(r.get("longTermDebt"))])
            recs[pd.Timestamp(d)] = {
                "revenue": _num(r.get("totalRevenue")),
                "net_income": _num(r.get("netIncome")),
                "ebit": _num(r.get("ebit")),
                "operating_income": _num(r.get("operatingIncome")),
                "pretax_income": _num(r.get("incomeBeforeTax")),
                "tax": _num(r.get("incomeTaxExpense")),
                "operating_cf": _num(r.get("operatingCashflow")),
                "capex": _num(r.get("capitalExpenditures")),
                "receivables": _num(r.get("currentNetReceivables")),
                "inventory": _num(r.get("inventory")),
                "current_assets": _num(r.get("totalCurrentAssets")),
                "current_liabilities": _num(r.get("totalCurrentLiabilities")),
                "total_assets": _num(r.get("totalAssets")),
                "total_debt": debt,
                "cash": _num(r.get("cashAndCashEquivalentsAtCarryingValue")),
                "equity": _num(r.get("totalShareholderEquity")),
                "net_ppe": _num(r.get("propertyPlantEquipment")),
            }
        return _finish(pd.DataFrame.from_dict(recs, orient="index"))

    def earnings_history(self) -> pd.DataFrame:
        recs = {}
        for q in self._get("EARNINGS").get("quarterlyEarnings", []):
            ts = pd.Timestamp(q["reportedDate"])
            if q.get("reportTime") == "post-market":
                ts += pd.Timedelta(hours=16)
            recs[ts] = {"eps_estimate": _num(q.get("estimatedEPS")),
                        "eps_actual": _num(q.get("reportedEPS")),
                        "surprise_pct": _num(q.get("surprisePercentage"))}
        return pd.DataFrame.from_dict(recs, orient="index").sort_index()


# ------------------------------------------------- Financial Modeling Prep
class FMPProvider:
    """Uses FMP's /stable API. Written to FMP's documented field names but not
    exercised without a key; run `python -m quantscreen sources TICKER` once
    you set FMP_API_KEY to confirm it lines up with Yahoo."""
    name = "fmp"
    URL = "https://financialmodelingprep.com/stable/"

    def __init__(self, symbol: str, key: str | None = None):
        self.symbol = symbol.upper()
        self.key = key or os.environ.get("FMP_API_KEY")

    @property
    def available(self) -> bool:
        return bool(self.key)

    def _get(self, endpoint: str, **params):
        def load():
            p = {"symbol": self.symbol, "apikey": self.key, **params}
            r = requests.get(self.URL + endpoint, params=p, timeout=30)
            r.raise_for_status()
            return r.json()
        tag = "_".join(f"{k}{v}" for k, v in params.items())
        return _cached(f"fmp_{endpoint}_{tag}_{self.symbol}", 24, load)

    def statements(self, freq: str = "annual") -> pd.DataFrame:
        period = "annual" if freq == "annual" else "quarter"
        rows = {}
        for ep in ("income-statement", "cash-flow-statement", "balance-sheet-statement"):
            for rep in self._get(ep, period=period, limit=10):
                rows.setdefault(rep["date"], {}).update(rep)
        recs = {}
        for d, r in rows.items():
            recs[pd.Timestamp(d)] = {
                "revenue": _num(r.get("revenue")),
                "net_income": _num(r.get("netIncome")),
                "ebit": _num(r.get("ebit", r.get("operatingIncome"))),
                "operating_income": _num(r.get("operatingIncome")),
                "pretax_income": _num(r.get("incomeBeforeTax")),
                "tax": _num(r.get("incomeTaxExpense")),
                "operating_cf": _num(r.get("operatingCashFlow")),
                "capex": _num(r.get("capitalExpenditure")),
                "fcf": _num(r.get("freeCashFlow")),
                "receivables": _num(r.get("netReceivables", r.get("accountsReceivables"))),
                "inventory": _num(r.get("inventory")),
                "current_assets": _num(r.get("totalCurrentAssets")),
                "current_liabilities": _num(r.get("totalCurrentLiabilities")),
                "total_assets": _num(r.get("totalAssets")),
                "total_debt": _num(r.get("totalDebt")),
                "cash": _num(r.get("cashAndCashEquivalents")),
                "equity": _num(r.get("totalStockholdersEquity")),
                "net_ppe": _num(r.get("propertyPlantEquipmentNet")),
            }
        return _finish(pd.DataFrame.from_dict(recs, orient="index"))

    def earnings_history(self) -> pd.DataFrame:
        recs = {}
        for q in self._get("earnings", limit=60):
            est, act = _num(q.get("epsEstimated")), _num(q.get("epsActual"))
            sp = (act - est) / abs(est) * 100 if est and not np.isnan(est) else np.nan
            recs[pd.Timestamp(q["date"])] = {"eps_estimate": est, "eps_actual": act,
                                             "surprise_pct": sp}
        return pd.DataFrame.from_dict(recs, orient="index").sort_index()


def secondary_providers(symbol: str) -> list:
    return [p for p in (FMPProvider(symbol), AlphaVantageProvider(symbol)) if p.available]

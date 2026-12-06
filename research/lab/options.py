"""Options collector for the backtest lab's options strategies (#91-#94; research/lab/PREREG2.md): a daily snapshot, after the US close,
of QQQ, SPY and ten large Nasdaq-100 stocks' option chains from Yahoo (yfinance), expiries within 60 days, strikes within 15% of
spot, summarised per symbol and expiry into backtests/options/<YYYY-MM>.csv.gz (committed nightly by the book workflow).

Nothing is tested on this data until 12 months have accumulated, under a new pre-registration. Yahoo's chains are delayed and its
implied volatilities are its own; open interest is the previous session's (OCC publishes it the next morning). Both are noted
in every file's columns: `oi_asof` = 'previous session'.

python -m research.lab.options [--force]"""
from __future__ import annotations

import argparse
import math
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "backtests" / "options"
SYMBOLS = ["QQQ", "SPY", "AAPL", "MSFT", "NVDA", "AMZN", "GOOGL", "META", "AVGO", "TSLA", "COST", "NFLX"]  # the ten: largest by
# Nasdaq-100 weight on 5 Dec 2026's list, fixed here so the panel never changes
MAX_DTE, BAND = 60, 0.15


def _gamma(s, k, t, iv):
    """Black-Scholes gamma (no rates or dividends: a summary figure, not a price)."""
    if not (s > 0 and k > 0 and t > 0 and iv > 0):
        return 0.0
    d1 = (math.log(s / k) + 0.5 * iv * iv * t) / (iv * math.sqrt(t))
    return math.exp(-0.5 * d1 * d1) / (math.sqrt(2 * math.pi) * s * iv * math.sqrt(t))


def _iv_at(df: pd.DataFrame, k: float) -> float | None:
    """Implied volatility at the strike nearest k (contracts with a positive IV and some open interest or volume)."""
    d = df[(df["impliedVolatility"] > 0.01) & ((df["openInterest"].fillna(0) > 0) | (df["volume"].fillna(0) > 0))]
    if d.empty:
        return None
    return float(d.loc[(d["strike"] - k).abs().idxmin(), "impliedVolatility"])


def summarise(sym: str, spot: float, exp: str, calls: pd.DataFrame, puts: pd.DataFrame, today: pd.Timestamp) -> dict:
    dte = (pd.Timestamp(exp) - today).days
    t = max(dte, 0.5) / 365
    lo, hi = spot * (1 - BAND), spot * (1 + BAND)
    c = calls[(calls["strike"] >= lo) & (calls["strike"] <= hi)].copy()
    p = puts[(puts["strike"] >= lo) & (puts["strike"] <= hi)].copy()
    gex = 0.0
    for df, sgn in ((c, 1), (p, -1)):  # dealer-gamma convention: long calls / short puts from the customer side (an assumption)
        for k, iv, oi in zip(df["strike"], df["impliedVolatility"], df["openInterest"].fillna(0)):
            gex += sgn * _gamma(spot, k, t, iv) * oi * 100 * spot * spot * 0.01
    both = pd.concat([c.assign(kind="C"), p.assign(kind="P")])
    both["vol_oi"] = both["volume"].fillna(0) / both["openInterest"].fillna(0).clip(lower=1)
    top = both.sort_values("vol_oi", ascending=False).head(1)
    return {"date": str(today.date()), "symbol": sym, "expiry": exp, "dte": dte, "spot": round(spot, 4),
            "atm_iv": _iv_at(c, spot), "put_iv_95": _iv_at(p, spot * 0.95), "put_iv_90": _iv_at(p, spot * 0.90),
            "call_iv_105": _iv_at(c, spot * 1.05), "call_iv_110": _iv_at(c, spot * 1.10),
            "call_vol": float(c["volume"].fillna(0).sum()), "put_vol": float(p["volume"].fillna(0).sum()),
            "call_oi": float(c["openInterest"].fillna(0).sum()), "put_oi": float(p["openInterest"].fillna(0).sum()),
            "net_gex_usd_per_1pct": round(gex, 0), "strikes": int(len(both)),
            "top_vol_oi": float(top["vol_oi"].iloc[0]) if len(top) else None,
            "top_contract": f"{top['kind'].iloc[0]}{top['strike'].iloc[0]:g}" if len(top) else None,
            "oi_asof": "previous session", "source": "Yahoo via yfinance (delayed)"}


def collect(today: pd.Timestamp) -> pd.DataFrame:
    import yfinance as yf
    rows = []
    for sym in SYMBOLS:
        try:
            tk = yf.Ticker(sym)
            spot = float(tk.history(period="5d")["Close"].iloc[-1])
            for exp in tk.options:
                if not 0 <= (pd.Timestamp(exp) - today).days <= MAX_DTE:
                    continue
                ch = tk.option_chain(exp)
                rows.append(summarise(sym, spot, exp, ch.calls, ch.puts, today))
        except Exception as e:  # noqa: BLE001  (one symbol failing never stops the rest)
            print(f"  {sym}: {type(e).__name__}: {e}")
    return pd.DataFrame(rows)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--force", action="store_true", help="collect even on a weekend or when today is already stored")
    a = ap.parse_args()
    now = pd.Timestamp.now(tz="America/New_York")
    today = pd.Timestamp(now.date())
    if not a.force and (now.weekday() >= 5 or now.hour < 16):
        print("not after a weekday close: nothing collected")
        return
    OUT.mkdir(parents=True, exist_ok=True)
    f = OUT / f"{today:%Y-%m}.csv.gz"
    have = pd.read_csv(f) if f.exists() else pd.DataFrame()
    if len(have) and str(today.date()) in set(have["date"]) and not a.force:
        print(f"{today.date()} already stored")
        return
    new = collect(today)
    if new.empty:
        print("no chains returned")
        return
    out = pd.concat([have, new], ignore_index=True).drop_duplicates(["date", "symbol", "expiry"], keep="last")
    out.to_csv(f, index=False)
    print(f"{len(new)} rows ({new['symbol'].nunique()} symbols) -> {f.relative_to(ROOT)}")


if __name__ == "__main__":
    np.seterr(all="ignore")
    main()

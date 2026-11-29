"""The "Big money" panel (research/institutional-methods.md): free daily readings of what institutions' footprints look like now.

Each reading carries its test result from backtests/research/bigmoney_tests.json ("tested: adds +X R" or "context only"). As of the
one-look test (29 Nov 2026) none adds measurable edge to the strategies that held up, so every reading is context only and none feeds
a card's conviction. Completed daily closes from Yahoo, cached 30 minutes. Decision support only.
"""
from __future__ import annotations

import json
import time
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
SYMS = {"^VIX": "VIX", "^VIX3M": "VIX 3-month", "^VVIX": "VVIX", "^SKEW": "SKEW", "^TNX": "US 10y yield", "DX-Y.NYB": "Dollar index",
        "HYG": "High-yield bonds", "LQD": "Investment-grade bonds", "CL=F": "Oil", "GC=F": "Gold"}
_CACHE: dict = {}


def _closes() -> pd.DataFrame:
    hit = _CACHE.get("closes")
    if hit and time.time() - hit[0] < 1800:
        return hit[1]
    import yfinance as yf
    df = yf.download(list(SYMS), period="1y", interval="1d", auto_adjust=False, progress=False, threads=False)["Close"]
    df.index = pd.to_datetime(df.index).tz_localize(None)
    today = pd.Timestamp.now(tz="America/New_York").normalize().tz_localize(None)
    df = df[df.index < today] if pd.Timestamp.now(tz="America/New_York").hour < 17 else df  # completed sessions only
    df = df.ffill()
    _CACHE["closes"] = (time.time(), df)
    return df


def _labels() -> dict:
    f = ROOT / "backtests" / "research" / "bigmoney_tests.json"
    return json.loads(f.read_text()).get("summary", {}) if f.exists() else {}


def panel() -> dict:
    df = _closes()
    if df.empty or len(df) < 30:
        return {"ok": False, "note": "No market data from Yahoo right now."}
    last, ago = df.iloc[-1], df.iloc[-21]
    lab = _labels()
    rows, lean = [], []

    def add(key, name, value, reading, side, test_key=None):
        rows.append({"key": key, "name": name, "value": value, "reading": reading, "lean": side,
                     "label": lab.get(test_key or key, "context only (untested)")})
        if side:
            lean.append(side)
    vix, v3 = last.get("^VIX"), last.get("^VIX3M")
    if pd.notna(vix) and pd.notna(v3):
        ratio = vix / v3
        flat = abs(ratio - 1) < 0.02
        add("contango", "VIX term structure", f"VIX {vix:.1f} / VIX3M {v3:.1f} = {ratio:.3f}",
            "flat: on the edge between calm and stress" if flat else "contango: calm, risk-on" if ratio < 1
            else "backwardation: stress, risk-off (rare: under 20% of days since 2010)", None if flat else 1 if ratio < 1 else -1)
        add("vix_calm", "VIX level", f"{vix:.1f}", "calm (under 20)" if vix < 20 else "elevated (20+)" if vix < 30 else "fear (30+)", None)
    for k, nm in (("^VVIX", "VVIX (volatility of VIX)"), ("^SKEW", "SKEW (tail-risk pricing)")):
        if pd.notna(last.get(k)):
            add(k.strip("^").lower(), nm, f"{last[k]:.1f}", "a high reading means tail hedging is in demand", None, "none")
    if pd.notna(last.get("HYG")) and pd.notna(last.get("LQD")):
        up = last["HYG"] / last["LQD"] > ago["HYG"] / ago["LQD"]
        add("credit_up", "Credit (high-yield vs investment-grade, 20 days)", f"{last['HYG'] / last['LQD']:.4f}",
            "credit risk-on (high yield outperforming)" if up else "credit risk-off (high yield lagging)", 1 if up else -1)
    if pd.notna(last.get("DX-Y.NYB")):
        down = last["DX-Y.NYB"] < ago["DX-Y.NYB"]
        add("dollar_down", "Dollar index (20 days)", f"{last['DX-Y.NYB']:.2f} ({last['DX-Y.NYB'] - ago['DX-Y.NYB']:+.2f})",
            "dollar weakening: risk-on" if down else "dollar strengthening: risk-off", 1 if down else -1)
    if pd.notna(last.get("^TNX")):
        ch = last["^TNX"] - ago["^TNX"]
        add("yields_not_spiking", "US 10-year yield (20 days)", f"{last['^TNX']:.2f}% ({ch:+.2f})",
            "yields spiking: pressure on stocks" if ch >= 0.25 else "yields steady or falling", -1 if ch >= 0.25 else 1)
    for k, nm in (("CL=F", "Oil (20 days)"), ("GC=F", "Gold (20 days)")):
        if pd.notna(last.get(k)):
            ch = last[k] / ago[k] - 1
            add(k, nm, f"{last[k]:,.2f} ({ch:+.1%})", "rising" if ch > 0 else "falling", None, "none")
    on, off = lean.count(1), lean.count(-1)
    if on >= 3 and off == 0:
        line = f"Big money leaning risk-on: {on} of {len(lean)} readings agree."
    elif off >= 3 and on == 0:
        line = f"Big money leaning risk-off: {off} of {len(lean)} readings agree."
    else:
        line = f"Big money mixed: {on} risk-on vs {off} risk-off readings. The signals disagree."
    return {"ok": True, "as_of": str(df.index[-1].date()), "rows": rows, "line": line,
            "note": "Context only: in the one-look test (research/results/2026-11-29/BIGMONEY.md) none of these readings measurably improved "
                    "the strategies that held up, so none raises a card's conviction. Dealer gamma, COT and 13F are not shown (no free history "
                    "to test them). Daily closes from Yahoo.",
            "research": "research/institutional-methods.md"}

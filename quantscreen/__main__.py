"""CLI.

  python -m quantscreen analyze NVDA            full Phase 1 + Phase 3 data pack
  python -m quantscreen screen GOOGL BE INTC     watchlist screen (or --file finviz.csv)
  python -m quantscreen backtest                 RVOL>=3 + revisions event study
  python -m quantscreen sources AAPL             cross-check Yahoo vs FMP / Alpha Vantage
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

pd.set_option("display.width", 250)
pd.set_option("display.max_columns", 40)
pd.set_option("display.max_rows", 200)


def _fmt(v):
    if isinstance(v, (float, np.floating)):
        if np.isnan(v):
            return "n/a"
        return f"{v/1e9:,.2f}B" if abs(v) >= 1e8 else f"{v:,.3f}".rstrip("0").rstrip(".")
    if isinstance(v, (np.bool_, bool)):
        return "yes" if v else "no"
    return str(v)


def _section(title, d, skip=()):
    print(f"\n## {title}")
    for k, v in d.items():
        if k in skip or k.startswith("_"):
            continue
        if isinstance(v, list) and v and isinstance(v[0], tuple):
            for sev, msg in v:
                print(f"  [{sev}] {msg}")
        elif isinstance(v, list) and v and isinstance(v[0], dict):
            print(f"  {k}:")
            for row in v:
                print("    " + ", ".join(f"{a}={_fmt(b)}" for a, b in row.items()))
        else:
            print(f"  {k}: {_fmt(v)}")


def cmd_analyze(a):
    from .flow import phase3
    from .quality import phase1
    from .screener import trade_levels
    sym = a.ticker.upper()
    p1, p3 = phase1(sym), phase3(sym)
    print(f"# {sym} — {p1['info'].get('shortName')} ({p1['info'].get('sector')}) data pack")
    _section("Company", p1["info"])
    _section("Phase 1 · O'Glove earnings quality", p1["oglove"])
    _section("Phase 1 · Valuation & balance-sheet safety net", p1["safety_net"])
    _section("Phase 1 · Greenblatt magic formula inputs", p1["magic_formula"])
    if p1["source_cross_check"]:
        print("\n## Data cross-check")
        for n in p1["source_cross_check"]:
            print("  " + n)
    _section("Phase 3 · Daily trend & volume", p3["daily"])
    flow = p3["intraday_flow"]
    print(f"\n## Phase 3 · Estimated order flow\n  ({flow.get('method')})")
    for d in flow.get("days", []):
        print("  " + ", ".join(f"{k}={_fmt(v)}" for k, v in d.items()))
    if "session" in flow:
        _section("Phase 3 · Session volume projection", flow["session"])
    _section("Forward · Options positioning (≤45 days)", p3["options_positioning"])
    _section("Forward · Earnings volume projection", p3["earnings_volume"])
    _section("Forward · Estimate revisions momentum", p3["estimate_momentum"])
    _section("Mechanical trade levels (stop = below min(20-EMA, 10d swing low))", trade_levels(p3["_frame"]))


def cmd_screen(a):
    from .screener import load_tickers, screen_stocks
    tickers = load_tickers(a.file) if a.file else a.tickers
    live = None if a.live == "auto" else a.live == "yes"
    df = screen_stocks(tickers, live=live)
    if df.empty:
        print("No results.")
        return
    print("\n--- FULL SCREEN ---")
    print(df.to_string(index=False))
    act = df[df["Actionable"]]
    print("\n--- ACTIVE BREAKOUT CANDIDATES (RVOL>=2, above 8 & 20 EMA, Phase 1 not failed) ---")
    print(act.to_string(index=False) if len(act) else "None today.")
    if a.out:
        df.to_csv(a.out, index=False)
        print(f"\nSaved {a.out}")


def cmd_backtest(a):
    from . import backtest as bt
    tickers = a.tickers or None
    if a.file:
        from .screener import load_tickers
        tickers = load_tickers(a.file)
    trades, base = bt.run(tickers, rvol_threshold=a.rvol, holds=tuple(a.holds), start=a.start,
                          cooldown=a.cooldown, variants=a.variants, stop_rules=tuple(a.stops))
    if trades.empty:
        print("No events found.")
        return
    summary = bt.summarize(trades, base)
    out = Path(a.outdir)
    out.mkdir(exist_ok=True)
    trades.to_csv(out / "backtest_trades.csv", index=False)
    summary.to_csv(out / "backtest_summary.csv", index=False)
    labels = {"none": "Time exit only", "ema20": "Stop below min(20-EMA, 10d swing low), max 12%",
              "sma50": "Stop below 50-day SMA", "atr2": "Stop 2x ATR(14) below entry",
              "atr3": "Stop 3x ATR(14) below entry",
              "trail_ema20": "Trailing: exit after first close below 20-EMA",
              "chand3": "Trailing: chandelier, highest high - 3x ATR(14)"}
    for rule in a.stops:
        print(f"\n=== {labels.get(rule, rule)} ===")
        print(summary[summary["stop_rule"] == rule].drop(columns="stop_rule").to_string(index=False))
    print(f"\nSaved {out/'backtest_trades.csv'} and {out/'backtest_summary.csv'}")


def cmd_sources(a):
    from .providers import YahooProvider, secondary_providers
    from .quality import cross_check
    sym = a.ticker.upper()
    provs = secondary_providers(sym)
    if not provs:
        print("No secondary keys set. export FMP_API_KEY=... and/or ALPHAVANTAGE_API_KEY=...")
    for n in cross_check(sym, YahooProvider(sym).statements("annual")):
        print(n)


def main(argv=None):
    p = argparse.ArgumentParser(prog="quantscreen")
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("analyze"); s.add_argument("ticker"); s.set_defaults(fn=cmd_analyze)
    s = sub.add_parser("screen"); s.add_argument("tickers", nargs="*")
    s.add_argument("--file", help="Finviz CSV export or one ticker per line")
    s.add_argument("--live", choices=["auto", "yes", "no"], default="auto")
    s.add_argument("--out"); s.set_defaults(fn=cmd_screen)
    s = sub.add_parser("backtest"); s.add_argument("tickers", nargs="*")
    s.add_argument("--file"); s.add_argument("--rvol", type=float, default=3.0)
    s.add_argument("--holds", type=int, nargs="+", default=[30, 45, 60])
    s.add_argument("--start", default="2015-01-01"); s.add_argument("--cooldown", type=int, default=20)
    s.add_argument("--variants", nargs="+", help="e.g. V6 V8 (default: all)")
    s.add_argument("--stops", nargs="+", default=["none", "ema20"],
                   choices=["none", "ema20", "sma50", "atr2", "atr3", "trail_ema20", "chand3"])
    s.add_argument("--outdir", default="results"); s.set_defaults(fn=cmd_backtest)
    s = sub.add_parser("sources"); s.add_argument("ticker"); s.set_defaults(fn=cmd_sources)
    a = p.parse_args(argv)
    a.fn(a)


if __name__ == "__main__":
    main()

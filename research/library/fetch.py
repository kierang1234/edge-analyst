"""python -m research.library.fetch [--only earnings,ratings,...]

Downloads every input the strategy library's Phase 2 needs into data/lib_cache/ (gitignored), one source at a time, politely.
Failures are logged and skipped; re-running only fetches what is missing. Keys/contact come from .env and are never printed."""
from __future__ import annotations

import argparse
import pickle
import sqlite3
import time
import warnings
from pathlib import Path

import pandas as pd

warnings.filterwarnings("ignore")

ROOT = Path(__file__).resolve().parents[2]
CACHE = ROOT / "data" / "lib_cache"
ETFS = {"QQQ", "SPY", "DIA", "IWM", "GLD", "SLV", "USO", "UNG"}


def n100() -> list:
    """Stocks with Alpaca 5m bars in the store (today's Nasdaq-100 members; survivorship-biased)."""
    con = sqlite3.connect(ROOT / "data" / "bars.db")
    syms = [r[0] for r in con.execute("select distinct symbol from bars where provider='alpaca' and tf='5m'")]
    return sorted(s for s in syms if s not in ETFS)


def save(name: str, obj) -> None:
    CACHE.mkdir(parents=True, exist_ok=True)
    (CACHE / f"{name}.pkl").write_bytes(pickle.dumps(obj))


def load(name: str):
    p = CACHE / f"{name}.pkl"
    return pickle.loads(p.read_bytes()) if p.exists() else None


def per_symbol(name: str, fn, syms, gap: float = 0.4):
    have = load(name) or {}
    for k, s in enumerate(syms, 1):
        if s in have:
            continue
        try:
            have[s] = fn(s)
        except Exception as e:  # noqa: BLE001
            print(f"  {name} {s}: {type(e).__name__} {str(e)[:80]}", flush=True)
        time.sleep(gap)
        if k % 20 == 0:
            save(name, have)
            print(f"  {name}: {k}/{len(syms)}", flush=True)
    save(name, have)
    print(f"{name}: {len(have)} symbols", flush=True)


def main():
    from quantscreen.lib.data import cot, eia, filings, finra_si, fred, yahoo_events
    ap = argparse.ArgumentParser()
    ap.add_argument("--only")
    a = ap.parse_args()
    want = set(a.only.split(",")) if a.only else None
    on = lambda k: want is None or k in want  # noqa: E731
    syms = n100()
    print(f"{len(syms)} stocks", flush=True)
    if on("macro"):
        save("dfii10", fred.series("DFII10"))
        save("eia_crude", eia.crude())
        save("eia_gas", eia.gas())
        save("cot", cot.history(list(range(2012, 2027))))
        print("macro: FRED, EIA, COT saved", flush=True)
    if on("bars"):
        from quantscreen.data.alpaca import AlpacaBars
        from quantscreen.data.store import BarStore
        st, al = BarStore(), AlpacaBars(feed="sip")
        for s, tf in (("UUP", "1h"), ("CPER", "1h"), ("UUP", "15m")):
            try:
                print(f"alpaca {s} {tf}: {st.update(s, tf, al)} new bars", flush=True)
            except Exception as e:  # noqa: BLE001
                print(f"alpaca {s} {tf}: {type(e).__name__}", flush=True)
    if on("earnings"):
        per_symbol("earnings", lambda s: yahoo_events.earnings(s, limit=60), syms, 1.0)
    if on("ratings"):
        per_symbol("ratings", yahoo_events.ratings, syms, 1.0)
    if on("finra"):
        per_symbol("finra", finra_si.symbol, syms, 0.5)
    if on("shares"):  # TODAY's shares outstanding and float (Yahoo): labelled wherever used, not point-in-time
        import yfinance as yf

        def sh(s):
            i = yf.Ticker(s).info
            return {"shares": i.get("sharesOutstanding"), "float": i.get("floatShares")}
        per_symbol("shares", sh, syms, 1.0)
    if on("filings") or on("xbrl"):
        from research.lab.edgar import ciks
        cm = ciks(syms)
        if on("filings"):
            per_symbol("eightk", lambda s: filings.eight_k(s, cm[s]), [s for s in syms if s in cm], 0.0)
        if on("xbrl"):
            import json
            from quantscreen.altdata.http import get
            per_symbol("xbrl", lambda s: json.loads(get(f"https://data.sec.gov/api/xbrl/companyfacts/CIK{cm[s]:010d}.json", gap=0.3)),
                       [s for s in syms if s in cm], 0.0)


if __name__ == "__main__":
    main()

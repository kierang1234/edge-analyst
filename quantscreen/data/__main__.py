"""python -m quantscreen.data update [--provider yahoo|alpaca] [--tf 15m 1h 1d 1w] [--symbols QQQ AAPL]
python -m quantscreen.data report [--provider yahoo alpaca]"""
from __future__ import annotations

import argparse
import sys
import time
import warnings
from pathlib import Path

from .base import TIMEFRAMES
from .providers import get_provider
from .quality import write_report
from .store import BarStore
from .universe import universe

ROOT = Path(__file__).resolve().parents[2]


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="python -m quantscreen.data")
    sub = ap.add_subparsers(dest="cmd", required=True)
    up = sub.add_parser("update", help="download missing bars into data/bars.db")
    up.add_argument("--provider", default="yahoo")
    up.add_argument("--tf", nargs="+", default=list(TIMEFRAMES), choices=TIMEFRAMES)
    up.add_argument("--symbols", nargs="+")
    rp = sub.add_parser("report", help="write DATA_QUALITY.md")
    rp.add_argument("--provider", nargs="+", default=None)
    rp.add_argument("--tf", nargs="+", default=list(TIMEFRAMES), choices=TIMEFRAMES)
    a = ap.parse_args(argv)
    uni = universe()
    store = BarStore()
    if a.cmd == "update":
        prov = get_provider(a.provider)
        if not prov.available:
            print(f"{a.provider}: not available (keys missing?). Nothing fetched.")
            return 1
        syms = [s.upper() for s in (a.symbols or uni["symbols"])]
        tfs = sorted(a.tf, key=lambda t: t != "1d")  # daily first: weekly is built from it
        fails = 0
        for tf in tfs:
            for s in syms:
                try:
                    n = store.update(s, tf, prov)
                    print(f"{a.provider} {tf:>3} {s:<6} {n:>6} bars")
                except Exception as e:
                    fails += 1
                    print(f"{a.provider} {tf:>3} {s:<6} FAILED: {str(e)[:120]}")
                time.sleep(0.2)  # be gentle with free feeds
        return 1 if fails else 0
    inv = store.inventory()
    provs = a.provider or sorted(inv["provider"].unique()) or ["yahoo"]
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        write_report(store, provs, uni["symbols"], tuple(a.tf), uni, ROOT / "DATA_QUALITY.md")
    print(f"Wrote {ROOT / 'DATA_QUALITY.md'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

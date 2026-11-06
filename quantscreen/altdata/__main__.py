"""python -m quantscreen.altdata update [calendar insider congress contracts] | report | snapshot | risk SYMBOL [--days N]"""
from __future__ import annotations

import argparse
import sys
import warnings
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
FEEDS = ("calendar", "insider", "congress", "contracts")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="python -m quantscreen.altdata")
    sub = ap.add_subparsers(dest="cmd", required=True)
    up = sub.add_parser("update", help="download public data into data/altdata.db")
    up.add_argument("feeds", nargs="*", default=list(FEEDS), choices=FEEDS)
    up.add_argument("--since", default=None, help="insider: first quarter (2006q1); congress/contracts: first year")
    sub.add_parser("report", help="write ALTDATA.md")
    sub.add_parser("snapshot", help="write backtests/altdata/snapshot.json for the website (commit it)")
    rk = sub.add_parser("risk", help="scheduled events in the next N days for a symbol")
    rk.add_argument("symbol")
    rk.add_argument("--days", type=int, default=14)
    a = ap.parse_args(argv)
    warnings.simplefilter("ignore")
    from .store import AltStore
    store = AltStore()
    if a.cmd == "update":
        for f in a.feeds:
            if f == "calendar":
                from .calendar import update
                print("calendar:", update(store))
            elif f == "insider":
                from .insider import update
                update(store, since=a.since or "2006q1")
            elif f == "congress":
                from .congress import update
                update(store, years=list(range(int(a.since or 2013), pd.Timestamp.now().year + 1)))
            elif f == "contracts":
                from .contracts import update
                update(store, years=list(range(int(a.since or 2007), pd.Timestamp.now().year + 1)))
    if a.cmd == "snapshot":
        from .snapshot import write
        print(f"Wrote {write(store)}")
        return 0
    if a.cmd == "risk":
        from .calendar import event_risk
        now = pd.Timestamp.now(tz="UTC")
        ev = event_risk(a.symbol, now, now + pd.Timedelta(days=a.days), store)
        for e in ev:
            print(f"{e['when_et']:<22} {e['kind']:<9} {e['event']}  ({e['source']})")
        if not ev:
            print("No scheduled events stored for that window (run: python -m quantscreen.altdata update calendar).")
        return 0
    from .report import write_report
    write_report(store, ROOT / "ALTDATA.md")
    print(f"Wrote {ROOT / 'ALTDATA.md'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

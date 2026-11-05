"""python -m quantscreen.journal settle | report | import FILE --format t212|generic"""
from __future__ import annotations

import argparse
import json
import sys
import warnings
from pathlib import Path

from . import Journal
from .importers import import_generic, import_trading212
from .settle import settle_open
from .stats import report


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="python -m quantscreen.journal")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("settle")
    sub.add_parser("report")
    im = sub.add_parser("import")
    im.add_argument("file")
    im.add_argument("--format", choices=("t212", "generic"), required=True)
    im.add_argument("--broker", default="FX Replay")
    sub.add_parser("migrate", help="copy data/journal.db into the online database (DATABASE_URL)")
    sub.add_parser("where", help="say where the journal is stored")
    a = ap.parse_args(argv)
    warnings.simplefilter("ignore")
    j = Journal()
    if a.cmd == "where":
        print(f"Journal storage: {j.describe()}")
        return 0
    if a.cmd == "migrate":
        from .migrate import migrate
        print(migrate(dst=j))
        return 0
    if a.cmd == "settle":
        print(settle_open(j))
    elif a.cmd == "report":
        print(json.dumps(report(j.plans(limit=100000)), indent=1, default=str))
    else:
        text = Path(a.file).read_text()
        print(import_trading212(j, text) if a.format == "t212" else import_generic(j, text, a.broker))
    return 0


if __name__ == "__main__":
    sys.exit(main())

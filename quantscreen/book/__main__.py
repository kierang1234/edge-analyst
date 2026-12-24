"""python -m quantscreen.book run [--end YYYY-MM-DD] [--only S1 S2] | report | signals [--save] | refresh | ladder | export S2 [--group stocks]"""
from __future__ import annotations

import argparse
import json
import sys

import pandas as pd


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="quantscreen.book")
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run", help="walk-forward every strategy x group, write backtests/book/book.json and STRATEGIES.md")
    r.add_argument("--end", default=None, help="bars before this date (default: now)")
    r.add_argument("--only", nargs="*")
    r.add_argument("--workers", type=int, default=None)
    r.add_argument("--groups", nargs="*", help="only these market groups (e.g. indices commodities)")
    sub.add_parser("report", help="rewrite STRATEGIES.md from backtests/book/book.json")
    sub.add_parser("live", help="the 15-minute job: live callouts, the saved scan for the site, and virtual trades")
    sg = sub.add_parser("signals", help="today's book signals")
    sg.add_argument("--save", action="store_true", help="write backtests/book/signals.json (the website and emails read it)")
    sub.add_parser("ladder", help="rebuild BEST_STRATEGIES.md: every +R strategy, each independent test, and the ranked best list")
    sub.add_parser("trading-report", help="write TRADING_REPORT.md: tested and virtual results, current holdings, real-money readiness")
    sub.add_parser("refresh", help="update the bars of every book market (polite, one request at a time)")
    e = sub.add_parser("export", help="trades CSV for replay (FX Replay / TradingView)")
    e.add_argument("strategy")
    e.add_argument("--group", default=None)
    a = ap.parse_args(argv)
    from . import report
    if a.cmd == "run":
        from .walkforward import run
        end = pd.Timestamp(a.end, tz="UTC") if a.end else pd.Timestamp.now(tz="UTC").floor("D")
        res = run(end, a.only, a.workers, groups=a.groups)
        report.save(res, merge=bool(a.only or a.groups))
        print(report.write_md())
    elif a.cmd == "live":
        from .live_scan import every_15
        print(every_15())
    elif a.cmd == "trading-report":
        from .trading_report import write
        write()
    elif a.cmd == "report":
        print(report.write_md())
    elif a.cmd == "signals":
        from .live import signals
        out = signals(save=a.save)
        print(json.dumps({"built": out["built"], "cards": len(out["cards"]), "calls": sum(c["action"] != "WATCH" for c in out["cards"]),
                          "errors": out["errors"]}) if a.save else json.dumps(out, indent=1, default=str))
    elif a.cmd == "ladder":
        from pathlib import Path
        from .ladder import build, markdown
        from .live import cached_signals
        root = Path(__file__).resolve().parents[2]
        tf = root / "backtests" / "research" / "live_tracker.json"
        d = build(cached_signals(), json.loads(tf.read_text()) if tf.exists() else None)
        (root / "BEST_STRATEGIES.md").write_text(markdown(d, str(pd.Timestamp.now(tz="UTC"))[:16] + " UTC"))
        print(json.dumps({"counts": d["counts"], "core": d["core"], "best": [f"{b['rank']}. {b['id']} (worst lower 95% {b['worst_lower_95']:+.3f}R)" for b in d["best"]]}, indent=1))
    elif a.cmd == "refresh":
        from .walkforward import refresh
        print(refresh(), "new bars")
    elif a.cmd == "export":
        print(report.export(a.strategy, a.group))
    return 0


if __name__ == "__main__":
    sys.exit(main())

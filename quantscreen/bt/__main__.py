"""python -m quantscreen.bt run setups/orb_15m.json [...] | run --all | report | validate ... | show ... | forward"""
from __future__ import annotations

import argparse
import sys
import time
import warnings
from pathlib import Path

from .report import write_report
from .run import load_config, run_setup

ROOT = Path(__file__).resolve().parents[2]


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="python -m quantscreen.bt")
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument("configs", nargs="*")
    r.add_argument("--all", action="store_true")
    r.add_argument("--reps", type=int, default=200)
    sub.add_parser("report")
    va = sub.add_parser("validate", help="Prompt 5: dev checks, the one-time holdout run, or the report")
    va.add_argument("step", choices=("dev", "holdout", "report"))
    va.add_argument("--force", action="store_true", help="re-use the holdout (logged as a forced repeat)")
    ev = sub.add_parser("events", help="event setups (setups/events/) on development data: writes EVENTS.md")
    ev.add_argument("--reps", type=int, default=200)
    sub.add_parser("confluence-rate", help="Signal counts only, on development data, for the confluence forward test's estimated date")
    sub.add_parser("forward", help="Part B: progress of the pre-registered forward test (validation/forward.json)")
    dr = sub.add_parser("devrate", help="development trade rate (counts only) of a pre-registered wide forward test, for its estimated date")
    dr.add_argument("prereg")
    dr.add_argument("--since", default=None, help="count trades from this date only (data incomplete before it)")
    sub.add_parser("pit", help="Phase 4: daily_pullback_uptrend on point-in-time Nasdaq-100 members vs today's 30 (development data)")
    sub.add_parser("library", help="build the backtest library (QQQ trades, confluences, charts, study)")
    sh = sub.add_parser("show", help="print trades bar by bar")
    sh.add_argument("setup")
    sh.add_argument("--sample", type=int, default=0)
    sh.add_argument("--best", type=int, default=0)
    sh.add_argument("--worst", type=int, default=0)
    sh.add_argument("--seed", type=int, default=0)
    a = ap.parse_args(argv)
    warnings.simplefilter("ignore")
    if a.cmd == "validate":
        from . import validate as v
        if a.step == "dev":
            v.run_dev()
        elif a.step == "holdout":
            v.run_holdout(a.force)
        from .validation_report import write_validation
        write_validation()
        print(f"Wrote {ROOT / 'VALIDATION.md'}")
        return 0
    if a.cmd == "events":
        from .events import OUT_MD as EV_MD, run_all
        for r in run_all(reps=a.reps):
            ns = r.get("net_shares") or {}
            print(f"{r['setup']:<22} events {r['events']['in_development']:>5}  trades {r.get('trades', 0):>5}  "
                  f"net {ns.get('expectancy')}  vs random pctl {(r.get('random') or {}).get('pctl_net_shares')}  (in-sample)")
        print(f"Wrote {EV_MD}")
        return 0
    if a.cmd == "confluence-rate":
        from ..data.store import BarStore
        from .forward import PREREG_CONFLUENCE, PREREG_CONFLUENCE_V2, PREREG_CONFLUENCE_V3, PREREG_CONFLUENCE_V4, PREREG_FUTURES, PREREG_FUTURES_5OF6, load_prereg
        from .forward_confluence import measure_rate
        for p in (PREREG_CONFLUENCE, PREREG_CONFLUENCE_V2, PREREG_CONFLUENCE_V3, PREREG_CONFLUENCE_V4, PREREG_FUTURES, PREREG_FUTURES_5OF6):
            print(measure_rate(BarStore(), load_prereg(p)))
        return 0
    if a.cmd == "forward":
        from .forward import EXTRA_PREREGS, OUT_MD, refresh_wide, run_forward
        refresh_wide()
        for r in run_forward(extra=EXTRA_PREREGS):
            p = r["progress"]
            e = r["expectancy_so_far"]
            print(f"{r['setup']:<26} {r['group']:<18} {p['n']:>3} of {p['trigger']} {r['unit']:<6} "
                  f"net so far {'none yet' if e is None else round(e, 3)}  est. trigger date {p['eta'] or 'unknown'}")
            if r.get("judged"):
                print(f"    JUDGED: {r['judged']['verdict']}, {r['judged']['avg_r']:+.3f}R over {r['judged']['trades']} trades, 95% {r['judged']['ci95']}")
        print("Too early to judge the rest: progress only, not evidence, until each hypothesis reaches its trigger.")
        print(f"Wrote {OUT_MD}")
        return 0
    if a.cmd == "devrate":
        import json as _j
        from .forward import universe_dev_rate
        for h in _j.loads(open(a.prereg).read())["hypotheses"]:
            if h.get("universe"):
                o = universe_dev_rate(h, since=a.since)
                r = o["rate"]
                print(f"{h['id']}: {r['n']} trades in {r['from']} to {r['to']} on {o['symbols_with_dev_bars']} symbols "
                      f"({(r['per_day'] or 0) * 30:.1f} a 30 days)")
        return
    if a.cmd == "pit":
        from .pit import run as pit
        pit()
        return
    if a.cmd == "library":
        from .library import build
        print(build())
        return
    if a.cmd == "show":
        from .show import show
        cfg = load_config(ROOT / "setups" / f"{a.setup}.json")
        print(show(a.setup, cfg["timeframe"], a.sample, a.best, a.worst, a.seed))
        return 0
    if a.cmd == "run":
        paths = sorted((ROOT / "setups").glob("*.json")) if a.all else [Path(p) for p in a.configs]
        for p in paths:
            t = time.time()
            res = run_setup(load_config(p), reps=a.reps)
            e = res.get("expectancy") or {}
            print(f"{res['setup']:<26} {res.get('trades', 0):>6} trades  gross {e.get('gross')}  net {e.get('shares')}  "
                  f"({time.time() - t:.0f}s)", flush=True)
    write_report()
    print(f"Wrote {ROOT / 'BACKTEST.md'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

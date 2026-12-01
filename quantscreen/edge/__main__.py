"""python -m quantscreen.edge fetch | run | report | improve

  fetch    update the bar store for a universe (15m from Alpaca when keys are in .env, else Yahoo; 1h and daily from Yahoo)
  run      replay the live engine on the stored history and grade every call (--universe nasdaq100|core|all --start --end)
  report   print the latest run's plain-English summary
  improve  propose small changes, test them walk-forward, accept only what passes (writes proposals, never live params)
  approve  make a proposal live: `approve 2` copies config/proposals/engine_params_v2.yaml to config/engine_params.yaml
           (the old version is kept in config/proposals/ and the change is logged in docs/CHANGELOG_EDGE.md)
  exits    Phase 2: re-play a saved run's trades under other exit rules, walk-forward by quarter (--run RUN_ID, default the
           run in config/edge.json); writes backtests/edge/exits.json and docs/EXITS.md
  factors  Phase 3: the factor audit on a saved run's trades (readings at each signal bar, redundancy, standalone and marginal
           value walk-forward, KEEP / MERGE / DROP); writes backtests/edge/factor_audit.json and docs/FACTOR_AUDIT.md.
           --holdout reads the last 6 months (config/factor_holdout.json) once per release.
  papers   Phase 4: the pre-registered setups from published research (setups/intraday/) on QQQ development data;
           writes backtests/edge/papers.json
  playbook Phase 5: setup x regime on a saved run's development trades, walk-forward playbook; writes backtests/edge/playbook.json
           (the live card's expected R and size by edge) and docs/PLAYBOOK.md
  validate Phase 6: the final validation on the one-time holdout (validation/phase6.json); --force for a logged second look
  resummarise  rebuild a saved run's summary, Edge Report and config/edge.json from its files (--run RUN_ID)
"""
from __future__ import annotations

import argparse
import json
import sys


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="quantscreen.edge")
    ap.add_argument("cmd", choices=["fetch", "run", "report", "improve", "approve", "email", "exits", "resummarise", "factors", "papers", "playbook", "validate", "thresholds"])
    ap.add_argument("version", nargs="?", type=int)
    ap.add_argument("--universe", default="nasdaq100")
    ap.add_argument("--mode", default="trade")
    ap.add_argument("--start")
    ap.add_argument("--end")
    ap.add_argument("--workers", type=int, default=6)
    ap.add_argument("--no-update", action="store_true")
    ap.add_argument("--run")
    ap.add_argument("--monitor", action="store_true", help="recent replay only: writes backtests/edge/recent.json, not edge.json")
    ap.add_argument("--weeks", type=int, help="with run: replay only the last N weeks")
    ap.add_argument("--forward", action="store_true", help="papers: update only the forward-test progress")
    ap.add_argument("--refresh", action="store_true", help="factors: rebuild the readings cache")
    ap.add_argument("--holdout", action="store_true", help="factors: read the factor holdout (once per release)")
    ap.add_argument("--force", action="store_true", help="factors --holdout: a second look at the holdout (logged)")
    a = ap.parse_args(argv)
    if a.cmd == "fetch":
        from .data import UNIVERSES, update
        update(UNIVERSES[a.universe])
        return 0
    if a.cmd == "run":
        from .run import run
        start = a.start
        if a.weeks:
            import pandas as pd
            start = str((pd.Timestamp.now(tz="UTC") - pd.Timedelta(weeks=a.weeks)).date())
        run(a.universe, a.mode, start, a.end, a.workers, update=not a.no_update, monitor=a.monitor)
        return 0
    if a.cmd == "exits":
        from .exits import study
        study(a.run)
        return 0
    if a.cmd == "thresholds":
        from .tracker import thresholds
        print(json.dumps(thresholds(a.run), indent=1))
        return 0
    if a.cmd == "validate":
        from .validate import final
        final(force=a.force)
        return 0
    if a.cmd == "playbook":
        from .playbook import study
        study(a.run)
        return 0
    if a.cmd == "papers":
        from .papers import forward_only, run as papers
        forward_only() if a.forward else papers()
        return 0
    if a.cmd == "factors":
        from .factorlab import audit, holdout
        if a.holdout:
            holdout(a.run, force=a.force)
        else:
            audit(a.run, a.workers, refresh=a.refresh)
        return 0
    if a.cmd == "resummarise":
        from .run import resummarise
        resummarise(a.run)
        return 0
    if a.cmd == "report":
        from .run import SITE
        s = json.loads(SITE.read_text())
        print(f"Run {s['run']['run_id']} ({s['run']['universe']}):")
        for line in s["summary"]:
            print(" -", line)
        return 0
    if a.cmd == "email":
        from .run import SITE
        from ..notify.emails import send
        import html as _h
        from .run import RECENT
        sm = json.loads((RECENT if RECENT.exists() and RECENT.stat().st_mtime > SITE.stat().st_mtime else SITE).read_text())
        edge = json.loads((SITE.parents[2] / "config" / "edge.json").read_text())
        avoid = [k for k, v in edge.get("setups", {}).items() if v.get("status") == "avoid"]
        proven = [k for k, v in edge.get("setups", {}).items() if v.get("status") == "proven"]
        cl = (SITE.parents[2] / "docs" / "CHANGELOG_EDGE.md")
        last = cl.read_text().split("\n## ")[-1] if cl.exists() else "no improvement run yet"
        from ..notify.layout import md_html, page, section
        body = page("Weekly engine run", [
            f"Period: {_h.escape(str(sm['run'].get('start') or 'full history'))} to {_h.escape(str(sm['run'].get('end') or 'now'))}.",
            f"<b>Proven setups</b>: {_h.escape(', '.join(proven) or 'none')}",
            f"<b>AVOID</b> (lost money in testing): {_h.escape(', '.join(avoid) or 'none')}",
            "Setups are judged only on the full-history run on the Mac; a few weeks is progress, not evidence."],
            [section("This run", [_h.escape(x) for x in sm["summary"]]),
             "<div style='font-weight:700;font-size:15px;margin:14px 0 2px'>Improvement loop</div>" + md_html("## " + last),
             section("What happens next", ["Any proposed change waits for your approval in a pull request on GitHub."])],
            ["R", "after_costs", "avg_r", "proven", "interval", "too_few"])
        send({"subject": f"Edge weekly run {sm['run']['run_id']}: {len(proven)} proven, {len(avoid)} AVOID", "html": body, "images": []})
        print("summary sent")
        return 0
    if a.cmd == "approve":
        from .improve import approve
        print(approve(a.version))
        return 0
    if a.cmd == "improve":
        from .improve import improve
        improve(a.universe, workers=a.workers)
        return 0
    return 1


if __name__ == "__main__":
    sys.exit(main())

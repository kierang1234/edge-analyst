"""python -m quantscreen.edge fetch | run | report | improve

  fetch    update the bar store for a universe (15m from Alpaca when keys are in .env, else Yahoo; 1h and daily from Yahoo)
  run      replay the live engine on the stored history and grade every call (--universe nasdaq100|core|all --start --end)
  report   print the latest run's plain-English summary
  improve  propose small changes, test them walk-forward, accept only what passes (writes proposals, never live params)
  approve  make a proposal live: `approve 2` copies config/proposals/engine_params_v2.yaml to config/engine_params.yaml
           (the old version is kept in config/proposals/ and the change is logged in docs/CHANGELOG_EDGE.md)
"""
from __future__ import annotations

import argparse
import json
import sys


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="quantscreen.edge")
    ap.add_argument("cmd", choices=["fetch", "run", "report", "improve", "approve", "email"])
    ap.add_argument("version", nargs="?", type=int)
    ap.add_argument("--universe", default="nasdaq100")
    ap.add_argument("--mode", default="trade")
    ap.add_argument("--start")
    ap.add_argument("--end")
    ap.add_argument("--workers", type=int, default=6)
    ap.add_argument("--no-update", action="store_true")
    a = ap.parse_args(argv)
    if a.cmd == "fetch":
        from .data import UNIVERSES, update
        update(UNIVERSES[a.universe])
        return 0
    if a.cmd == "run":
        from .run import run
        run(a.universe, a.mode, a.start, a.end, a.workers, update=not a.no_update)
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
        sm = json.loads(SITE.read_text())
        edge = json.loads((SITE.parents[2] / "config" / "edge.json").read_text())
        avoid = [k for k, v in edge.get("setups", {}).items() if v.get("status") == "avoid"]
        proven = [k for k, v in edge.get("setups", {}).items() if v.get("status") == "proven"]
        cl = (SITE.parents[2] / "docs" / "CHANGELOG_EDGE.md")
        last = cl.read_text().split("\n## ")[-1] if cl.exists() else "no improvement run yet"
        body = ("<h2>Edge Analyst: weekly engine run</h2><ul>" + "".join(f"<li>{_h.escape(x)}</li>" for x in sm["summary"]) + "</ul>"
                f"<p><b>Proven setups:</b> {_h.escape(', '.join(proven) or 'none')}<br><b>AVOID:</b> {_h.escape(', '.join(avoid) or 'none')}</p>"
                f"<h3>Improvement loop</h3><pre style='white-space:pre-wrap'>{_h.escape(last)}</pre>"
                "<p>Any proposed change waits for your approval in a pull request on GitHub.</p>")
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

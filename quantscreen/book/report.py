"""backtests/book/book.json (served to the website), STRATEGIES.md, and replay exports."""
from __future__ import annotations

import json

import pandas as pd

from .walkforward import OUT_DIR, ROOT, load_book

BOOK = OUT_DIR / "book.json"
MD = ROOT / "STRATEGIES.md"


def save(res: dict, merge: bool = False) -> dict:
    """Write book.json: every strategy's text from setups/book plus its cells. merge: keep cells not re-run."""
    old = json.loads(BOOK.read_text()) if merge and BOOK.exists() else {"cells": []}
    redo = {(c["strategy"], c["group"]) for c in res["cells"]}
    cells = [c for c in old.get("cells", []) if (c["strategy"], c["group"]) not in redo] + res["cells"]
    specs = [{"id": s["id"], "version": s["version"], "name": s["name"], "how_it_works": s["how_it_works"], "timeframe": s["base"]["timeframe"],
              "base_file": s["base"]["file"], "file": s["_file"],
              "groups": {g: {"markets": v["markets"] if isinstance(v["markets"], list) else v["markets"], "filters": v["filters"],
                             "t212": v.get("t212")} for g, v in s["groups"].items()}} for s in load_book()]
    out = {"built": str(pd.Timestamp.now(tz="UTC"))[:16], "data_end": res["end"][:10], "proof_rule": "walk-forward (user's call, 22 Nov 2026): "
           "100+ out-of-sample trades, strict day-blocked interval above zero, drawdown limit, better than 90% of random entries",
           "strategies": specs, "cells": sorted(cells, key=lambda c: (int(c["strategy"][1:]), c["group"]))}
    BOOK.write_text(json.dumps(out, indent=1, default=str))
    return out


def _f(x, nd=3):
    return "–" if x is None else f"{x:+.{nd}f}R"


def write_md() -> str:
    b = json.loads(BOOK.read_text())
    L = ["# Strategy book: measured record", "",
         f"Built {b['built']} UTC from bars to {b['data_end']}. How each strategy works: `docs/STRATEGIES.md`. Proof rule: {b['proof_rule']}.",
         "Every number is out-of-sample walk-forward (each year's or quarter's variant picked from earlier data only), after estimated costs "
         "(`data/costs.csv`, unconfirmed; CFD financing on index and commodity trades held overnight). Won % is the share of past record "
         "trades that made money: a historical rate, not a promise.", "",
         "| Strategy | Markets | Trades | Dates | Won | Net a trade | 95% interval | Strict interval | Random pctl | Today's variant | Status |",
         "|---|---|---|---|---|---|---|---|---|---|---|"]
    for c in b["cells"]:
        r = c.get("record", {})
        a, s = r.get("ci95"), r.get("ci_strict")
        cp = (c.get("current_pick") or {}).get("variant") or "sits out"
        L.append(f"| {c['strategy']} {c['name']} | {c['group']} ({c['markets_traded']}) | {r.get('trades', 0)} | {r.get('from', '–')} to {r.get('to', '–')} | "
                 f"{'–' if r.get('won_pct') is None else str(r['won_pct']) + '%'} | {_f(r.get('net_r'))} | "
                 f"{'–' if not a else f'{a[0]:+.3f} to {a[1]:+.3f}'} | {'–' if not s else f'{s[0]:+.3f} to {s[1]:+.3f}'} | "
                 f"{'–' if c.get('random_pctl') is None else c['random_pctl']} | {cp} | **{c['status']}** |")
    L += ["", "Why each is not proven:", ""]
    for c in b["cells"]:
        if c["status"] != "proven":
            L.append(f"- {c['strategy']} {c['group']}: {'; '.join(c.get('why_not') or [c['status']])}")
    L += ["", "Caveats: stock groups are today's index members (survivorship bias flatters them); commodity prices are Yahoo continuous "
          "futures (roll gaps); the indices and commodities move together within a group, which the day-blocked interval allows for."]
    MD.write_text("\n".join(L) + "\n")
    return f"wrote {MD.name}"


def export(strategy: str, group: str | None = None) -> str:
    """Trades CSV for stepping through in FX Replay or TradingView: one row per record trade."""
    files = sorted((OUT_DIR / "trades").glob(f"{strategy}_{group or '*'}.csv.gz"))
    if not files:
        return f"no record trades for {strategy}"
    out = []
    for f in files:
        t = pd.read_csv(f)
        dest = OUT_DIR / "exports" / f.name.replace(".csv.gz", ".csv")
        dest.parent.mkdir(exist_ok=True)
        t[["symbol", "side", "signal_time", "fill_time", "fill", "stop", "risk", "exit_time", "exit_reason", "net_r", "variant"]].to_csv(dest, index=False)
        out.append(str(dest.relative_to(ROOT)))
    return "\n".join(out)

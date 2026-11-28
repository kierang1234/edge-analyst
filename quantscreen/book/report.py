"""backtests/book/book.json (served to the website), STRATEGIES.md, and replay exports."""
from __future__ import annotations

import json

import pandas as pd

from .walkforward import OUT_DIR, ROOT, load_book

BOOK = OUT_DIR / "book.json"
MD = ROOT / "STRATEGIES.md"


THIN = 0.8  # a re-run with under 80% of the earlier history's trades means this bar store lacks that history


def _history(c: dict) -> int:
    return sum(int(v.get("trades") or 0) for v in (c.get("all_history") or {}).values())


def carry_thin(old_cells: list, new_cells: list) -> tuple[list, set]:
    """Bars only grow, so a cell whose re-run has far fewer trades than before was run on a store missing that history (the GitHub
    runner has no Alpaca intraday bars: 27 Nov 2026 it wiped S24-S60). Keep the earlier cell, marked carried, instead."""
    prev = {(c["strategy"], c["group"]): c for c in old_cells}
    out, carried = [], set()
    for c in new_cells:
        k = (c["strategy"], c["group"])
        o = prev.get(k)
        if o and _history(o) > 0 and _history(c) < THIN * _history(o):
            o = dict(o)
            o.setdefault("carried", {"reason": f"the latest run had {_history(c)} trades against {_history(o)} before: its bar store "
                                               "lacks this history, so the earlier result is kept", "since": o.get("built_with")})
            out.append(o)
            carried.add(k)
        else:
            out.append(c)
    return out, carried


def save(res: dict, merge: bool = False) -> dict:
    """Write book.json: every strategy's text from setups/book plus its cells. merge: keep cells not re-run. A cell re-run on thinner
    data than before keeps its earlier result (carry_thin)."""
    old = json.loads(BOOK.read_text()) if BOOK.exists() else {"cells": []}
    for c in old.get("cells", []):
        c.setdefault("built_with", old.get("data_end"))
    new, carried = carry_thin(old.get("cells", []), res["cells"])
    for c in new:
        c.setdefault("built_with", str((pd.Timestamp(res["end"]) - pd.Timedelta(days=1)).date()))
    redo = {(c["strategy"], c["group"]) for c in new}
    cells = ([c for c in old.get("cells", []) if (c["strategy"], c["group"]) not in redo] if merge else []) + new
    specs = [{"id": s["id"], "version": s["version"], "name": s["name"], "how_it_works": s["how_it_works"], "timeframe": s["base"]["timeframe"],
              "base_file": s["base"]["file"], "file": s["_file"],
              "groups": {g: {"markets": v["markets"] if isinstance(v["markets"], list) else v["markets"], "filters": v["filters"],
                             "t212": v.get("t212")} for g, v in s["groups"].items()}} for s in load_book()]
    out = {"built": str(pd.Timestamp.now(tz="UTC"))[:16], "data_end": str((pd.Timestamp(res["end"]) - pd.Timedelta(days=1)).date()), "proof_rule": "walk-forward (user's call, 22 Nov 2026): "
           "100+ out-of-sample trades, strict day-blocked interval above zero, drawdown limit, better than 90% of random entries",
           "strategies": specs, "cells": sorted(cells, key=lambda c: (int(c["strategy"][1:]), c["group"]))}
    BOOK.write_text(json.dumps(out, indent=1, default=str))
    return out


def _f(x, nd=3):
    return "–" if x is None else f"{x:+.{nd}f}R"


def combined() -> dict:
    """Every strategy's out-of-sample record trades taken together (as if all were followed at once), and per strategy."""
    import numpy as np
    frames = []
    for f in sorted((OUT_DIR / "trades").glob("S*_*.csv.gz")):
        t = pd.read_csv(f, usecols=["signal_time", "net_r"])
        frames.append(t.assign(strategy=f.name.split("_")[0], cell=f.name[:-7]))
    if not frames:
        return {"trades": 0}
    t = pd.concat(frames)
    r = t["net_r"].to_numpy(float)
    by = {k: {"trades": int(len(g)), "net_r": round(float(g["net_r"].mean()), 4), "won_pct": round(float((g["net_r"] > 0).mean() * 100), 1)}
          for k, g in t.groupby("cell")}
    ex_big = t[~t["cell"].str.startswith("S1_stocks")]
    return {"trades": int(len(r)), "net_r": round(float(r.mean()), 4), "won_pct": round(float((r > 0).mean() * 100), 1),
            "from": str(pd.to_datetime(t["signal_time"], utc=True).min().date()), "to": str(pd.to_datetime(t["signal_time"], utc=True).max().date()),
            "without_S1_stocks": {"trades": int(len(ex_big)), "net_r": round(float(ex_big["net_r"].mean()), 4) if len(ex_big) else None},
            "by_cell": by, "note": "a combination's average is the trade-weighted average of its parts: combining adds trades, not edge"}


SITE_TRADES = OUT_DIR / "site_trades"
SITE_CAP = 5000


def site_trades() -> None:
    """The website's copies (committed): the latest SITE_CAP record trades per cell. The full lists (backtests/book/trades/) stay local."""
    SITE_TRADES.mkdir(exist_ok=True)
    b = json.loads(BOOK.read_text()) if BOOK.exists() else {"cells": []}
    keep = {f"{c['strategy']}_{c['group']}.csv.gz" for c in b.get("cells", []) if "carried" in c}
    for f in SITE_TRADES.glob("S*_*.csv.gz"):  # never ledger_markets.csv.gz (the backtest log), never a carried cell's trades
        if f.name not in keep:
            f.unlink()
    for f in (OUT_DIR / "trades").glob("S*_*.csv.gz"):
        if f.name in keep:
            continue
        t = pd.read_csv(f)
        t.sort_values("signal_time").tail(SITE_CAP).to_csv(SITE_TRADES / f.name, index=False)


def write_md() -> str:
    b = json.loads(BOOK.read_text())
    b["combined"] = combined()
    site_trades()
    BOOK.write_text(json.dumps(b, indent=1, default=str))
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
    cb = b.get("combined") or {}
    if cb.get("trades"):
        L += ["", f"All strategies combined (every record trade, {cb['from']} to {cb['to']}): {cb['trades']} trades, won {cb['won_pct']}%, "
              f"{cb['net_r']:+.3f}R a trade; without S1 on stocks (most of the trades): {cb['without_S1_stocks']['trades']} trades, "
              f"{_f(cb['without_S1_stocks']['net_r'])}. {cb['note']}."]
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

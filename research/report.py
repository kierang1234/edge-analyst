"""REPORT.md, research/phase-2-summary.md and backtests/research/leaderboard.json (served on the Edge Report page) from a results folder.

python -m research.report [--out research/results/2026-11-29]
Every number is read from results.json / tier3.json; the words around them are fixed.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
SITE = ROOT / "backtests" / "research" / "leaderboard.json"
UNTESTABLE = [
    ("E37 News-catalyst momentum, E38 Overreaction fade, E39 8-K reaction, E42 Earnings gap + catalyst",
     "no timestamped historical news archive; a forward record starts with the news ingester"),
    ("E43 Gamma regime switch, E45 Unusual options activity", "needs historical options chains (open interest, greeks): not free"),
    ("E50 COT extremes", "CFTC history not loaded yet (free): TODO"),
    ("E51 Defended institutional levels", "no precise enough pre-registered definition yet: TODO"),
    ("E46 Breadth", "today's index members only (survivorship): TODO as a filter"),
    ("E33 Relative-strength leaders", "needs every stock's 15m bars at once (~1 GB a worker); stock CFD costs already sink intraday stock tests: TODO"),
    ("Section 5A: the 17 engine setups on 1h/4h with 2-3x ATR stops", "engine replay ~3 h a run; the book's S6-S9 already walk-forward 1h ORB / VWAP / failed breakout / StochRSI: TODO"),
]


def f(x, nd=3, r=True):
    if x is None or (isinstance(x, float) and pd.isna(x)):
        return "–"
    return f"{x:+.{nd}f}R" if r else f"{x:.{nd}f}"


def rows(out: Path) -> tuple:
    res = json.loads((out / "results.json").read_text())
    t3 = json.loads((out / "tier3.json").read_text()) if (out / "tier3.json").exists() else {"rows": [], "meta": {}}
    board = []
    for k, c in res["cells"].items():
        r = c["record"]
        board.append({"id": c["id"], "name": c["name"], "brief": c.get("brief"), "tier": c.get("tier"), "group": c["group"], "tf": c["tf"],
                      "hold": c["hold_tag"], "trades": r.get("trades", 0), "win_pct": r.get("win_pct"), "avg_r": r.get("avg_r"),
                      "avg_r_gross": r.get("avg_r_gross"), "avg_r_stress": r.get("avg_r_stress"), "avg_r_perfect_fill": r.get("avg_r_perfect_fill"),
                      "ci95": r.get("ci95"), "ci_bonferroni": r.get("ci_bonferroni"), "pf": r.get("profit_factor"), "max_dd_r": r.get("max_dd_r"),
                      "mc_dd_12m_p95_pct": r.get("mc_dd_12m_p95_pct"), "max_losing_run": r.get("max_losing_run"),
                      "trades_per_month": r.get("trades_per_month"), "hold_hours_median": r.get("hold_hours_median"),
                      "hold_hours_max": r.get("hold_hours_max"), "overnight_pct": r.get("overnight_pct"), "dsr": c.get("dsr"),
                      "random_pctl": (c.get("random") or {}).get("pctl"), "flipped_avg_r": c.get("flipped_avg_r"),
                      "from": r.get("from"), "to": r.get("to"), "status": c["status"], "why_not": c["why_not"],
                      "current_pick": c.get("current_pick"), "data_label": c.get("data_label"), "caveat": c.get("caveat"),
                      "by_market": c.get("by_market"), "by_year": c.get("by_year"), "filters": c.get("filters"), "file": f"{c['id']}_{c['group']}.md",
                      "gross_by_variant": max((p["avg_r"] for p in c.get("plateau") or []), default=None)})
    for x in t3["rows"]:
        board.append({**x, "ci95": [x.get("ci_low"), x.get("ci_high")], "why_not": [w for w in (x.get("why_not") or "").split("; ") if w],
                      "tf": "1d", "file": "tier3.json"})
    order = {"PASS": 0, "PROMISING": 1, "FAIL": 2}
    board.sort(key=lambda b: (order[b["status"]], -(b["avg_r"] if b["avg_r"] is not None and not pd.isna(b["avg_r"]) else -9)))
    return res, t3, board


def summary(board: list, t3: dict, trials: int) -> list:
    passed = [b for b in board if b["status"] == "PASS"]
    prom = [b for b in board if b["status"] == "PROMISING"]
    fail = [b for b in board if b["status"] == "FAIL"]
    best = max(prom, key=lambda b: (b.get("ci95") or [None])[0] or -9) if prom else None  # strongest interval, not the luckiest average
    e20 = next((b for b in board if b["id"] == "E20" and b["group"] == "indices"), None)
    e19 = next((b for b in board if b["id"] == "E19" and b["group"] == "indices"), None)
    m20 = t3.get("meta", {}).get("E35_e20_dip_buy", {})
    L = []
    L.append(f"**Nothing passes.** {len(board)} strategy × market cells were tested ({trials} counted trials); "
             f"{len(passed)} PASS, {len(prom)} PROMISING, {len(fail)} FAIL. The answer for every strategy is still **no trade** for real money; "
             "PROMISING ones go to the virtual trader from 30 Nov 2026.")
    if best:
        L.append(f"**Best (highest lower bound):** {best['id']} {best['name']} ({best['group']}): {best['trades']} walk-forward trades {best['from']} to {best['to']}, "
                 f"won {best['win_pct']}%, {f(best['avg_r'])} a trade after Trading 212 costs ({f(best['avg_r_stress'])} at 1.5x costs), "
                 f"95% interval {best['ci95']}, profit factor {best['pf']}. It fails the multiple-testing bar: deflated Sharpe {best['dsr']} (needs 0.95).")
    if e20:
        L.append(f"**What works a little:** buying short dips in US index uptrends and holding a few days (E20, E22, the turn of the month, "
                 f"month-end rebalancing). E20 won {e20['win_pct']}% of {e20['trades']} trades at {f(e20['avg_r'])}: a high win rate, a longest "
                 f"losing run of {e20['max_losing_run']}, and every multi-day variant positive (a plateau, not a peak). Their same-day versions are about zero: "
                 "the edge is overnight, so it pays CFD financing (charged here, every night).")
    L.append("**What doesn't work:** every intraday strategy on the CFD proxies (noise-boundary pooled, first-to-last half hour, day-type switch, "
             "prior-day high/low reversal, gap fades, opex pinning, credit lead, the 4h squeeze), the gold Asian-range breakout, daily trend as a "
             "<=5-day trade outside indices, the long-hold trend rule, NR7, the daily squeeze, post-gap drift on stocks and insider clusters. "
             "Several are positive before costs and lose after them.")
    if e19:
        mk = e19.get("by_market") or {}
        L.append(f"**Watch:** noise-boundary momentum is market-specific: in the whole-history variant table it made money on QQQ and lost on "
                 f"DIA/IWM, so the pre-registered pooled index test fails ({e19['trades']} walk-forward trades). QQQ alone was the market the "
                 "original 21 Nov hypothesis named; its forward test (validation/forward_noise_boundary.json) is the judge, not this table.")
    if m20:
        L.append(f"**Grades:** meta-labelling found no skill (Brier {m20.get('brier')} vs {m20.get('brier_base_rate')} for the base rate, lower is "
                 "better), and A+ did not beat C out of sample; its filtered subsets (E35) are PROMISING only because their parents are, and "
                 "add nothing. The engine's own A+/C grades also failed calibration (Edge Report). "
                 "Recommendation: remove the grades from the cards (needs your OK: it changes the live engine's display).")
    L.append("**Filters:** trend, VIX level, VIX term structure, event days and RVOL were applied to every PROMISING record; none raised avg R "
             "with an interval clear of zero. Insider, congress and contract data stay 'context only (untested)'.")
    return L


def write(out: Path) -> str:
    res, t3, board = rows(out)
    trials = t3.get("trials") or res["trials"]
    S = summary(board, t3, trials)
    L = [f"# Edge research report ({out.name})", "",
         "Validation: `research/validation_v3.json` (anchored walk-forward, purge/embargo, Trading 212 CFD costs and financing, retail fill "
         "delay, stop slippage, 1.5x cost stress, random / flipped / buy-and-hold baselines, deflated Sharpe on monthly R over every counted "
         "trial). Rules and grids: `research/registry.md`, committed before the runs. Development data only: no new historical holdout exists "
         "(see validation_v3); the untouched test is the forward paper record from 30 Nov 2026.", "", "## Plain-English summary", ""]
    L += [f"- {s}" for s in S]
    L += ["", "## Leaderboard (every strategy tested; walk-forward, after costs)", "",
          "| # | Strategy | Markets | Hold | Trades | Won | Avg R | Avg R 1.5x costs | 95% interval | PF | Max DD | MC DD 12m p95 | Losing run | Deflated Sharpe | Status |",
          "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for k, b in enumerate(board, 1):
        ci = b.get("ci95") or [None, None]
        L.append(f"| {k} | {b['id']} {b.get('name', '')} | {b['group']} | {b.get('hold', '')} | {b['trades']} | "
                 f"{'–' if b.get('win_pct') is None else str(b['win_pct']) + '%'} | {f(b.get('avg_r'))} | {f(b.get('avg_r_stress'))} | "
                 f"{'–' if ci[0] is None else f'{ci[0]:+.3f} to {ci[1]:+.3f}'} | {b.get('pf') or '–'} | "
                 f"{'–' if b.get('max_dd_r') is None else str(b['max_dd_r']) + 'R'} | {'–' if b.get('mc_dd_12m_p95_pct') is None else str(b['mc_dd_12m_p95_pct']) + '%'} | "
                 f"{b.get('max_losing_run') if b.get('max_losing_run') is not None else '–'} | {b.get('dsr') if b.get('dsr') is not None else '–'} | **{b['status']}** |")
    L += ["", "## Holding period", "", "| Strategy | Markets | Tag | Median hold (h) | Max hold (h) | Held overnight |", "|---|---|---|---|---|---|"]
    for b in board:
        if b.get("trades"):
            L.append(f"| {b['id']} | {b['group']} | {b.get('hold', '')} | {b.get('hold_hours_median', '–')} | {b.get('hold_hours_max', '–')} | {b.get('overnight_pct', '–')}% |")
    L += ["", "## Why each is not PASS", ""]
    for b in board:
        if b["status"] != "PASS":
            L.append(f"- {b['id']} {b['group']} ({b['status']}): {'; '.join(b['why_not']) if b['why_not'] else '–'}")
    L += ["", "## Grades (meta-labelling, E35)", ""]
    for k, m in t3.get("meta", {}).items():
        L.append(f"- {k}: {m['scored_trades']} scored trades, Brier {m['brier']} vs base rate {m['brier_base_rate']}. Grades: " +
                 ", ".join(f"{g} {v['trades']} trades won {v['won_pct']}% {f(v['avg_r'])}" for g, v in sorted(m["grades"].items())))
    L += ["", "## Not tested today", ""] + [f"- {a}: {b}" for a, b in UNTESTABLE]
    L += ["", "## Caveats", "",
          "- Intraday results use Alpaca SIP 15m/1h bars of the ETF proxies (2016 on); live cards use Yahoo, so every intraday signal is labelled 'delayed data'.",
          "- Costs: Trading 212's published average spreads (22 Nov 2026) where read; WTI, FX, US30 and US2000 spreads and some financing rates are estimates (data/costs.csv confirmed=false).",
          "- Stock results are today's index members (survivorship: biased upward). Futures are Yahoo continuous contracts (roll gaps).",
          "- Per-strategy detail (by market, year, regime, hour, filters, walk-forward picks, parameter plateau): the `<id>_<group>.md` files in this folder."]
    (out / "REPORT.md").write_text("\n".join(L) + "\n")
    SITE.parent.mkdir(parents=True, exist_ok=True)
    SITE.write_text(json.dumps({"built": res["built"], "folder": str(out.relative_to(ROOT)), "trials": trials, "summary": S,
                                "rows": board, "meta_labelling": t3.get("meta", {}), "untestable": UNTESTABLE,
                                "validation": "research/validation_v3.json"}, indent=1, default=str))
    ph = ROOT / "research" / "phase-2-summary.md"
    ph.write_text("\n".join([f"# Phase 2 summary (strategy research, {out.name})", "",
                             f"Tested: {len(board)} strategy × market cells, {trials} counted trials (every grid variant × group, every filter test, Tier 3).", ""]
                            + [f"- {s}" for s in S] + ["", f"Full leaderboard and caveats: `{out.relative_to(ROOT)}/REPORT.md`.", "",
                                                       "## Recommended next",
                                                       "",
                                                       "- Paper-trade the PROMISING daily index strategies (E34, E20, E22, E24, E48) from 30 Nov 2026 and judge each once at 100 forward trades.",
                                                       "- Data that would give a fair chance: confirmed T212 spreads by time of day; longer intraday history for the CFDs themselves (futures, not ETF proxies); point-in-time index membership; historical options data for the gamma/opex ideas.",
                                                       "- Remove the engine's grades from the cards, or recalibrate them (needs your OK)."]) + "\n")
    return f"wrote {out / 'REPORT.md'}, {ph}, {SITE}"


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(ROOT / "research" / "results" / "2026-11-29"))
    print(write(Path(ap.parse_args().out).resolve()))

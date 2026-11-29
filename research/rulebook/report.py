"""MY_STRATEGIES.md and backtests/research/my_strategies.json from research/results/<date>/rulebook/trades_*.csv.gz.

python -m research.rulebook.report [--out research/results/2026-11-29]
Every number is computed here from the trade files; the words around them are fixed or chosen by the numbers.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

from research.harness import protocol as P
from research.rulebook.core import NAMES

ROOT = Path(__file__).resolve().parents[2]
SITE = ROOT / "backtests" / "research" / "my_strategies.json"
ABL_TEXT = {"core": "sweep → BOS, entry at the BOS close, no filters (baseline)", "entry_ob_edge": "entry: OB near edge", "entry_ob_mid": "entry: OB midpoint",
            "entry_fvg_edge": "entry: FVG near edge", "entry_fvg_ce": "entry: FVG midpoint (CE)", "entry_eq": "entry: EQ of the leg",
            "+discount": "+ discount/premium entry", "+bias": "+ daily bias", "+htf": "+ 4h/1h bias agree", "+smt": "+ SMT (US100 vs US500)",
            "+windows": "+ entry windows 09:50-10:10 / 13:50-14:10", "+pressure": "+ pressure candle at entry", "+news": "+ avoid FOMC ±15 min",
            "source_session": "sweep source: session highs/lows only", "source_pdhl": "sweep source: PDH/PDL only",
            "source_htf": "sweep source: 1h/4h swings only", "source_equal": "sweep source: equal highs/lows only"}


def load(out: Path) -> pd.DataFrame:
    fs = sorted((out / "rulebook").glob("trades_*.csv.gz"))
    t = pd.concat([pd.read_csv(f) for f in fs], ignore_index=True)
    for k in ("signal_time", "fill_time", "exit_time"):
        t[k] = pd.to_datetime(t[k], utc=True)
    return t


def stats(t: pd.DataFrame, trials: int) -> dict:
    if t.empty:
        return {"trades": 0}
    s = P.stats(t)
    s["dsr"] = P.deflated_sharpe(P.monthly(t), trials)
    s["markets"] = sorted(t["market"].unique().tolist())
    return s


def status(s: dict) -> tuple:
    why = []
    n = s.get("trades", 0)
    if n == 0:
        return "FAIL", ["no trades"]
    if n < 100:
        why.append(f"{n} trades (< 100)")
    if s["ci95"][0] is None or s["ci95"][0] <= 0:
        why.append("95% interval includes zero")
    if (s.get("profit_factor") or 0) < 1.2:
        why.append(f"profit factor {s.get('profit_factor')} < 1.2")
    if (s.get("avg_r_stress") or -1) <= 0:
        why.append("not positive at 1.5x costs")
    if s.get("mc_dd_12m_p95_pct") is None or s["mc_dd_12m_p95_pct"] > 10:
        why.append(f"12-month drawdown p95 {s.get('mc_dd_12m_p95_pct')}% > 10%")
    if s.get("dsr") is None or s["dsr"] < 0.95:
        why.append(f"deflated Sharpe {None if s.get('dsr') is None else round(s['dsr'], 3)} < 0.95")
    if not why:
        return "PASS", []
    if s["avg_r"] > 0 and n >= 30:
        return "PROMISING", why
    return "FAIL", ([f"loses after costs ({s['avg_r']:+.3f}R)"] if s["avg_r"] <= 0 else []) + why


def f(x, nd=3):
    return "–" if x is None or (isinstance(x, float) and np.isnan(x)) else f"{x:+.{nd}f}"


def write(out: Path) -> str:
    t = load(out)
    trials = int(t.groupby(["strategy", "run", "market"]).ngroups)
    board, per_market, exits, stops = [], {}, {}, {}
    for u in [f"U{k}" for k in range(1, 20)]:
        g = t[(t["strategy"] == u) & (t["run"] == "as_written")]
        s = stats(g, trials)
        st, why = status(s)
        b = {"id": u, "name": NAMES[u], "status": st, "why_not": why, **{k: s.get(k) for k in (
            "trades", "win_pct", "avg_r", "avg_r_gross", "avg_r_stress", "ci95", "profit_factor", "max_dd_r", "max_losing_run",
            "hold_hours_median", "mc_dd_12m_p95_pct", "dsr", "from", "to", "trades_per_month", "markets")}}
        board.append(b)
        per_market[u] = {m: {"trades": int(len(x)), "win_pct": round(float((x["net_r"] > 0).mean() * 100), 1), "avg_r": round(float(x["net_r"].mean()), 4)}
                         for m, x in g.groupby("market")}
        allu = t[t["strategy"] == u]
        exits[u] = {r: {"trades": int(len(x)), "win_pct": round(float((x["net_r"] > 0).mean() * 100), 1), "avg_r": round(float(x["net_r"].mean()), 4)}
                    for r, x in allu.groupby("run")}
    order = {"PASS": 0, "PROMISING": 1, "FAIL": 2}
    board.sort(key=lambda b: (order[b["status"]], -(b["avg_r"] if b.get("avg_r") is not None else -9)))
    # ablation
    ab = t[t["strategy"] == "ABL"]
    base = ab[ab["run"] == "core"]["net_r"].mean() if len(ab) else np.nan
    abl = []
    for r in ABL_TEXT:
        x = ab[ab["run"] == r]
        if x.empty:
            abl.append({"run": r, "what": ABL_TEXT[r], "trades": 0})
            continue
        s = P.stats(x)
        d = s["avg_r"] - base
        verdict = ("adds edge" if s["ci95"][0] is not None and s["ci95"][0] > 0 and d > 0.02 else
                   "hurts" if d < -0.02 else "does nothing measurable" if r != "core" else "baseline")
        abl.append({"run": r, "what": ABL_TEXT[r], "trades": s["trades"], "win_pct": s["win_pct"], "avg_r": s["avg_r"], "delta_r": round(d, 4),
                    "ci95": s["ci95"], "verdict": verdict})
    # summary
    prom = [b for b in board if b["status"] == "PROMISING"]
    passed = [b for b in board if b["status"] == "PASS"]
    fail = [b for b in board if b["status"] == "FAIL"]
    best_exit = {}
    for u, d in exits.items():
        cands = {k: v for k, v in d.items() if k.startswith("exit_") or k == "as_written"}
        if cands:
            k = max(cands, key=lambda k: cands[k]["avg_r"] if cands[k]["trades"] >= 30 else -9)
            best_exit[u] = k
    mine_vs = [(u, d["as_written"]["avg_r"], d.get("exit_r2", {}).get("avg_r")) for u, d in exits.items()
               if "as_written" in d and "exit_r2" in d and d["as_written"]["trades"] >= 30]
    r2_better = sum(1 for _, a, b in mine_vs if b is not None and b > a)
    stop_wide = [(u, d.get("stop_atr3", {}).get("avg_r"), d["as_written"]["avg_r"]) for u, d in exits.items() if "as_written" in d and "stop_atr3" in d]
    wide_better = sum(1 for _, a, b in stop_wide if a is not None and a > b)
    adds = [a for a in abl if a.get("verdict") == "adds edge"]
    hurts = [a for a in abl if a.get("verdict") == "hurts"]
    focus = sorted([b for b in board if (b.get("trades") or 0) >= 100 and b["status"] in ("PASS", "PROMISING")], key=lambda b: (b["ci95"][0] if b.get("ci95") and b["ci95"][0] is not None else -9), reverse=True)[:2]
    S = [f"**{len(passed)} of 19 pass, {len(prom)} are PROMISING, {len(fail)} fail** as written (Trading 212 costs, retail fill delay, stop slippage; "
         f"{trials} counted runs). Until a strategy passes and then proves itself in the virtual record, the answer for real money is **no trade**."]
    if prom or passed:
        S.append("**What in your method works (so far):** " + "; ".join(f"{b['id']} {b['name']}: {b['trades']} trades, won {b['win_pct']}%, {f(b['avg_r'])}R a trade "
                                                                      f"(interval {f(b['ci95'][0])} to {f(b['ci95'][1])})" for b in (passed + prom)[:5]) + ".")
    S.append("**What doesn't:** " + ", ".join(f"{b['id']} ({f(b.get('avg_r'))}R over {b.get('trades', 0)})" for b in fail if b.get("trades")) +
             (". No setup met all of its rules (the 2R minimum included): " + ", ".join(b["id"] for b in fail if not b.get("trades")) if any(not b.get("trades") for b in fail) else "") + ".")
    if mine_vs:
        S.append(f"**Exits:** a fixed 2R target beat your T1-half-then-breakeven exit on {r2_better} of {len(mine_vs)} strategies. "
                 f"**Stops:** a 3× ATR stop beat the sweep-wick stop on {wide_better} of {len(stop_wide)} (tight stops pay the spread on every trade).")
    S.append("**Building blocks** (ablation of the core sweep → BOS model): " +
             (("adds edge: " + ", ".join(a["what"] for a in adds) + ". ") if adds else "nothing clearly adds edge. ") +
             (("hurts: " + ", ".join(a["what"] for a in hurts) + ".") if hurts else ""))
    S.append("**Stop doing:** " + (", ".join(f"{b['id']}" for b in fail if (b.get("avg_r") or 0) < -0.1 and (b.get("trades") or 0) >= 100) or "nothing stands out as clearly harmful")
             + " (losing more than 0.1R a trade over 100+ trades).")
    if focus:
        S.append("**Focus on:** " + " and ".join(f"{b['id']} {b['name']}" for b in focus) +
                 " — the only one(s) not losing after costs; its edge is about zero, so as paper trades only, until the forward record says otherwise. "
                 "Phase 3 below adds H1 (U17 + SMT confirmation).")
    L = [f"# My strategies: the rulebook tested ({out.name})", "",
         "Rules: `docs/strategy-rulebook.md` (yours, unchanged). Pre-registration: `research/registry.md` amendment 2 (readings of vague rules flagged there). "
         "Markets: US100 = QQQ, US500 = SPY, GOLD = GLD (Alpaca SIP regular-session bars, 5m from 2020, 1m for the 1m tests). "
         "Asia/London levels from futures (mid-2024 on): U15, U16, U19 and the session-source ablation are a **short sample**. "
         "FX could not be tested (no intraday FX history). Every result is after Trading 212 costs; 'as written' means no parameter was fitted.", "",
         "## Plain-English summary", ""] + [f"- {s}" for s in S]
    L += ["", "## Leaderboard: U1-U19 as written", "",
          "| # | Strategy | Markets | Trades | Won | Avg R | Avg R 1.5x costs | 95% interval | PF | Max DD | Longest losing run | Median hold (h) | Deflated Sharpe | Status |",
          "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for k, b in enumerate(board, 1):
        ci = b.get("ci95") or [None, None]
        L.append(f"| {k} | {b['id']} {b['name']} | {', '.join(b.get('markets') or [])} | {b.get('trades') or 0} | "
                 f"{'–' if b.get('win_pct') is None else str(b['win_pct']) + '%'} | {f(b.get('avg_r'))} | {f(b.get('avg_r_stress'))} | "
                 f"{f(ci[0])} to {f(ci[1])} | {b.get('profit_factor') or '–'} | {b.get('max_dd_r') if b.get('max_dd_r') is not None else '–'}R | "
                 f"{b.get('max_losing_run') if b.get('max_losing_run') is not None else '–'} | {b.get('hold_hours_median', '–')} | "
                 f"{'–' if b.get('dsr') is None else round(b['dsr'], 3)} | **{b['status']}** |")
    L += ["", "## Which building blocks add edge (ablation, core model, US100 + US500, 5m)", "",
          "| Change | Trades | Won | Avg R | vs baseline | 95% interval | Verdict |", "|---|---|---|---|---|---|---|"]
    for a in abl:
        if a["trades"]:
            L.append(f"| {a['what']} | {a['trades']} | {a['win_pct']}% | {f(a['avg_r'])} | {f(a['delta_r'])} | {f(a['ci95'][0])} to {f(a['ci95'][1])} | {a['verdict']} |")
        else:
            L.append(f"| {a['what']} | 0 | – | – | – | – | no trades |")
    L += ["", "## Exits and stops (each U; avg R after costs, trades)", "",
          "| Strategy | as written | 2R | 3R | ATR trail | opposite liquidity | T1-half + BE | 1× ATR stop | 2× ATR stop | 3× ATR stop | other |",
          "|---|---|---|---|---|---|---|---|---|---|---|"]
    cell = lambda d, k: f"{f(d[k]['avg_r'])} ({d[k]['trades']})" if k in d else "–"
    for u in [f"U{k}" for k in range(1, 20)]:
        d = exits.get(u, {})
        other = ", ".join(f"{k}: {f(v['avg_r'])} ({v['trades']})" for k, v in d.items()
                          if k not in ("as_written", "exit_r2", "exit_r3", "exit_trail", "exit_opp", "exit_mine", "stop_atr1", "stop_atr2", "stop_atr3"))
        L.append(f"| {u} | {cell(d, 'as_written')} | {cell(d, 'exit_r2')} | {cell(d, 'exit_r3')} | {cell(d, 'exit_trail')} | {cell(d, 'exit_opp')} | "
                 f"{cell(d, 'exit_mine')} | {cell(d, 'stop_atr1')} | {cell(d, 'stop_atr2')} | {cell(d, 'stop_atr3')} | {other or '–'} |")
    L += ["", "The exit and stop columns are whole-sample (in-sample) comparisons: they show sensitivity, and picking from them is a new hypothesis "
          "that Phase 3 walk-forwards before anything is believed.", "", "## By market (as written)", "", "| Strategy | " +
          " | ".join(("QQQ (US100)", "SPY (US500)", "GLD (GOLD)")) + " |", "|---|---|---|---|"]
    for u in [f"U{k}" for k in range(1, 20)]:
        pm = per_market.get(u, {})
        L.append(f"| {u} | " + " | ".join(f"{pm[m]['trades']} trades, {pm[m]['win_pct']}%, {f(pm[m]['avg_r'])}R" if m in pm else "–" for m in ("QQQ", "SPY", "GLD")) + " |")
    L += ["", "## Why each is not PASS", ""] + [f"- {b['id']}: {'; '.join(b['why_not'])}" for b in board if b["status"] != "PASS"]
    (out / "MY_STRATEGIES.md").write_text("\n".join(L) + "\n")
    SITE.parent.mkdir(parents=True, exist_ok=True)
    keep = {}
    if SITE.exists():  # the one-look extension (amendment 4) is not re-run weekly: keep it
        prev = json.loads(SITE.read_text())
        keep = {k: prev[k] for k in ("extended",) if k in prev}
    SITE.write_text(json.dumps({"built": str(pd.Timestamp.now(tz="UTC"))[:16], "trials": trials, "summary": S, "board": board, "ablation": abl,
                                "exits": exits, "by_market": per_market, "best_exit": best_exit, **keep}, indent=1, default=str))
    return f"wrote {out / 'MY_STRATEGIES.md'} and {SITE}"


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(ROOT / "research" / "results" / "2026-11-29"))
    print(write(Path(ap.parse_args().out).resolve()))

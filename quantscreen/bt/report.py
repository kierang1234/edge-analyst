"""BACKTEST.md: the latest run of every setup, development data only."""
from __future__ import annotations

import json
from pathlib import Path

from .costs import PROFILE_NOTES
from .registry import variants_tried

ROOT = Path(__file__).resolve().parents[2]
RUNS = ROOT / "backtests" / "runs"


def _hash(setup: str) -> str:
    from .registry import config_hash
    p = ROOT / "setups" / f"{setup}.json"
    return config_hash(json.loads(p.read_text())) if p.exists() else ""


def latest_results() -> list:
    out = []
    for d in sorted(RUNS.glob("*")):
        runs = sorted(d.glob("*/result.json"))
        if runs:
            out.append(json.loads(runs[-1].read_text()))
    return out


def _ord(x) -> str:
    n = int(round(x))
    return f"{n}{'th' if 10 <= n % 100 <= 20 else {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th')}"


def _r(x, d=3):
    return "–" if x is None else f"{x:+.{d}f}"


def _s(s: dict | None) -> str:
    if not s or not s.get("n"):
        return "–"
    return f"{s['n']} · {s['win_rate']:.0f}% · {_r(s['expectancy'])}R"


def verdict(r: dict) -> str:
    if r.get("kind") == "portfolio":
        s, q = r.get("strategy_net", {}), r.get("qqq_buy_hold", {})
        if not s:
            return "No trades"
        beat = s["cagr_pct"] > q.get("cagr_pct", 0)
        return (f"{'Beat' if beat else 'Did not beat'} QQQ buy-and-hold after costs ({s['cagr_pct']:.1f}% vs {q.get('cagr_pct', 0):.1f}% a year); "
                f"{_ord(r['random_baskets']['pctl_strategy'])} percentile of random baskets")
    if r.get("kind") == "buckets":
        b = {x["bucket"]: x for x in r.get("buckets", [])}
        p, w = b.get("Primed", {}), b.get("Weak", {})
        pe = (p.get("net_shares") or {}).get("expectancy")
        we = (w.get("net_shares") or {}).get("expectancy")
        if not p.get("trades"):
            return "Too few 'Primed' signals on this universe to compare"
        return f"Primed {_r(pe)}R vs Weak {_r(we)}R per trade after costs ({p['trades']} vs {w.get('trades', 0)} trades)"
    e = (r.get("expectancy") or {}).get("shares")
    if not r.get("trades"):
        return "No trades"
    rnd = r.get("random", {}).get("pctl_net_shares")
    if e is None or e <= 0:
        return "Lost money after costs"
    if rnd is not None and rnd < 95:
        return f"Made money after costs but no better than random entries ({_ord(rnd)} percentile)"
    return f"Made money after costs and beat {rnd:.0f}% of random-entry runs: a candidate for validation (Prompt 5)"


def write_report(path: Path = ROOT / "BACKTEST.md") -> str:
    res = latest_results()
    L = ["# Backtest results (Prompt 4)", "",
         "**Development data only.** The newest 30% of every timeframe is held out, untouched, for validation (Prompt 5); "
         "start dates are in `backtests/holdout.json`. Setups were written in `setups/` and committed before any run. "
         "Nothing was tuned after seeing results; any change is a new variant in `backtests/registry.csv`.", "",
         "Cells read *trades · win rate · expectancy per trade (R)*. Net = after costs. Costs:"]
    L += [f"- `{k}`: {v}" for k, v in PROFILE_NOTES.items()]
    L += ["", "Rules: signals use completed bars; entries fill on a later bar; a bar touching both stop and target counts as "
          "stopped; gaps through a stop fill at the open; one trade at a time per symbol; intraday trades are flat at the "
          "session close. Random-entry baseline: the same number of trades per market on random eligible bars, same "
          "sides, stop distances (in ATRs), targets and exits, 200 runs; the percentile is where the setup's net "
          "expectancy sits among them.", "",
         "Caveats: stocks are today's Nasdaq-100 members (survivorship bias). QQQ stands in for your US Tech 100 CFD. "
         "15-minute history is about 60 days, so 15m results are thin. Under 30 trades means too few to judge.", "",
         "## Summary", "",
         "| Setup | TF | Dev data | Gross | Net (shares) | Net (US100 CFD est., QQQ only) | vs random (net) | Verdict |",
         "|---|---|---|---|---|---|---|---|"]
    for r in res:
        if r.get("kind") in ("portfolio", "buckets"):
            L.append(f"| `{r['setup']}` | {r['timeframe']} | {str(r.get('data_from'))[:10]} → {str(r.get('data_to'))[:10]} | see below | see below | – | – | {verdict(r)} |")
            continue
        rnd = r.get("random", {}).get("pctl_net_shares")
        L.append(f"| `{r['setup']}` | {r['timeframe']} | {str(r.get('data_from'))[:10]} → {str(r.get('data_to'))[:10]} | "
                 f"{_s(r.get('gross'))} | {_s(r.get('net_shares'))} | {_s(r.get('net_us100_cfd_est'))} | "
                 f"{'–' if rnd is None else _ord(rnd) + ' pct'} | {verdict(r)} |")
    for r in res:
        L += ["", f"## `{r['setup']}` ({r['timeframe']})", "", f"*{r['hypothesis']}*", "",
              f"Run `{r.get('run_id')}` · config `{r.get('config_hash') or _hash(r['setup'])}` · {r.get('symbols')} markets · holdout from "
              f"{str(r.get('holdout_start'))[:10]} · variants of this setup tried so far: {variants_tried(r['setup'])}", ""]
        if r.get("kind") == "portfolio":
            s, n, q, rb = r.get("strategy_gross", {}), r.get("strategy_net", {}), r.get("qqq_buy_hold", {}), r.get("random_baskets", {})
            L += ["| | CAGR | Volatility | Sharpe | Max drawdown | Total |", "|---|---|---|---|---|---|"]
            for name, m in (("Strategy, gross", s), ("Strategy, net", n), ("QQQ buy-and-hold", q)):
                if m:
                    L.append(f"| {name} | {m['cagr_pct']:.1f}% | {m['vol_pct']:.1f}% | {m['sharpe']} | {m['max_drawdown_pct']:.1f}% | {m['total_pct']:.0f}% |")
            if rb:
                L += ["", f"Random 5-stock baskets from the same list ({rb['reps']} runs): median CAGR {rb['median_cagr_pct']:.1f}%, "
                      f"5th-95th {rb['p5_p95_cagr_pct'][0]:.1f}% to {rb['p5_p95_cagr_pct'][1]:.1f}%. The strategy sits at the "
                      f"{_ord(rb['pctl_strategy'])} percentile. Weeks beating QQQ: {r.get('beat_qqq_weeks_pct')}%. Average turnover "
                      f"{r.get('avg_turnover')} of the portfolio a week."]
            continue
        if r.get("kind") == "buckets":
            L += ["| Bucket | Signals | Trades | Gross | Net | Next day (net %) | 5 days (net %) | 5 days up |", "|---|---|---|---|---|---|---|---|"]
            for b in r.get("buckets", []):
                L.append(f"| {b['bucket']} | {b['signals']} | {b['trades']} | {_s(b.get('gross'))} | {_s(b.get('net_shares'))} | "
                         f"{b.get('fwd1_net_pct', '–')} | {b.get('fwd5_net_pct', '–')} | {b.get('fwd5_up_pct', '–')}% |")
            L += ["", "Left out (can't be rebuilt from history): " + ", ".join(r.get("omitted", [])) + ". Caveats: " + "; ".join(r.get("caveats", [])) + "."]
            continue
        if not r.get("trades"):
            L.append("No trades.")
            continue
        L += ["| Market | Gross | Net (shares) | Net (CFD est.) |", "|---|---|---|---|"]
        for m in r.get("by_market", []):
            L.append(f"| {m['market']} | {_s(m.get('gross'))} | {_s(m.get('net_shares'))} | {_s(m.get('net_us100_cfd_est'))} |")
        g, n = r.get("gross", {}), r.get("net_shares", {})
        L += ["", f"All: max drawdown {n.get('max_drawdown')}R net, longest losing run {n.get('longest_losing_streak')}, profit factor "
              f"{n.get('profit_factor')}. Sides: " + ", ".join(f"{x['side']} {_s(x['net_shares'])}" for x in r.get("by_side", [])) +
              ". Exits: " + ", ".join(f"{k} {v}" for k, v in r.get("exit_reasons", {}).items()) + "."]
        rnd, bh = r.get("random", {}), r.get("buy_hold", {})
        if rnd.get("reps"):
            L.append(f"Random entries with the same exits: gross {_r(rnd.get('gross_mean'))}R, net {_r(rnd.get('net_shares_mean'))}R per trade "
                     f"(setup at the {_ord(rnd.get('pctl_gross') or 0)} percentile gross, {_ord(rnd.get('pctl_net_shares') or 0)} net).")
        if bh:
            L.append(f"Buy-and-hold over the same window: QQQ {_r(bh.get('qqq_total_pct'), 1)}%, median stock {_r(bh.get('median_total_pct'), 1)}%; "
                     f"average {bh.get('hold_bars')}-bar return {_r(bh.get('median_avg_hold_pct'), 3)}% (median stock).")
    text = "\n".join(L) + "\n"
    path.write_text(text)
    return text

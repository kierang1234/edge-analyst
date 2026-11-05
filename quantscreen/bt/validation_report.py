"""VALIDATION.md (filled in fully once the holdout has run)."""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "backtests" / "validation"


def _f(x, d=3):
    return "–" if x is None else f"{x:+.{d}f}"


def write_validation(path: Path = ROOT / "VALIDATION.md") -> str:
    dev = json.loads((OUT / "dev.json").read_text()) if (OUT / "dev.json").exists() else {}
    ho = json.loads((OUT / "holdout.json").read_text()) if (OUT / "holdout.json").exists() else {}
    rev = (OUT / "reviews.md").read_text() if (OUT / "reviews.md").exists() else ""
    L = ["# Validation (Prompt 5)", "",
         "Every setup starts as **Rejected**. The rules for Approved / Watch / Rejected were committed in "
         "`validation/criteria.json` before any validation run and before the holdout was read. Approved needs all of: "
         "≥100 holdout trades (≥100 weeks for the rotation); 95% bootstrap lower bound on holdout net expectancy > 0; "
         "Deflated Sharpe ≥ 0.95 counting every variant ever tried; PBO < 0.5 over nearby parameters; still positive with "
         "costs doubled; and a universe without survivorship bias (today's Nasdaq-100 stocks are capped at Watch). "
         "Watch = positive in the holdout but failing a rule. Units: R per trade after share-trading costs (the rotation: % a "
         "week above QQQ, after costs).", ""]
    if ho:
        meta = ho.pop("_meta", {})
        rows = [(s, g, v) for s, r in ho.items() for g, v in (r.get("groups") or {}).items()]
        approved = [f"`{s}` ({g})" for s, g, v in rows if v["label"] == "Approved"]
        watch = [f"`{s}` ({g})" for s, g, v in rows if v["label"] == "Watch"]
        L += ["## Bottom line", "",
              ("**Approved: " + ", ".join(approved) + ".**") if approved else "**Nothing passed. No setup is Approved, so the "
              "system's answer is \"no trade\" for every setup tested.**",
              ("Watch (positive in the holdout but failing at least one rule): " + ", ".join(watch) + ".") if watch else "Nothing reached Watch.", ""]
        L += ["## Labels", "", "| Setup | Market | Label | Holdout n | Net expectancy | 95% CI | DSR | PBO | Costs ×2 | Without best 5 | Failed |",
              "|---|---|---|---|---|---|---|---|---|---|---|"]
        for s, r in ho.items():
            if r.get("untestable"):
                L.append(f"| `{s}` | – | Rejected | – | – | – | – | – | – | – | untestable: {r['untestable']} |")
                continue
            for g, v in r["groups"].items():
                failed = ", ".join(k for k, c in v["checks"].items() if not c["pass"])
                ci = v.get("ci")
                L.append(f"| `{s}` | {g} | **{v['label']}** | {v['n']} | {_f(v.get('expectancy'))} | "
                         f"{'–' if not ci else f'{ci[0]:+.3f} to {ci[1]:+.3f}'} | {_f((v.get('dsr') or {}).get('dsr'), 2)} | "
                         f"{_f(((dev.get(s, {}).get('pbo') or {}).get(g) or {}).get('pbo'), 2)} | {_f(v.get('costs_doubled'))} | {_f(v.get('without_best5'))} | {failed or '–'} |")
        L += ["", "## Stress and regimes (holdout)", "",
              "| Setup | Market | Bull | Bear | High volatility | Trade-by-trade CI (for comparison) | CFD est. (QQQ) |", "|---|---|---|---|---|---|---|"]
        for s, r in ho.items():
            for g, v in (r.get("groups") or {}).items():
                rg = v.get("regimes") or {}
                cell = lambda k: f"{rg[k]['n']} · {_f(rg[k]['expectancy'])}" if rg.get(k) and rg[k]["n"] else "–"
                b = v.get("iid_ci")
                L.append(f"| `{s}` | {g} | {cell('bull')} | {cell('bear')} | {cell('high_vol')} | "
                         f"{'–' if not b else f'{b[0]:+.3f} to {b[1]:+.3f}'} | {_f(v.get('cfd_est_expectancy'))} |")
        first = next(iter(ho.values()))
        L += ["", f"Deflated Sharpe: trials counted {first.get('n_trials', '–')} (every distinct variant in `backtests/registry.csv`); "
              f"variance of trial Sharpes {meta.get('var_trials', 0):.5f} from {meta.get('trials_in_variance', 0)} variant runs across all setups; "
              "Sharpe measured on one value per signal day. The 95% CI resamples whole signal days, so trades on the same day "
              "count as one piece of evidence. "
              "Regimes are judged at the previous close: bull = QQQ above its 200-day SMA, high volatility = QQQ 20-day "
              "volatility in the top third of its development history."]
    L += ["", "## Development-data checks", "",
          "Time slices: the development period cut into 5 equal stretches (the parameters are fixed, so nothing is refitted: this checks "
          "the result holds across time, not a walk-forward refit).", "",
          "| Setup | Time slices positive (of 5) | Entry one bar later | Nearby variants positive | PBO by market |", "|---|---|---|---|---|"]
    for s, d in dev.items():
        dl = "; ".join(f"{g} {_f(x['expectancy'])} (was {_f(d['base'].get(g, {}).get('expectancy'))})" for g, x in d["delay1"].items())
        pb = "; ".join(f"{g} {_f(v.get('pbo'), 2)}" for g, v in (d.get("pbo") or {}).items())
        L.append(f"| `{s}` | {d['folds_positive']} | {dl} | {d['nearby_positive']} of {len(d['nearby'])} | {pb} |")
    L += ["", "PBO from one set of variants is noisy (on pure noise it ranges 0.05-0.9 around 0.5): read it alongside how many "
          "nearby variants stayed positive."]
    if rev:
        L += ["", "## Sceptical reviews", "", rev]
    holdout_log = ROOT / "backtests" / "holdout.json"
    if holdout_log.exists():
        log = json.loads(holdout_log.read_text())
        uses = [(tf, u) for tf, v in log.items() for u in v.get("used", [])]
        forced = [u for _, u in uses if u.get("forced_repeat")]
        L += ["", "## Holdout use log", "", f"{len(uses)} holdout uses recorded in `backtests/holdout.json`; "
              f"{len(forced)} forced repeats" + (": " + ", ".join(f"{u['setup']} at {u['at']}" for u in forced) if forced else "") + "."]
    text = "\n".join(L) + "\n"
    path.write_text(text)
    return text

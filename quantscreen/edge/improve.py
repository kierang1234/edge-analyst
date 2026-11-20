"""The guarded improvement loop: `python -m quantscreen.edge improve`.

1. Reads the latest run (reports/<run_id>/). Splits its period by time: development (first 60%), test (next 25%),
   holdout (last 15%).
2. Finds the weakest conditions in DEVELOPMENT trades only, and proposes at most 4 small, explainable changes:
   skip a setup in an hour that lost, skip a setup in a 1h regime that lost, or widen the stop buffer when stops were
   hit by noise (losers that had gone +1R first).
3. Re-runs the engine with each change on the TEST window (data it wasn't designed on) and compares with the same
   window under the current parameters.
4. Accepts only if test expectancy improves by more than a bar that rises with every variant ever tried (multiple
   testing), trades stay at 100+, the max drawdown isn't more than 10% worse, and it holds in 2 of 3 ticker groups
   (mega-cap tech, other Nasdaq-100, volatile names). Flags overfitting when development gains far exceed test gains.
5. A change that passes is checked ONCE on the holdout (ledger: config/holdout_ledger.json). If it still passes it is
   written as a proposal (config/proposals/engine_params_v<N>.yaml) for your approval; config/engine_params.yaml is
   never changed here. Every run is appended to docs/CHANGELOG_EDGE.md, accepted or not.
"""
from __future__ import annotations

import copy
import json
import math
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd

from . import data as ed
from . import metrics as m

ROOT = Path(__file__).resolve().parents[2]
REPORTS = ROOT / "reports"
LEDGER = ROOT / "config" / "holdout_ledger.json"
CHANGELOG = ROOT / "docs" / "CHANGELOG_EDGE.md"
PROPOSALS = ROOT / "config" / "proposals"
GROUPS = {"mega-cap tech": {"AAPL", "MSFT", "NVDA", "AMZN", "GOOGL", "META", "AVGO", "TSLA", "QQQ", "US100"},
          "volatile": {"BE", "OIL", "MU", "AMD", "PLTR", "MRVL", "CRWD"}}
MIN_TRADES, MAX_DD_WORSE, BASE_BAR = 100, 0.10, 0.02


def group_of(sym: str) -> str:
    for g, names in GROUPS.items():
        if sym in names:
            return g
    return "other Nasdaq-100"


def latest_run() -> Path:
    runs = sorted(p for p in REPORTS.glob("*") if (p / "trades.csv").exists())
    if not runs:
        raise SystemExit("No run to improve on: run `python -m quantscreen.edge run` first.")
    return runs[-1]


def _ledger() -> dict:
    try:
        return json.loads(LEDGER.read_text())
    except (OSError, ValueError):
        return {"variants_tried": 0, "holdout_uses": []}


def findings(dev: pd.DataFrame) -> list:
    out = []
    for (s, h), g in dev.groupby(["setup_id", "hour_et"]):
        if len(g) >= 15 and g["net_r"].mean() < -0.2:
            out.append({"kind": "block_hour", "setup": s, "hours_et": [int(h)], "why": f"{s} lost {g['net_r'].mean():+.2f}R at {h}:00 ET in development ({len(g)} trades)"})
    for (s, r), g in dev.groupby(["setup_id", "regime_1h"]):
        if len(g) >= 15 and g["net_r"].mean() < -0.2:
            out.append({"kind": "block_regime", "setup": s, "regimes": [r], "why": f"{s} lost {g['net_r'].mean():+.2f}R in a 1h '{r}' regime in development ({len(g)} trades)"})
    losers = dev[dev["net_r"] <= 0]
    if len(losers) >= 30 and (losers["mfe_r"] >= 1).mean() > 0.35:
        out.append({"kind": "stop_buffer", "value": 0.4, "why": f"{(losers['mfe_r'] >= 1).mean():.0%} of losing trades were +1R first: stops may sit inside the noise"})
    out.sort(key=lambda f: 0 if f["kind"] == "stop_buffer" else 1)
    return out[:4]


def apply(params: dict, f: dict) -> dict:
    p = copy.deepcopy(params)
    if f["kind"] == "stop_buffer":
        p["setups"]["stop_buffer_atr"] = f["value"]
    else:
        p.setdefault("blocks", []).append({k: f[k] for k in ("setup", "hours_et", "regimes", "why") if k in f})
    return p


def _replay_one(args) -> list:
    sym, start, end, params = args
    from .replay import replay_symbol
    from .run import _events
    try:
        bars, ctx = ed.load(sym), ed.load_ctx(sym)
        return replay_symbol(sym, bars, ctx, _events(), start, end, params)["trades"]
    except Exception:
        return []


def replay_window(symbols: list, start, end, params: dict, workers: int) -> pd.DataFrame:
    with ProcessPoolExecutor(workers) as ex:
        res = list(ex.map(_replay_one, [(s, start, end, params) for s in symbols]))
    return pd.DataFrame([t for r in res for t in r])


def compare(base: pd.DataFrame, cand: pd.DataFrame, bar: float) -> dict:
    sb, sc = m.stats(base["net_r"]) if len(base) else {"n": 0}, m.stats(cand["net_r"]) if len(cand) else {"n": 0}
    # Phase 1 objective: rank by R a month (expectancy x trades a month over the same test window), never by win rate.
    # The bar (in R a trade) is scaled to R a month by the larger trade rate, so a filter can't pass by trading less.
    from .objective import months
    both = pd.concat([x["fill_utc"] for x in (base, cand) if len(x) and "fill_utc" in x]) \
        if any(len(x) and "fill_utc" in x for x in (base, cand)) else pd.Series(dtype=str)  # same window: no dates, rates per window
    mo = months(pd.to_datetime(both, utc=True).min(), pd.to_datetime(both, utc=True).max()) if len(both) else 1.0
    tpm_b, tpm_c = sb.get("n", 0) / mo, sc.get("n", 0) / mo
    rpm_b, rpm_c = (sb.get("expectancy_r") or 0) * tpm_b, (sc.get("expectancy_r") or 0) * tpm_c
    gain = rpm_c - rpm_b
    bar = bar * max(tpm_b, tpm_c, 1e-9)
    groups_ok = 0
    for g in ("mega-cap tech", "other Nasdaq-100", "volatile"):
        b, c = base[base["symbol"].map(group_of) == g], cand[cand["symbol"].map(group_of) == g]
        if len(c) and len(b) and c["net_r"].mean() >= b["net_r"].mean():
            groups_ok += 1
    dd_ok = (sc.get("max_drawdown_r") or 0) <= (sb.get("max_drawdown_r") or 0) * (1 + MAX_DD_WORSE) + 1e-9
    reasons = []
    if gain <= bar:
        reasons.append(f"R-a-month gain {gain:+.3f} is not above the bar {bar:.3f} ({rpm_b:+.2f} -> {rpm_c:+.2f}R a month)")
    if sc.get("n", 0) < MIN_TRADES:
        reasons.append(f"only {sc.get('n', 0)} test trades (needs {MIN_TRADES})")
    if not dd_ok:
        reasons.append("max drawdown more than 10% worse")
    if groups_ok < 2:
        reasons.append(f"holds in {groups_ok} of 3 ticker groups (needs 2)")
    return {"base": sb, "candidate": sc, "gain_r_per_month": round(gain, 3), "r_per_month": {"base": round(rpm_b, 3), "candidate": round(rpm_c, 3)},
            "gain_r": round((sc.get("expectancy_r") or 0) - (sb.get("expectancy_r") or 0), 3), "groups_ok": groups_ok, "passed": not reasons,
            "reasons": reasons}


def improve(universe: str = "nasdaq100", workers: int = 6, log=print) -> dict:
    from ..engine.decision import load_params
    run_dir = latest_run()
    trades = pd.read_csv(run_dir / "trades.csv")
    summ = json.loads((run_dir / "summary.json").read_text())
    if trades.empty:
        log("No trades in the latest run: nothing to improve.")
        return {}
    t = pd.to_datetime(trades["fill_utc"], utc=True)
    lo, hi = t.min(), t.max()
    cut1, cut2 = lo + (hi - lo) * 0.60, lo + (hi - lo) * 0.85
    dev, test_base = trades[t < cut1], trades[(t >= cut1) & (t < cut2)]
    params = load_params()
    led = _ledger()
    fs = findings(dev)
    symbols = sorted(trades["symbol"].unique())
    results = []
    for f in fs:
        led["variants_tried"] += 1
        bar = BASE_BAR * (1 + math.log(led["variants_tried"]))
        cand_params = apply(params, f)
        cand = replay_window(symbols, cut1, cut2, cand_params, workers)
        cmp_ = compare(test_base, cand, bar)
        dev_gain = (dev[~_matches(dev, f)]["net_r"].mean() - dev["net_r"].mean()) if f["kind"] != "stop_buffer" else None
        cmp_["overfit_flag"] = bool(dev_gain is not None and dev_gain - cmp_["gain_r"] > 0.15)
        holdout = None
        if cmp_["passed"]:
            if any(u.get("release") == params.get("version") for u in led["holdout_uses"]):
                cmp_["reasons"].append("the holdout was already used for this release: wait for new data")
                cmp_["passed"] = False
            else:
                base_h = trades[t >= cut2]
                cand_h = replay_window(symbols, cut2, None, cand_params, workers)
                holdout = compare(base_h, cand_h, 0.0)
                led["holdout_uses"].append({"release": params.get("version"), "run": run_dir.name, "finding": f["why"],
                                            "date": pd.Timestamp.now(tz="UTC").isoformat(timespec="minutes"), "passed": holdout["passed"]})
                cmp_["passed"] = holdout["passed"]
        results.append({"finding": f, "test": cmp_, "holdout": holdout, "bar": round(bar, 3)})
        log(f"{f['why']}: {'PASSED' if cmp_['passed'] else 'rejected'} ({'; '.join(cmp_['reasons']) or 'all checks passed'})")
    LEDGER.parent.mkdir(parents=True, exist_ok=True)
    LEDGER.write_text(json.dumps(led, indent=1))
    accepted = [r for r in results if r["test"]["passed"]]
    proposal = None
    if accepted:
        new = copy.deepcopy(params)
        for r in accepted:
            new = apply(new, r["finding"])
        new["version"] = int(params.get("version", 1)) + 1
        new["date"] = pd.Timestamp.now(tz="UTC").strftime("%Y-%m-%d")
        new["produced_by"] = f"improve on run {run_dir.name}: " + "; ".join(r["finding"]["why"] for r in accepted)
        PROPOSALS.mkdir(parents=True, exist_ok=True)
        import yaml
        proposal = PROPOSALS / f"engine_params_v{new['version']}.yaml"
        proposal.write_text(yaml.safe_dump(new, sort_keys=False))
    _changelog(run_dir.name, summ, results, proposal, led)
    return {"run": run_dir.name, "results": results, "proposal": str(proposal) if proposal else None}


def _matches(df: pd.DataFrame, f: dict) -> pd.Series:
    if f["kind"] == "block_hour":
        return (df["setup_id"] == f["setup"]) & df["hour_et"].isin(f["hours_et"])
    if f["kind"] == "block_regime":
        return (df["setup_id"] == f["setup"]) & df["regime_1h"].isin(f["regimes"])
    return pd.Series(False, index=df.index)


def _changelog(run_id: str, summ: dict, results: list, proposal, led: dict) -> None:
    CHANGELOG.parent.mkdir(parents=True, exist_ok=True)
    head = "" if CHANGELOG.exists() else ("# Engine changelog (edge)\n\nEvery improvement run, accepted or not. Parameter versions are never overwritten: "
                                          "accepted changes become proposals in config/proposals/ until you approve them.\n")
    lines = [f"\n## {pd.Timestamp.now(tz='UTC'):%Y-%m-%d %H:%M} UTC: improve on run {run_id}",
             f"Variants tried so far (all runs): {led['variants_tried']}. Baseline: {summ.get('overall', {}).get('n', 0)} trades, "
             f"{summ.get('overall', {}).get('expectancy_r')}R a trade after costs."]
    if not results:
        lines.append("- No finding met the thresholds (15+ development trades losing more than 0.2R, or 35% of losers +1R first).")
    for r in results:
        tst = r["test"]
        lines.append(f"- {r['finding']['why']} -> test: {tst['base'].get('expectancy_r')}R ({tst['base'].get('n', 0)}) vs "
                     f"{tst['candidate'].get('expectancy_r')}R ({tst['candidate'].get('n', 0)}), bar {r['bar']}R: "
                     f"**{'accepted' if tst['passed'] else 'rejected'}**" + (f" ({'; '.join(tst['reasons'])})" if tst["reasons"] else "")
                     + (" [overfitting flag: development gain far above test]" if tst.get("overfit_flag") else ""))
    lines.append(f"- Proposal for your approval: `{Path(proposal).relative_to(ROOT)}`" if proposal else "- No proposal: config/engine_params.yaml unchanged.")
    CHANGELOG.write_text((CHANGELOG.read_text() if CHANGELOG.exists() else head) + "\n".join(lines) + "\n")


def approve(version: int | None) -> str:
    """Your approval: make proposal v<version> the live parameters. The current file is archived first; nothing is lost."""
    import shutil
    from ..engine.decision import PARAMS, load_params
    if not version:
        return "Say which proposal: python -m quantscreen.edge approve <version>"
    src = PROPOSALS / f"engine_params_v{version}.yaml"
    if not src.exists():
        return f"No proposal {src.name} in config/proposals/"
    cur = load_params()
    PROPOSALS.mkdir(parents=True, exist_ok=True)
    shutil.copy(PARAMS, PROPOSALS / f"engine_params_v{cur.get('version')}_archived.yaml")
    shutil.copy(src, PARAMS)
    with CHANGELOG.open("a") as f:
        f.write(f"\n## {pd.Timestamp.now(tz='UTC'):%Y-%m-%d %H:%M} UTC: version {version} approved and live "
                f"(version {cur.get('version')} archived as config/proposals/engine_params_v{cur.get('version')}_archived.yaml)\n")
    return f"Version {version} is live. Commit and deploy to put it on the website."

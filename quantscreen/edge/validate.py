"""Phase 6 (v2 upgrade): the final validation on the one-time holdout, exactly as pre-registered in validation/phase6.json.

`python -m quantscreen.edge validate` reads the holdout (trades from config/factor_holdout.json's start) once for the release and
logs the use; a second run needs --force (logged and shown). Writes backtests/edge/validation_v2.json (Edge Report) and
docs/VALIDATION_V2.md. Nothing goes live: a passing clean item becomes a proposal.
"""
from __future__ import annotations

import json
import subprocess
from pathlib import Path

import numpy as np
import pandas as pd

from . import metrics as m
from . import objective as ob

ROOT = Path(__file__).resolve().parents[2]
SITE = ROOT / "backtests" / "edge" / "validation_v2.json"
DOC = ROOT / "docs" / "VALIDATION_V2.md"
BEFORE_COMMIT = "225423d"  # Phase 1 results as published (run 20261120-2303)
ET = "America/New_York"


def _ev(t: pd.DataFrame, a, b) -> dict:
    if t is None or not len(t):
        return {"n": 0, "meets": False, "why_not": ["no trades"]}
    e = ob.evaluate(t, a, b)
    return {k: e.get(k) for k in ("n", "expectancy_r", "ci95", "r_per_month", "trades_per_month", "pct_per_month_at_risk",
                                  "drawdown_12m_p95_pct", "win_rate_reported_not_optimised", "meets", "why_not", "from", "to")}


def _group(t: pd.DataFrame, col: str, a, b) -> list:
    out = []
    for k, g in t.groupby(col):
        e = _ev(g, a, b)
        out.append({"key": str(k), "n": e["n"], "expectancy_r": e.get("expectancy_r"), "ci95": e.get("ci95")})
    return sorted(out, key=lambda x: -x["n"])


def _ticker_group(sym: str) -> str:
    return "index (QQQ / US100)" if sym in ("QQQ", "US100") else "crude (OIL)" if sym == "OIL" else "stocks"


def _before() -> dict:
    try:
        txt = subprocess.run(["git", "show", f"{BEFORE_COMMIT}:config/edge.json"], cwd=ROOT, capture_output=True, text=True, check=True).stdout
        return json.loads(txt)
    except Exception:
        return {}


def _meta_filter(dev, hold, a, b) -> dict:
    from .factorlab import SITE as FA, _std, fit_logit, predict
    feats = json.loads(FA.read_text())["meta"]["features"]
    y = (dev["net_r"].to_numpy(float) > 0).astype(float)
    A, B = _std(dev[feats].to_numpy(float), hold[feats].to_numpy(float))
    w = fit_logit(A, y)
    ph = predict(w, B)
    take = ph > y.mean()
    return {"features": feats, "taken": _ev(hold[take], a, b), "all": _ev(hold, a, b), "dev_note": "dev walk-forward lift +0.007R, interval includes 0 (Phase 3)"}


def _playbook(dev, hold, a, b) -> dict:
    from .playbook import MIN_CELL, key, regime_of, shrunk
    for d in (dev, hold):
        d["regime"] = [regime_of(v, r, bb) for v, r, bb in zip(d["context/VIX level"], d["regime_1h"], d["volatility/Bollinger width percentile 15m"])]
        d["cell"] = [key(s, c) for s, c in zip(d["setup_id"], d["counter_trend"])]
    cells = [(s, rg) for (s, rg), g in dev.groupby(["cell", "regime"]) if len(g) >= MIN_CELL and shrunk(float(g["net_r"].mean()), len(g)) > 0]
    mask = np.array([(s, rg) in cells for s, rg in zip(hold["cell"], hold["regime"])])
    return {"cells": [f"{s} in {rg}" for s, rg in cells], "result": _ev(hold[mask], a, b)}


def _exits(dev, hold, a, b, log) -> dict:
    from . import exits as ex
    xd = ex.paths(dev, log=log)
    xh = ex.paths(hold, log=log)
    grid = ex._grid()
    best, best_r = None, -9.0
    for v in grid:
        vv = ex._resolve(v, xd)
        r = float(np.mean([ex.sim(x, *vv) for x in xd]))
        if r > best_r:
            best, best_r = (v, vv), r
    rh = [ex.sim(x, *best[1]) for x in xh]
    base = [ex.sim(x) for x in xh]
    fills = [x["fill_utc"] for x in xh]
    return {"rule": ex.label(best[0]), "fitted_as": str(best[1]), "dev_r": round(best_r, 4),
            "holdout": _ev(pd.DataFrame({"net_r": rh, "fill_utc": fills}), a, b),
            "holdout_current_exits": _ev(pd.DataFrame({"net_r": base, "fill_utc": fills}), a, b)}


def _noise_boundary(start: pd.Timestamp, end: str) -> dict:
    from .papers import _bars, noise_boundary
    p, _ = _bars("QQQ")
    t = noise_boundary(p, pd.Timestamp(end) + pd.Timedelta(days=1), start=start)
    return _ev(t, str(start.date()), end) | ({"without_best_5": round(float(np.sort(t["net_r"].to_numpy())[:-5].mean()), 4)} if len(t) > 10 else {})


def final(force: bool = False, log=print) -> dict:
    from .factorlab import LEDGER, _ledger, build_features, split
    led = _ledger()
    mine = [u for u in led["uses"] if u.get("release") == led["release"]]
    if mine and not force:
        raise SystemExit(f"the holdout was already used for {led['release']} on {mine[0]['date']}; a second look needs --force (logged)")
    run_id = json.loads((ROOT / "config" / "edge.json").read_text())["run_id"]
    allf = build_features(run_id, log=log)
    dev, hold, hs = split(allf)
    a, b = str(hold["fill_utc"].min())[:10], str(pd.to_datetime(hold["exit_utc"]).max())[:10]
    hold = hold.copy()
    hold["setup_key"] = [f"{s}_ct" if str(c).lower() == "true" else s for s, c in zip(hold["setup_id"], hold["counter_trend"])]
    dev["setup_key"] = [f"{s}_ct" if str(c).lower() == "true" else s for s, c in zip(dev["setup_id"], dev["counter_trend"])]
    log(f"Holdout {a} to {b}: {len(hold)} engine trades (read once for {led['release']}).")
    before = (_before().get("setups") or {})
    setups = []
    for k, g in hold.groupby("setup_key"):
        e = _ev(g, a, b)
        d = dev[dev["setup_key"] == k]["net_r"]
        bf = before.get(k) or {}
        setups.append({"setup": k, "holdout": e, "dev_n": int(len(d)), "dev_r": round(float(d.mean()), 4) if len(d) else None,
                       "before_n": bf.get("oos_trades"), "before_r": bf.get("oos_avg_r"),
                       "clean": False, "passes": False, "label": "already seen (Phase 1 report): forward test decides"})
    setups.sort(key=lambda s: -s["holdout"]["n"])
    hold["ticker_group"] = hold["symbol"].map(_ticker_group)
    from .playbook import regime_of
    hold["regime"] = [regime_of(v, r, bb) for v, r, bb in zip(hold["context/VIX level"], hold["regime_1h"], hold["volatility/Bollinger width percentile 15m"])]
    system = _ev(hold, a, b)
    tpm = system.get("trades_per_month") or 0
    mc = m.monte_carlo(hold["net_r"].to_numpy(float), 0.5, int(round(12 * tpm)) or None)
    clean = {"meta_model_filter": _meta_filter(dev, hold, a, b), "playbook": _playbook(dev.copy(), hold.copy(), a, b),
             "noise_boundary_momentum": _noise_boundary(pd.Timestamp(led["start"]), "2026-11-20")}
    seen = {"exits_picked_on_development": _exits(dev, hold, a, b, log)}
    passes = []
    for name, r in (("meta_model_filter", clean["meta_model_filter"]["taken"]), ("playbook", clean["playbook"]["result"]),
                    ("noise_boundary_momentum", clean["noise_boundary_momentum"])):
        if r.get("meets"):
            passes.append(name)
    out = {"generated": str(pd.Timestamp.now(tz="UTC"))[:16], "run_id": run_id, "release": led["release"], "holdout": {"from": a, "to": b, "n": int(len(hold))},
           "rules": "validation/phase6.json", "setups": setups, "system": system, "monte_carlo_12m": mc,
           "by_regime": _group(hold, "regime", a, b), "by_hour": _group(hold, "hour_et", a, b), "by_ticker_group": _group(hold, "ticker_group", a, b),
           "clean": clean, "already_seen": seen, "passes": passes,
           "before_after": {"before_run": (_before().get("run_id")), "after_run": run_id}}
    out["verdict"] = verdict(out)
    led["uses"].append({"date": str(pd.Timestamp.now(tz="UTC"))[:16], "release": led["release"], "run_id": run_id, "what": "Phase 6 final validation",
                        "forced": bool(force and mine)})
    LEDGER.write_text(json.dumps(led, indent=1))
    SITE.write_text(json.dumps(out, indent=1, default=str))
    DOC.write_text(markdown(out))
    for x in out["verdict"]:
        log(x)
    return out


def _r(e: dict) -> str:
    if not e or not e.get("n"):
        return "no trades"
    ci = e.get("ci95") or [None, None]
    return f"{e['expectancy_r']:+.3f}R over {e['n']} (95% interval {ci[0]} to {ci[1]})"


def verdict(o: dict) -> list:
    s, mc = o["system"], o["monte_carlo_12m"]
    c = o["clean"]
    pos = [x for x in o["setups"] if x["holdout"].get("n", 0) >= 30 and (x["holdout"].get("ci95") or [None])[0] is not None and x["holdout"]["ci95"][0] > 0]
    L = [f"Holdout {o['holdout']['from']} to {o['holdout']['to']}, read once for {o['release']}.",
         f"Whole engine on the holdout: {_r(s)}, {s.get('r_per_month', 0):+.2f}R a month ({s.get('pct_per_month_at_risk', 0):+.2f}% a month at 0.5% risk); "
         f"12-month Monte Carlo max drawdown at 0.5% risk: median {mc.get('max_drawdown_pct', {}).get('p50')}%, 95th percentile {mc.get('max_drawdown_pct', {}).get('p95')}%.",
         f"Clean items: meta-model filter {_r(c['meta_model_filter']['taken'])} vs all {_r(c['meta_model_filter']['all'])}; "
         f"playbook ({len(c['playbook']['cells'])} cells chosen on development) {_r(c['playbook']['result'])}; "
         f"noise_boundary_momentum on QQQ {_r(c['noise_boundary_momentum'])}.",
         f"Exits picked on development ({o['already_seen']['exits_picked_on_development']['rule']}): {_r(o['already_seen']['exits_picked_on_development']['holdout'])} "
         f"vs current exits {_r(o['already_seen']['exits_picked_on_development']['holdout_current_exits'])} (this period was seen in Phase 2)."]
    L.append("Setups with a holdout interval above zero (30+ trades): " + ("; ".join(f"{x['setup']} {_r(x['holdout'])}" for x in pos) if pos else "none") + ".")
    L.append(("Passed (proposals only, nothing live): " + ", ".join(o["passes"])) if o["passes"] else
             "Nothing passes. Verdict: no setup is +R after costs out of sample; the answer stays no trade. The forward tests continue.")
    return L


def markdown(o: dict) -> str:
    L = ["# Final validation (Phase 6)", "", f"Generated {o['generated']} UTC. Rules: `{o['rules']}` (written before the holdout was read). Run `{o['run_id']}`.", "",
         "## Verdict", ""] + [f"- {x}" for x in o["verdict"]] + ["", "## Per setup: before (Phase 1) vs development vs holdout", "",
         "| Setup | Before (Phase 1, all periods) | Development | Holdout | Meets objective | Label |", "|---|---|---|---|---|---|"]
    for x in o["setups"]:
        bf = "–" if x["before_r"] is None else f"{x['before_r']:+.3f}R ({x['before_n']})"
        dv = "–" if x["dev_r"] is None else f"{x['dev_r']:+.3f}R ({x['dev_n']})"
        L.append(f"| {x['setup']} | {bf} | {dv} | {_r(x['holdout'])} | {'yes' if x['holdout'].get('meets') else 'no'} | {x['label']} |")
    for title, key_ in (("By regime", "by_regime"), ("By hour (ET)", "by_hour"), ("By ticker group", "by_ticker_group")):
        L += ["", f"## {title} (holdout)", "", "| Group | Trades | Avg R | 95% interval |", "|---|---|---|---|"]
        L += [f"| {g['key']} | {g['n']} | {g['expectancy_r']:+.3f} | {g['ci95'][0]} to {g['ci95'][1]} |" if g["expectancy_r"] is not None else f"| {g['key']} | {g['n']} | – | – |" for g in o[key_]]
    L += ["", "Before = the Phase 1 run as published (commit 225423d), which still had the overnight-hold bug fixed in Phase 2 and covered the whole period.", ""]
    return "\n".join(L)

"""Grade every call the engine would have made: `python -m quantscreen.edge run --universe nasdaq100 --mode trade`.

Writes reports/<run_id>/calls.csv.gz (every Decision Card, WAIT and AVOID included), trades.csv, random.csv and
summary.json; backtests/edge/latest.json (the Edge Report page; committed so the website has it) and config/edge.json
(what the live engine reads to decide whether a setup has a proven edge).
"""
from __future__ import annotations

import json
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd

from . import data as ed
from . import metrics as m

ROOT = Path(__file__).resolve().parents[2]
REPORTS = ROOT / "reports"
SITE = ROOT / "backtests" / "edge" / "latest.json"
EDGE = ROOT / "config" / "edge.json"


def _events() -> list:
    try:
        from ..altdata.store import AltStore
        ev = AltStore().load("events")
        return ev.to_dict("records") if len(ev) else []
    except Exception:
        return []


def _one(args) -> dict:
    sym, start, end = args
    from .replay import replay_symbol
    try:
        bars, ctx = ed.load(sym), ed.load_ctx(sym)
        if len(bars["15m"]) < 200:
            return {"symbol": sym, "cards": [], "trades": [], "random": [], "error": f"only {len(bars['15m'])} 15m bars"}
        out = replay_symbol(sym, bars, ctx, _events(), start, end)
        out["provider_15m"] = bars["provider_15m"]
        out["first_bar"], out["last_bar"] = str(bars["15m"].index[0]), str(bars["15m"].index[-1])
        return out
    except Exception as e:
        return {"symbol": sym, "cards": [], "trades": [], "random": [], "error": f"{type(e).__name__}: {e}"[:200]}


def _qqq_windows(trades: pd.DataFrame) -> dict:
    """Always-long QQQ over the same windows as the trades (baseline b), in % per trade, vs the trades' own % result."""
    try:
        q = ed.load("QQQ")["15m"]["Close"]
    except Exception:
        return {}
    rets, own = [], []
    for _, t in trades.iterrows():
        a, b = pd.Timestamp(t["fill_utc"]), pd.Timestamp(t["exit_utc"])
        qa, qb = q[q.index >= a], q[q.index <= b]
        if len(qa) and len(qb):
            rets.append(100 * (float(qb.iloc[-1]) / float(qa.iloc[0]) - 1))
            own.append(100 * t["net_r"] * t["risk_points"] / t["fill"])
    return {"n": len(rets), "qqq_long_avg_pct": round(float(np.mean(rets)), 4) if rets else None,
            "trades_avg_pct": round(float(np.mean(own)), 4) if own else None}


def summarise(cards: pd.DataFrame, trades: pd.DataFrame, rnd: pd.DataFrame, run: dict) -> dict:
    s = {"run": run, "overall": m.stats(trades["net_r"], trades.get("hold_bars")) if len(trades) else {"n": 0}}
    if len(trades):
        s["overall"]["gross_expectancy_r"] = round(float(trades["gross_r"].mean()), 3)
        s["overall"]["ci95"] = m.bootstrap_ci(trades)
        trades = trades.assign(setup_key=trades["setup_id"] + np.where(trades["counter_trend"], " (counter-trend)", ""),
                               vix_move=trades["vix"].map({1.0: "VIX falling", -1.0: "VIX rising", 0.0: "VIX flat"}).fillna("VIX n/a"),
                               qqq=trades["qqq_trend"].map({1.0: "QQQ up", -1.0: "QQQ down"}).fillna("QQQ n/a"))
        s["leaderboard"] = []
        for k, g in trades.groupby("setup_key"):
            lo, hi = m.bootstrap_ci(g)
            s["leaderboard"].append({"setup": k, **m.stats(g["net_r"], g["hold_bars"]), "ci95": [lo, hi]})
        s["leaderboard"].sort(key=lambda x: -(x.get("expectancy_r") or -9))
        s["by"] = {b: m.table(trades, c) for b, c in (("side", "side"), ("regime_1h", "regime_1h"), ("hour_et", "hour_et"), ("weekday", "dow"),
                                                    ("ticker", "symbol"), ("conviction", "conviction"), ("vix", "vix_move"), ("qqq", "qqq"))}
        s["heatmaps"] = {"setup_x_hour": m.heatmap(trades, "setup_key", "hour_et"), "setup_x_regime": m.heatmap(trades, "setup_key", "regime_1h")}
        s["calibration"] = m.calibration(trades)
        s["excursions"] = m.excursions(trades)
        s["folds"] = m.folds(trades)
        s["monte_carlo"] = m.monte_carlo(trades.sort_values("fill_utc")["net_r"], 0.5, n_trades=min(250, len(trades)))
        s["equity"] = [{"t": str(t)[:16], "r": round(float(x), 2)} for t, x in
                       zip(trades.sort_values("fill_utc")["fill_utc"], trades.sort_values("fill_utc")["net_r"].cumsum())]
        s["r_hist"] = np.histogram(trades["net_r"].clip(-2, 4), bins=np.arange(-2, 4.25, 0.25))[0].tolist()
        worst = [x for b in ("hour_et", "regime_1h", "vix", "ticker") for x in s["by"][b] if x["n"] >= 20]
        s["worst_conditions"] = sorted(worst, key=lambda x: x["expectancy_r"])[:6]
    s["baselines"] = {"random_entries": {**m.stats(rnd["net_r"]), "ci95": m.bootstrap_ci(rnd)} if len(rnd) else {"n": 0},
                      "qqq_long_same_windows": _qqq_windows(trades) if len(trades) else {}}
    s["directional"] = m.directional(cards) if len(cards) else {}
    s["calls"] = {"total": int(len(cards)), "by_action": cards["action"].value_counts().to_dict() if len(cards) else {},
                  "top_wait_reasons": (cards.loc[cards["action"] == "WAIT", "wait"].str.split("; ").explode().str.replace(r"[\d.,:]+", "#", regex=True)
                                       .value_counts().head(8).to_dict() if len(cards) else {})}
    s["summary"] = plain(s)
    return s


def plain(s: dict) -> list:
    o = s["overall"]
    if not o.get("n"):
        return ["No trades: the engine's hard rules let no setup through in this period."]
    lines = [f"{o['n']} trades from {s['run']['start'] or 'the start of the data'} to {s['run']['end'] or 'now'}, {o['win_rate']:.0%} won, "
             f"{o['expectancy_r']:+.3f}R a trade after costs (gross {o['gross_expectancy_r']:+.3f}R; 95% interval {o['ci95'][0]} to {o['ci95'][1]})."]
    rb = s["baselines"]["random_entries"]
    if rb.get("n"):
        lines.append(f"Random entries with the same stops and targets: {rb['expectancy_r']:+.3f}R over {rb['n']}.")
    for x in s["leaderboard"]:
        verdict = ("a real edge" if x["n"] >= m.MIN_TRADES and (x["ci95"][0] or -1) > 0 else
                   "no edge (loses after costs)" if x["expectancy_r"] <= 0 else
                   "too few trades to judge" if x["n"] < m.MIN_TRADES else "positive but not significant")
        lines.append(f"{x['setup']}: {x['expectancy_r']:+.3f}R over {x['n']} trades: {verdict}.")
    for w in s.get("worst_conditions", [])[:3]:
        lines.append(f"Worst condition: {w['key']}: {w['expectancy_r']:+.3f}R over {w['n']}.")
    return lines


def run(universe: str = "nasdaq100", mode: str = "trade", start: str | None = None, end: str | None = None, workers: int = 6,
        update: bool = True, write_edge: bool = True, log=print) -> dict:
    if mode != "trade":
        raise SystemExit("Only trade mode is replayed: invest-mode fundamentals aren't point-in-time in the free data.")
    syms = ed.UNIVERSES[universe]
    t0 = time.time()
    if update:
        log(f"updating {len(syms)} markets...")
        ed.update(syms, log)
    s, e = (pd.Timestamp(start, tz="UTC") if start else None), (pd.Timestamp(end, tz="UTC") if end and end != "today" else None)
    with ProcessPoolExecutor(workers) as ex:
        res = list(ex.map(_one, [(x, s, e) for x in syms]))
    run_id = pd.Timestamp.now(tz="UTC").strftime("%Y%m%d-%H%M")
    from ..engine.decision import load_params
    p = load_params()
    cards = pd.DataFrame([c for r in res for c in r["cards"]])
    trades = pd.DataFrame([t for r in res for t in r["trades"]])
    rnd = pd.DataFrame([t for r in res for t in r["random"]])
    info = {"run_id": run_id, "universe": universe, "mode": mode, "start": start, "end": end, "engine_version": p.get("version"),
            "params_date": str(p.get("date")), "seconds": round(time.time() - t0),
            "data": {r["symbol"]: {"provider_15m": r.get("provider_15m"), "from": r.get("first_bar"), "to": r.get("last_bar"), "error": r.get("error")} for r in res},
            "survivorship": ed.SURVIVORSHIP,
            "out_of_sample": "Engine parameters were fixed (engine_params.yaml version above) before this data was replayed; nothing was fitted to it, "
                             "so every trade is out-of-sample for those parameters. Costs: data/costs.csv, mostly unconfirmed estimates."}
    summ = summarise(cards, trades, rnd, info)
    out = REPORTS / run_id
    out.mkdir(parents=True, exist_ok=True)
    cards.to_csv(out / "calls.csv.gz", index=False)
    trades.to_csv(out / "trades.csv", index=False)
    rnd.to_csv(out / "random.csv", index=False)
    (out / "summary.json").write_text(json.dumps(summ, indent=1, default=str))
    SITE.parent.mkdir(parents=True, exist_ok=True)
    SITE.write_text(json.dumps(summ, default=str))
    if write_edge:
        EDGE.write_text(json.dumps({"run_id": run_id, "engine_version": p.get("version"), "setups": m.edge_table(trades, run_id),
                                    "note": "Out-of-sample replay results per setup. Live results are merged in by the tracker (Phase 4)."}, indent=1))
    log(f"run {run_id}: {len(cards)} cards, {len(trades)} trades, {round(time.time() - t0)}s")
    for line in summ["summary"]:
        log(line)
    return summ

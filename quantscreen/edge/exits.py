"""Phase 2 (v2 upgrade): exits, measured from the trades' own excursions and tested walk-forward.

`python -m quantscreen.edge exits [--run RUN_ID]` takes a saved engine run (reports/<run>/trades.csv: the entries are fixed, the
live engine's own, nothing about them is changed here) and re-plays each trade's 15m bars from its fill to its time stop under
different exit rules:

  stop      the stop distance as a multiple of the engine's stop (0.5x .. 3x), or fitted from the training folds as the 80th / 90th
            percentile of winners' adverse excursion (MAE)
  manage    base: half at target 1, stop to breakeven, rest at target 2 (what the engine does now)
            t1 / t2: everything at target 1 / target 2
            trail k: no target; once 1R in profit, the stop trails k x ATR(15m) behind the best price (set at each bar's close)
            ptrail k: half at target 1, then the rest trails k x ATR
  time      the engine's time stop (15 min before the close), or out after N bars (4, 8, or fitted: the 75th percentile of
            winners' bars to their best price on the training folds)

Same fill rules as the replay (completed bars, stop first on a bar touching both, a gap through the stop fills at the open,
stop-market slippage 0.05 x ATR, round-trip cost from data/costs.csv). R is measured against each variant's own stop distance.

Walk-forward: calendar quarters of fills. For each quarter from the fifth on, every variant is scored on all earlier quarters
(R per trade = R per month here, since the entries and so the trade count are the same), the best is picked per setup (setups
with under 50 training trades use the pooled pick) and applied to that quarter. Only those test-quarter trades count as
out-of-sample. The whole-period grid is printed too, labelled in-sample: picking its best row would be fitting.

Known limits: a tighter stop would also have cancelled a few delayed market fills, and a later exit would have blocked some later
entries on the same market (the replay takes one trade at a time); neither is modelled.
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

from . import data as ed
from . import metrics as m
from . import objective as ob
from ..engine import indicators as ind
from ..engine.decision import load_params
from ..instruments import resolve

ROOT = Path(__file__).resolve().parents[2]
REPORTS = ROOT / "reports"
SITE = ROOT / "backtests" / "edge" / "exits.json"
DOC = ROOT / "docs" / "EXITS.md"
ET = "America/New_York"

STOPS = (0.5, 0.75, 1.0, 1.5, 2.0, 3.0)
MANAGE = ("base", "t1", "t2", "trail1", "trail2", "ptrail1")
TIMES = (None, 4, 8)
FITTED = ("mae80", "mae90")
MIN_TRAIN = 50
MIN_QUARTERS = 4


# ----------------------------------------------------------------------------------------------------------- paths
def _time_stop(as_of: pd.Timestamp, symbol: str, p: dict) -> pd.Timestamp:
    a = as_of.tz_convert(ET)
    close = a.normalize() + pd.Timedelta(hours=16 if resolve(symbol).get("session") == "us" else 17)
    stop = close - pd.Timedelta(minutes=p["rules"]["close_buffer_min"])
    if stop <= a:
        stop += pd.Timedelta(days=1 if a.dayofweek < 4 else 3)
    return stop.tz_convert("UTC")


def paths(trades: pd.DataFrame, p: dict | None = None, log=print) -> list:
    """For each trade: the bars from its fill bar to the time stop (plus one bar for the exit open), the 15m ATR at the decision,
    and the fixed trade facts. Bars come from the same store the replay used."""
    p = p or load_params()
    slip_x = ob.load_objective()["fills"]["stop_slippage_atr"]
    out = []
    for sym, g in trades.groupby("symbol"):
        try:
            t15 = ed.load(sym)["15m"]
        except Exception as e:
            log(f"{sym}: {type(e).__name__}: {e}")
            continue
        a = ind.atr(t15)
        for _, t in g.iterrows():
            at, fu = pd.Timestamp(t["as_of"]), pd.Timestamp(t["fill_utc"])
            ts = _time_stop(at, sym, p)
            i0 = int(t15.index.searchsorted(fu))
            i1 = int(t15.index.searchsorted(ts)) + 1
            seg = t15.iloc[i0:i1]
            if seg.empty or seg.index[0] != fu or seg.index[0] >= ts:  # no fill at or after the time stop (fixed in the replay too)
                continue
            ia = int(t15.index.searchsorted(at)) - 1  # the last completed bar at the decision
            atr = float(a.iloc[ia]) if ia >= 0 and not np.isnan(a.iloc[ia]) else float(t["risk_points"])
            out.append({"i": int(t.name), "setup": t["setup_id"] + ("_ct" if bool(t.get("counter_trend")) else ""), "symbol": sym,
                        "side": 1 if t["side"] == "long" else -1, "fill": float(t["fill"]), "stop": float(t["stop"]), "t1": float(t["t1"]),
                        "t2": float(t["t2"]), "risk": float(t["risk_points"]), "cost_pts": float(t["cost_r"]) * float(t["risk_points"]),
                        "fin_pts": float(t.get("financing_r") or 0.0) * float(t["risk_points"]), "atr": atr, "slip": slip_x * atr,
                        "o": seg["Open"].to_numpy(float), "h": seg["High"].to_numpy(float), "l": seg["Low"].to_numpy(float),
                        "c": seg["Close"].to_numpy(float), "ts_i": int(seg.index.searchsorted(ts)),
                        "fill_utc": t["fill_utc"], "net_r_replay": float(t["net_r"])})
    return out


def excursion(x: dict) -> dict:
    """Best (MFE) and worst (MAE) price before the time stop in R of the engine's stop, ignoring every exit, and bars to the best."""
    n = min(x["ts_i"], len(x["o"]))
    if n < 1:
        return {"mfe": 0.0, "mae": 0.0, "bars_to_mfe": 0}
    s, f, r = x["side"], x["fill"], x["risk"]
    fav = ((x["h"][:n] - f) if s > 0 else (f - x["l"][:n])) / r
    adv = ((x["l"][:n] - f) if s > 0 else (f - x["h"][:n])) / r
    k = int(np.argmax(fav))
    return {"mfe": float(fav.max()), "mae": float(adv.min()), "mae_before_mfe": float(adv[:k + 1].min()), "bars_to_mfe": k + 1}


# ----------------------------------------------------------------------------------------------------------- one exit rule
def sim(x: dict, stop_k: float = 1.0, manage: str = "base", time_n: int | None = None, gross: bool = False) -> float:
    """Net R of one trade under one exit rule (R against this rule's own stop distance); gross=True leaves out the costs."""
    s, f = x["side"], x["fill"]
    risk = stop_k * x["risk"]
    stop = f - s * risk
    t1, t2, slip, A = x["t1"], x["t2"], x["slip"], x["atr"]
    o, h, l, c = x["o"], x["h"], x["l"], x["c"]
    n, ts_i = len(o), x["ts_i"]
    trail_k = {"trail1": 1.0, "trail2": 2.0, "ptrail1": 1.0}.get(manage)
    cur, rest, legs, best = stop, 1.0, 0.0, f
    done = False
    for i in range(n):
        if i > 0 and (i >= ts_i or (time_n is not None and i >= time_n)):  # time stop / time exit: out at this bar's open
            legs += rest * s * (o[i] - f)
            done = True
            break
        if (s > 0 and l[i] <= cur) or (s < 0 and h[i] >= cur):  # stop first
            px = (min(cur, o[i]) if s > 0 else max(cur, o[i])) if i > 0 else cur
            legs += rest * s * (px - s * slip - f)
            done = True
            break
        hit1 = (s > 0 and h[i] >= t1) or (s < 0 and l[i] <= t1)
        hit2 = (s > 0 and h[i] >= t2) or (s < 0 and l[i] <= t2)
        if manage == "t1" and hit1:
            legs += s * (t1 - f)
            done = True
            break
        if manage == "t2" and hit2:
            legs += s * (t2 - f)
            done = True
            break
        if manage in ("base", "ptrail1") and rest == 1.0 and hit1:
            legs += 0.5 * s * (t1 - f)
            rest, cur = 0.5, f if s * (f - cur) > 0 else cur  # stop to breakeven
        if manage == "base" and rest == 0.5 and hit2:
            legs += 0.5 * s * (t2 - f)
            done = True
            break
        if trail_k:  # set at the bar's close for the next bar: no look-ahead inside the bar
            best = max(best, h[i]) if s > 0 else min(best, l[i])
            if s * (best - f) >= x["risk"] and (manage != "ptrail1" or rest == 0.5):
                cand = best - s * trail_k * A
                cur = max(cur, cand, f) if s > 0 else min(cur, cand, f)
    if not done:
        legs += rest * s * (c[-1] - f)
    return (legs - (0.0 if gross else x["cost_pts"] + x["fin_pts"])) / risk


def variants() -> list:
    return [(k, mg, t) for k in STOPS for mg in MANAGE for t in TIMES]


def label(v) -> str:
    k, mg, t = v
    ks = k if isinstance(k, str) else f"{k:g}x"
    return f"stop {ks}, {mg}, " + ("time stop" if t is None else (t if isinstance(t, str) else f"out after {t} bars"))


# ----------------------------------------------------------------------------------------------------------- fitting on training data
def fit_stop(xs: list, q: float) -> float:
    """The q-th percentile of winners' adverse excursion (baseline winners), as a multiple of the engine's stop, with a 10% buffer."""
    w = [abs(excursion(x)["mae"]) for x in xs if x["net_r_replay"] > 0]
    if len(w) < 20:
        return 1.0
    return round(float(np.clip(1.1 * np.percentile(w, q), 0.25, 1.5)) * 20) / 20  # to 0.05, so results can be cached


def fit_time(xs: list) -> int:
    w = [excursion(x)["bars_to_mfe"] for x in xs if x["net_r_replay"] > 0]
    return int(max(2, np.percentile(w, 75))) if len(w) >= 20 else 8


def _resolve(v, train: list):
    k, mg, t = v
    if k in FITTED:
        k = fit_stop(train, 80 if k == "mae80" else 90)
    if t == "tmfe":
        t = fit_time(train)
    return k, mg, t


def _grid() -> list:
    return variants() + [(f, mg, t) for f in FITTED for mg in ("base", "t1", "t2") for t in (None, "tmfe")] + \
        [(1.0, mg, "tmfe") for mg in ("base", "t1", "t2")]


class _Cache:
    def __init__(self, xs):
        self.xs, self.d = xs, {}

    def r(self, j: int, v) -> float:
        k = (j, v)
        if k not in self.d:
            self.d[k] = sim(self.xs[j], *v)
        return self.d[k]


def walk_forward(xs: list, cache: "_Cache | None" = None) -> dict:
    df = pd.DataFrame({"j": range(len(xs)), "setup": [x["setup"] for x in xs],
                       "q": pd.to_datetime([x["fill_utc"] for x in xs], utc=True).tz_convert(None).to_period("Q")})
    quarters = sorted(df["q"].unique())
    grid = _grid()
    C = cache or _Cache(xs)
    chosen, rows = [], []
    for qi in range(MIN_QUARTERS, len(quarters)):
        tr = df[df["q"] < quarters[qi]]
        te = df[df["q"] == quarters[qi]]
        trx = [xs[j] for j in tr["j"]]
        resolved = {v: _resolve(v, trx) for v in grid}
        score = {v: np.array([C.r(j, resolved[v]) for j in tr["j"]]) for v in grid}
        pooled = max(grid, key=lambda v: score[v].mean())
        for st, g in te.groupby("setup"):
            mask = (tr["setup"] == st).to_numpy()
            pick = max(grid, key=lambda v: score[v][mask].mean()) if mask.sum() >= MIN_TRAIN else pooled
            chosen.append({"quarter": str(quarters[qi]), "setup": st, "pick": label(pick), "fitted_as": str(resolved[pick]),
                           "train_n": int(mask.sum()), "train_r": round(float(score[pick][mask].mean()), 3) if mask.sum() else None})
            for j in g["j"]:
                x = xs[j]
                rows.append({"quarter": str(quarters[qi]), "setup": st, "fill_utc": x["fill_utc"],
                             "wf": C.r(j, resolved[pick]), "pooled": C.r(j, resolved[pooled]), "base": C.r(j, (1.0, "base", None))})
    return {"rows": pd.DataFrame(rows), "chosen": chosen, "quarters": [str(q) for q in quarters]}


# ----------------------------------------------------------------------------------------------------------- report
def _ev(r: pd.Series, fill_utc: pd.Series, a, b) -> dict:
    t = pd.DataFrame({"net_r": r.to_numpy(), "fill_utc": fill_utc.to_numpy()})
    e = ob.evaluate(t, a, b)
    return {k: e.get(k) for k in ("n", "expectancy_r", "ci95", "r_per_month", "r_per_month_ci95", "trades_per_month",
                                  "drawdown_12m_p95_pct", "win_rate_reported_not_optimised", "meets", "why_not", "from", "to")}


def study(run_id: str | None = None, log=print) -> dict:
    run_id = run_id or json.loads((ROOT / "config" / "edge.json").read_text())["run_id"]
    trades = pd.read_csv(REPORTS / run_id / "trades.csv")
    xs = paths(trades, log=log)
    check = np.array([sim(x) - x["net_r_replay"] for x in xs])
    match = float((np.abs(check) < 0.02).mean())
    log(f"{len(xs)} of {len(trades)} trades re-played; baseline matches the replay within 0.02R on {match:.1%}")
    exc = pd.DataFrame([{**excursion(x), "setup": x["setup"], "win": x["net_r_replay"] > 0} for x in xs])
    desc = []
    for st, g in exc.groupby("setup"):
        w = g[g["win"]]
        desc.append({"setup": st, "n": int(len(g)), "winners": int(len(w)),
                     "winner_mae_p80": round(float(np.percentile(-w["mae"], 80)), 2) if len(w) >= 10 else None,
                     "winner_mae_p90": round(float(np.percentile(-w["mae"], 90)), 2) if len(w) >= 10 else None,
                     "mfe_p50": round(float(g["mfe"].median()), 2), "mfe_p75": round(float(g["mfe"].quantile(.75)), 2),
                     "winner_bars_to_mfe_p50": int(w["bars_to_mfe"].median()) if len(w) else None,
                     "winner_bars_to_mfe_p75": int(w["bars_to_mfe"].quantile(.75)) if len(w) else None,
                     "reach_t1_share": None})
    # in-sample grid (whole period): description only
    a, b = pd.Timestamp(min(x["fill_utc"] for x in xs)), pd.Timestamp(max(x["fill_utc"] for x in xs))
    fills = pd.Series([x["fill_utc"] for x in xs])
    grid_rows, C = [], _Cache(xs)
    for v in _grid():
        vv = _resolve(v, xs)
        r = pd.Series([C.r(j, vv) for j in range(len(xs))])
        gr = float(np.mean([sim(x, *vv, gross=True) for x in xs]))
        grid_rows.append({"rule": label(v), "fitted_as": str(vv), "n": len(r), "expectancy_r": round(float(r.mean()), 3),
                          "gross_r": round(gr, 3), "cost_r": round(gr - float(r.mean()), 3), "win_rate": round(float((r > 0).mean()), 3)})
    grid_rows.sort(key=lambda g: -g["expectancy_r"])
    wf = walk_forward(xs, C)
    R = wf["rows"]
    oa, obb = pd.Timestamp(R["fill_utc"].min()), pd.Timestamp(R["fill_utc"].max())
    res = {k: _ev(R[k], R["fill_utc"], oa, obb) for k in ("wf", "pooled", "base")}
    diff = R.assign(net_r=R["wf"] - R["base"])
    lo, hi = m.bootstrap_ci(diff[["net_r", "fill_utc"]])
    by_setup = []
    for st, g in R.groupby("setup"):
        by_setup.append({"setup": st, "n": int(len(g)), "base_r": round(float(g["base"].mean()), 3), "wf_r": round(float(g["wf"].mean()), 3),
                         "picks": sorted({c["pick"] for c in wf["chosen"] if c["setup"] == st})})
    out = {"run_id": run_id, "date": str(pd.Timestamp.now(tz="UTC"))[:16], "trades": len(xs), "baseline_match": round(match, 3),
           "period": {"from": str(a)[:10], "to": str(b)[:10]}, "excursions": desc,
           "in_sample_grid_top": grid_rows[:12], "in_sample_baseline": next(g for g in grid_rows if g["rule"] == "stop 1x, base, time stop"),
           "by_stop": [next(g for g in grid_rows if g["rule"] == f"stop {k:g}x, base, time stop") for k in STOPS],
           "walk_forward": {"test_from": str(oa)[:10], "test_to": str(obb)[:10], "quarters_tested": sorted(R["quarter"].unique().tolist()),
                            "selected": res["wf"], "pooled_pick": res["pooled"], "baseline": res["base"],
                            "gain_r_per_trade": round(float(diff["net_r"].mean()), 3), "gain_ci95": [lo, hi],
                            "by_setup": by_setup, "choices": wf["chosen"]}}
    w = out["walk_forward"]
    better = lo is not None and lo > 0
    out["verdict"] = (
        ("Walk-forward exits beat the current exits on the out-of-sample quarters (interval on the gain above zero)"
         if better else "Walk-forward exits do not reliably beat the current exits (interval on the gain includes zero or less)")
        + (" and meet the objective." if w["selected"]["meets"] else
           f", and nothing meets the objective: {w['selected']['expectancy_r']:+.3f}R a trade, {w['selected']['r_per_month']:+.2f}R a month. "
           "Exits can't rescue entries that lose to random ones; no change is proposed to the live engine."))
    out["proposal"] = None
    if better and w["selected"]["meets"]:
        out["proposal"] = "eligible: write it as an engine_params proposal and validate it on the holdout once (Phase 6)"
    SITE.write_text(json.dumps(out, indent=1, default=str))
    DOC.write_text(markdown(out))
    for line in lines(out):
        log(line)
    return out


def lines(o: dict) -> list:
    w = o["walk_forward"]
    f = lambda e: (f"{e['expectancy_r']:+.3f}R a trade over {e['n']} (95% interval {e['ci95'][0]} to {e['ci95'][1]}), "
                   f"{e['r_per_month']:+.2f}R a month, {e['win_rate_reported_not_optimised']:.0%} won")
    return [f"Run {o['run_id']}: {o['trades']} trades re-played ({o['baseline_match']:.1%} match the replay's own result).",
            f"Out-of-sample quarters {w['test_from']} to {w['test_to']} ({len(w['quarters_tested'])} quarters):",
            f"  current exits:           {f(w['baseline'])}",
            f"  walk-forward per setup:  {f(w['selected'])}",
            f"  walk-forward pooled:     {f(w['pooled_pick'])}",
            f"  gain per trade {w['gain_r_per_trade']:+.3f}R (95% interval {w['gain_ci95'][0]} to {w['gain_ci95'][1]})",
            o["verdict"]]


def markdown(o: dict) -> str:
    w = o["walk_forward"]
    t = ["# Exits (Phase 2)", "",
         f"Generated by `python -m quantscreen.edge exits` from engine run {o['run_id']} ({o['trades']} trades, fills "
         f"{o['period']['from']} to {o['period']['to']}, 54 markets; survivorship bias: today's Nasdaq-100 members). Entries are the live "
         "engine's own and unchanged; only the exit rules differ. Costs are data/costs.csv estimates (mostly unconfirmed) plus 0.05 ATR "
         "stop slippage and the one-bar retail delay already in the fills.", "", "## Verdict", "", o["verdict"], "",
         "## Walk-forward (out-of-sample)", "",
         f"Quarters {', '.join(w['quarters_tested'])}; each picked using only earlier quarters.", "",
         "| Exits | Trades | R a trade | 95% interval | R a month | Won (reported) | Meets objective |", "|---|---|---|---|---|---|---|"]
    for name, k in (("Current (half at T1, breakeven, T2, time stop)", "baseline"), ("Walk-forward pick per setup", "selected"),
                    ("Walk-forward pooled pick", "pooled_pick")):
        e = w[k]
        t.append(f"| {name} | {e['n']} | {e['expectancy_r']:+.3f} | {e['ci95'][0]} to {e['ci95'][1]} | {e['r_per_month']:+.2f} | "
                 f"{e['win_rate_reported_not_optimised']:.0%} | {'yes' if e['meets'] else 'no'} |")
    t += ["", f"Gain of the per-setup pick over the current exits: {w['gain_r_per_trade']:+.3f}R a trade (95% interval "
          f"{w['gain_ci95'][0]} to {w['gain_ci95'][1]}, resampling trading days).", "",
          "| Setup | OOS trades | Current R | Walk-forward R | Rules picked |", "|---|---|---|---|---|"]
    for s in w["by_setup"]:
        t.append(f"| {s['setup']} | {s['n']} | {s['base_r']:+.3f} | {s['wf_r']:+.3f} | {'; '.join(s['picks'])} |")
    t += ["", "## Excursions (whole period, descriptive)", "",
          "MAE / MFE in R of the engine's stop, from the fill to the time stop, ignoring exits. Winners are the replay's winners, so their "
          "MAE is capped by the stop they survived: a stop set from it is biased tight, which the walk-forward test accounts for.", "",
          "| Setup | Trades | Winners | Winners' MAE p80 | p90 | MFE p50 | p75 | Winners' bars to MFE p50 | p75 |",
          "|---|---|---|---|---|---|---|---|---|"]
    for d in o["excursions"]:
        t.append(f"| {d['setup']} | {d['n']} | {d['winners']} | {d['winner_mae_p80']} | {d['winner_mae_p90']} | {d['mfe_p50']} | "
                 f"{d['mfe_p75']} | {d['winner_bars_to_mfe_p50']} | {d['winner_bars_to_mfe_p75']} |")
    t += ["", "## Whole-period grid (in-sample: description only, do not pick from it)", "", "| Rule | R a trade after costs | Before costs | Costs | Won |", "|---|---|---|---|---|"]
    for g in o["in_sample_grid_top"] + [dict(o["in_sample_baseline"], rule="(current) " + o["in_sample_baseline"]["rule"])]:
        t.append(f"| {g['rule']} | {g['expectancy_r']:+.3f} | {g['gross_r']:+.3f} | {g['cost_r']:.3f} | {g['win_rate']:.0%} |")
    t += ["", "By stop width (current trade management and time stop): " + "; ".join(
          f"{k['rule'].split(',')[0]}: {k['expectancy_r']:+.3f}R after costs, {k['gross_r']:+.3f}R before" for k in o["by_stop"]) + ".", "",
          "Room to target (engine v2: WAIT when today's remaining ATR is less than the distance to target 1) acts on entries, so it is "
          "measured by the engine replay, not here. Not modelled: a tighter stop cancelling some delayed fills, and longer holds blocking "
          "later entries on the same market.", ""]
    return "\n".join(t)

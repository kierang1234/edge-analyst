"""Phase 4 (v2 upgrade): the two setups from published research, exactly as pre-registered in setups/intraday/*.json (commit 80c1e4e).

  eod_momentum             Gao, Han, Li & Zhou (JFE 2018): previous close -> 10:00 ET return predicts 15:30 -> 16:00 ET
  noise_boundary_momentum  Zarattini, Aziz & Barbon (2024): breakouts of the intraday noise band, on VWAP's side, VWAP trailing stop

QQQ 15m bars (Alpaca), regular session, development period only (before config/factor_holdout.json's start). Costs from
data/costs.csv (QQQ: an estimate). R against each trade's own stop. Nothing is fitted: the rules come from the papers.
`python -m quantscreen.edge papers` writes backtests/edge/papers.json.
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

from . import metrics as m
from . import objective as ob
from ..data.costs import round_trip
from ..engine import indicators as ind
from .newfactors import _daily, _store_15m, panel

ROOT = Path(__file__).resolve().parents[2]
SITE = ROOT / "backtests" / "edge" / "papers.json"
ET = "America/New_York"


def _dev_end() -> pd.Timestamp:
    led = json.loads((ROOT / "config" / "factor_holdout.json").read_text())
    return pd.Timestamp(led["start"])


def _bars(sym: str = "QQQ"):
    t15, d1 = _store_15m(sym), _daily(sym)
    p, days = panel(t15, d1)
    p = p.copy()
    p["atr15"] = ind.atr(p[["Open", "High", "Low", "Close"]]).to_numpy()
    return p, days


def _trade(side, fill, fill_t, exit_px, exit_t, risk, sym="QQQ", reason="", extra=None):
    cost = float(round_trip(sym, fill))
    gross = side * (exit_px - fill)
    return {"side": "long" if side > 0 else "short", "fill": fill, "fill_utc": fill_t.isoformat(), "exit_utc": exit_t.isoformat(),
            "risk_points": risk, "gross_r": gross / risk, "cost_r": cost / risk, "net_r": (gross - cost) / risk, "exit_reason": reason, **(extra or {})}


def eod_momentum(p: pd.DataFrame, days: pd.DataFrame, delay: int = 0, end: pd.Timestamp | None = None, slip_atr: float = 0.05) -> pd.DataFrame:
    vix = _daily("^VIX")["Close"]
    vix_hi = (vix >= vix.rolling(252, min_periods=200).quantile(0.7)).shift(1)  # previous day's VIX vs its previous year
    ov = p[p["tod"] < 600].groupby("date")["Volume"].sum()
    n = p[p["tod"] < 600].groupby("date")["tod"].size()
    ov = ov.where(n == 2)
    hv = ov >= 1.25 * ov.shift(1).rolling(14, min_periods=10).mean()
    out = []
    for date, g in p.groupby("date"):
        if end is not None and date >= end:
            break
        g = g.set_index("tod")
        if not {585, 915, 930, 945} <= set(g.index):
            continue
        r1 = g.at[585, "r1"]
        if not np.isfinite(r1) or r1 == 0:
            continue
        side = 1 if r1 > 0 else -1
        A = g.at[915, "atr15"]
        e_tod = 930 + 15 * delay
        fill = g.at[e_tod, "Open"]
        stop = fill - side * A
        slip = slip_atr * A
        exit_px, exit_t, why = None, None, "close"
        for tod in (930, 945):
            if tod < e_tod:
                continue
            h, lo, o = g.at[tod, "High"], g.at[tod, "Low"], g.at[tod, "Open"]
            if (side > 0 and lo <= stop) or (side < 0 and h >= stop):
                px = stop if tod == e_tod else (min(stop, o) if side > 0 else max(stop, o))
                exit_px, exit_t, why = px - side * slip, p.index[(p["date"] == date) & (p["tod"] == tod)][0], "stop"
                break
        if exit_px is None:
            exit_px = g.at[945, "Close"]
            exit_t = p.index[(p["date"] == date) & (p["tod"] == 945)][0]
        fill_t = p.index[(p["date"] == date) & (p["tod"] == e_tod)][0]
        out.append(_trade(side, fill, fill_t, exit_px, exit_t, A, reason=why,
                          extra={"date": str(date.date()), "r1_pct": round(100 * r1, 3), "high_volume": bool(hv.get(date, False)),
                                 "high_volatility": _true(vix_hi.get(date))}))
    return pd.DataFrame(out)


def _true(v) -> bool:
    return bool(v) if v is not None and pd.notna(v) else False


CHECKS = list(range(585, 916, 30))  # bar opens whose close is :00 / :30 from 10:00 to 15:30


def noise_boundary(p: pd.DataFrame, end: pd.Timestamp | None = None, delay: int = 1, start: pd.Timestamp | None = None,
                   sym: str = "QQQ") -> pd.DataFrame:
    out = []
    for date, g in p.groupby("date"):
        if start is not None and date < start:  # earlier sessions only warm up the noise band (sigma), no trades are made
            continue
        if end is not None and date >= end:
            break
        g = g.sort_values("tod")
        if g["tod"].iloc[0] != 570 or g["tod"].iloc[-1] != 945 or g["sigma"].isna().all():
            continue
        tods = g["tod"].to_numpy()
        idx = g.index
        o, c = g["Open"].to_numpy(float), g["Close"].to_numpy(float)
        up = (np.maximum(g["day_open"], g["prev_close"]) * (1 + g["sigma"])).to_numpy(float)
        lo = (np.minimum(g["day_open"], g["prev_close"]) * (1 - g["sigma"])).to_numpy(float)
        vw = g["vwap"].to_numpy(float)
        A = g["atr15"].to_numpy(float)
        pos, i = None, 0
        while i < len(g):
            t = tods[i]
            if pos is None and t in CHECKS and np.isfinite(up[i]) and np.isfinite(vw[i]):
                side = 1 if (c[i] > up[i] and c[i] > vw[i]) else -1 if (c[i] < lo[i] and c[i] < vw[i]) else 0
                j = i + 1 + delay
                if side and j < len(g):
                    lvl = max(up[i], vw[i]) if side > 0 else min(lo[i], vw[i])
                    risk = side * (o[j] - lvl)
                    if risk > 0.1 * A[i]:
                        pos = {"side": side, "fill": o[j], "fill_i": j, "risk": risk}
                        i = j
                        continue
            if pos is not None:
                s = pos["side"]
                last = i == len(g) - 1
                if t in CHECKS and i >= pos["fill_i"]:
                    lvl = max(up[i], vw[i]) if s > 0 else min(lo[i], vw[i])
                    if np.isfinite(lvl) and s * (c[i] - lvl) < 0 and i + 1 < len(g):
                        out.append(_trade(s, pos["fill"], idx[pos["fill_i"]], o[i + 1], idx[i + 1], pos["risk"], sym=sym, reason="trailing stop",
                                          extra={"date": str(date.date())}))
                        pos = None
                        i += 1
                        continue
                if last:
                    out.append(_trade(s, pos["fill"], idx[pos["fill_i"]], c[i], idx[i], pos["risk"], sym=sym, reason="close", extra={"date": str(date.date())}))
                    pos = None
            i += 1
    return pd.DataFrame(out)


def wide(end, start, log=print) -> dict:
    """noise_boundary_momentum on SPY and the 30 liquid Nasdaq-100 stocks (setups/intraday/noise_boundary_momentum_wide.json)."""
    from ..data.universe import NASDAQ100_LIQUID
    spy = noise_boundary(_bars("SPY")[0], end, sym="SPY")
    parts = []
    for s_ in NASDAQ100_LIQUID:
        try:
            p_, _ = _bars(s_)
            if len(p_):
                parts.append(noise_boundary(p_, end, sym=s_).assign(symbol=s_))
        except Exception as e:
            log(f"  {s_}: {type(e).__name__}: {e}"[:120])
    st = pd.concat(parts, ignore_index=True) if parts else pd.DataFrame()
    out = {"file": "setups/intraday/noise_boundary_momentum_wide.json", "H1_spy": judge(spy, start, end, 2),
           "H2_stocks_pooled": judge(st, start, end, 2), "stocks": len(parts),
           "caveat": "Stocks are today's liquid Nasdaq-100 members: survivorship bias flatters them."}
    if len(st):
        out["stocks_by_symbol"] = {k: {"n": int(len(g)), "avg_r": round(float(g["net_r"].mean()), 3)} for k, g in st.groupby("symbol")}
    return out


def forward_only(log=print) -> dict:
    """The weekly cloud job: refresh the forward-test progress in papers.json (QQQ 15m from the bar store), nothing else."""
    res = json.loads(SITE.read_text()) if SITE.exists() else {"setups": {}, "lines": []}
    p, _ = _bars("QQQ")
    res["forward"] = forward(p)
    f = res["forward"]
    res["lines"] = [x for x in res.get("lines", []) if not x.startswith("Forward test of noise_boundary")] + [
        f"Forward test of noise_boundary_momentum (validation/forward_noise_boundary.json): {f['n']} of {f['trigger']} trades since "
        f"{f['start']}; judged once at {f['trigger']}. Until then: paper only, no result quoted."]
    SITE.write_text(json.dumps(res, indent=1, default=str))
    log(res["lines"][-1])
    return f


def forward(p: pd.DataFrame) -> dict:
    """Progress of the pre-registered forward test: trade count only before the trigger (never an expectancy or a win rate)."""
    reg = json.loads((ROOT / "validation" / "forward_noise_boundary.json").read_text())
    start = pd.Timestamp(reg["forward_start"])
    tr = noise_boundary(p, None, start=start)
    n = int(len(tr))
    out = {"start": reg["forward_start"], "trigger": 100, "n": n, "last_bar": str(p.index.max())[:16]}
    if n >= 100:
        out["result"] = judge(tr.iloc[:100], reg["forward_start"], tr["exit_utc"].iloc[99][:10])
    return out


def judge(tr: pd.DataFrame, start, end, k: int = 1) -> dict:
    if tr is None or not len(tr):
        return {"n": 0}
    ev = ob.evaluate(tr, start, end)
    s = m.stats(tr["net_r"])
    r = tr.sort_values("net_r")["net_r"]
    yrs = pd.to_datetime(tr["fill_utc"], utc=True).dt.year
    by_year = {int(y): {"n": int(len(g)), "avg_r": round(float(g.mean()), 3)} for y, g in tr["net_r"].groupby(yrs)}
    from .factorlab import _days, boot
    b = boot(_days(tr["fill_utc"]), lambda i, x=tr["net_r"].to_numpy(float): float(x[i].mean()), k=k)
    return {**ev, "gross_r": round(float(tr["gross_r"].mean()), 4), "cost_r": round(float(tr["cost_r"].mean()), 4),
            "without_best_5": round(float(r.iloc[:-5].mean()), 4) if len(r) > 10 else None, "by_year": by_year,
            "ci_bonferroni": b["ci_bonf"], "profit_factor": s.get("profit_factor")}


def run(log=print) -> dict:
    end = _dev_end()
    p, days = _bars("QQQ")
    start = str(p["date"].min().date())
    res = {"generated": str(pd.Timestamp.now(tz="UTC"))[:16], "data": f"QQQ 15m (Alpaca IEX), regular session, {start} to {end.date()} (development; holdout from {end.date()} not read)",
           "setups": {}}
    e = eod_momentum(p, days, 0, end)
    e1 = eod_momentum(p, days, 1, end)
    res["setups"]["eod_momentum"] = {
        "file": "setups/intraday/eod_momentum.json",
        "variants": {"all_days": judge(e, start, end, 3), "high_volume": judge(e[e["high_volume"]], start, end, 3),
                     "high_volatility": judge(e[e["high_volatility"]], start, end, 3)},
        "sensitivity_entry_one_bar_later": judge(e1, start, end, 3)}
    nb = noise_boundary(p, end)
    res["setups"]["noise_boundary_momentum"] = {"file": "setups/intraday/noise_boundary_momentum.json", "variants": {"base": judge(nb, start, end)},
                                                "exit_reasons": nb["exit_reason"].value_counts().to_dict() if len(nb) else {}}
    res["wide"] = wide(end, start, log)
    lines = []
    for sid, v in res["setups"].items():
        for name, j in v["variants"].items():
            if not j.get("n"):
                lines.append(f"{sid} ({name}): no trades.")
                continue
            lines.append(f"{sid} ({name}): {j['n']} trades {j['from']} to {j['to']}, {j['expectancy_r']:+.3f}R a trade after costs "
                         f"(before costs {j['gross_r']:+.3f}R; 95% interval {j['ci95'][0]} to {j['ci95'][1]}), {j['r_per_month']:+.2f}R a month, "
                         f"won {j['win_rate_reported_not_optimised']:.0%} (reported); meets the objective: {'yes' if j['meets'] else 'no'}.")
    for h in ("H1_spy", "H2_stocks_pooled"):
        j = res["wide"][h]
        if j.get("n"):
            lines.append(f"noise_boundary_momentum {h}: {j['n']} trades, {j['expectancy_r']:+.3f}R a trade after costs (before costs {j['gross_r']:+.3f}R; "
                         f"95% interval {j['ci95'][0]} to {j['ci95'][1]}; without best 5 {j['without_best_5']:+.3f}R), {j['r_per_month']:+.2f}R a month; "
                         f"meets the objective: {'yes' if j['meets'] else 'no'}.")
    s1 = res["setups"]["eod_momentum"]["sensitivity_entry_one_bar_later"]
    if s1.get("n"):
        lines.append(f"eod_momentum with the entry one bar later (15:45): {s1['expectancy_r']:+.3f}R over {s1['n']}.")
    res["forward"] = forward(p)
    f = res["forward"]
    lines.append(f"Forward test of noise_boundary_momentum (validation/forward_noise_boundary.json): {f['n']} of {f['trigger']} trades since "
                 f"{f['start']}; judged once at {f['trigger']}. Until then: paper only, no result quoted.")
    lines.append("Development data, rules fixed before the run (from the papers, nothing fitted); not the holdout. Costs are estimates.")
    res["lines"] = lines
    SITE.write_text(json.dumps(res, indent=1, default=str))
    write_doc()
    for x in lines:
        log(x)
    return res


DOC = ROOT / "docs" / "NEW_FACTORS.md"


def write_doc() -> str:
    """docs/NEW_FACTORS.md from the three Phase 4 result files (factor audit, paper setups, point-in-time universe)."""
    fa = ROOT / "backtests" / "edge" / "factor_audit.json"
    pit = ROOT / "backtests" / "universe" / "pit_daily_pullback.json"
    L = ["# New factors and setups (Phase 4)", "",
         "Pre-registered before any run: `validation/phase4_factors.json`, `setups/intraday/*.json`, `validation/phase4_pit.json`.",
         "Every number below is on development data; no holdout was read.", ""]
    if fa.exists():
        a = json.loads(fa.read_text())
        new = [r for r in a["features"] if r["feature"].startswith("new/")]
        L += ["## 1. New readings, judged by the factor audit", "",
              f"Run `{a['run_id']}`: {a['development']['n']} development trades, walk-forward out-of-sample {a['development']['oos_n']} trades "
              f"{a['development']['oos_from']} to {a['development']['oos_to']}. {a['settings']['tests']} readings tested in all (Bonferroni z {a['settings']['z_bonferroni']}). "
              f"New readings: {sum(r['verdict'] == 'KEEP' for r in new)} KEEP, {sum(r['verdict'] == 'MERGE' for r in new)} MERGE, {sum(r['verdict'] == 'DROP' for r in new)} DROP.",
              "", "| Reading | Coverage | IC | Same sign | OOS lift R (95%) | Verdict | Why |", "|---|---|---|---|---|---|---|"]
        for r in sorted(new, key=lambda r: -((r.get("lift") or {}).get("est") or -9)):
            lf = r.get("lift") or {}
            c95 = lf.get("ci95") or [None, None]
            ls = "" if lf.get("est") is None else "%+.3f (%s to %s)" % (lf["est"], c95[0], c95[1])
            L.append(f"| {r['feature'][4:]} | {r['coverage']:.0%} | {r.get('ic', '')} | {r.get('ic_same_sign_share', '')} | {ls} | {r['verdict']} | {r['reason']} |")
        L += ["", "Full table, clusters and the meta-model: docs/FACTOR_AUDIT.md.", ""]
    if SITE.exists():
        pp = json.loads(SITE.read_text())
        L += ["## 2. Setups from published research (QQQ)", "", pp["data"], ""] + [f"- {x}" for x in pp["lines"]] + [""]
        nb = pp["setups"]["noise_boundary_momentum"]["variants"]["base"]
        if nb.get("n"):
            L += [f"noise_boundary_momentum by year (avg R): " + ", ".join(f"{y}: {v['avg_r']:+.3f} ({v['n']})" for y, v in nb["by_year"].items())
                  + f". Without the best 5 trades: {nb['without_best_5']:+.3f}R. Fails: " + "; ".join(nb["why_not"]) + ".", ""]
    if pit.exists():
        p = json.loads(pit.read_text())
        L += ["## 3. Survivorship: daily_pullback_uptrend on point-in-time Nasdaq-100 members", ""] + [f"- {x}" for x in p["lines"]]
        L += ["", p["caveat"], f"Membership: {p['membership']['source']['changes']}; {p['membership']['source']['current']}; fetched {p['membership']['fetched']}.", ""]
    L += ["## Not testable with the stored data", "", "- Intraday yields and dollar (no intraday history for ^TNX, DX-Y.NYB).",
          "- First-5-minute volume (15m bars only).", "- Estimate revisions (no free point-in-time source).", ""]
    DOC.write_text("\n".join(L))
    return str(DOC)

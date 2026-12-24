"""Live scanner backtest (PREREG.md). python -m research.live_scanner.backtest dev | test
dev never loads a candle from 2024 on. test runs once: it refuses if test_used.json exists. Trades: results/live_scanner/ (gitignored csv); summary: backtests/research/live_scanner_<part>.json."""
from __future__ import annotations

import json
import subprocess
import sys
import warnings
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd

warnings.filterwarnings("ignore")
from quantscreen.data.costs import cost_row  # noqa: E402
from quantscreen.data.sessions import ET, ny_close_min  # noqa: E402
from quantscreen.data.store import BarStore  # noqa: E402
from quantscreen.scanner import patterns as P  # noqa: E402
from quantscreen.scanner import setups as S  # noqa: E402
from quantscreen.scanner import simulate as M  # noqa: E402

ROOT, HERE = Path(__file__).resolve().parents[2], Path(__file__).resolve().parent
CFG = json.loads((HERE / "prereg.json").read_text())
SPLIT = pd.Timestamp(CFG["dev_end"], tz="America/New_York").tz_convert("UTC")
OUT, USED = ROOT / "results" / "live_scanner", HERE / "test_used.json"
QQQ_TO_US100 = 40.6


def cost_pct(m: str) -> tuple:
    """(round trip %, spread % alone)."""
    if m == "US100":
        last = BarStore().load("QQQ", "1d", "yahoo")
        px = float(last["Close"].iloc[-1]) if len(last) else float(BarStore().load("QQQ", "15m", "alpaca")["Close"].iloc[-1])
        spread = float(cost_row("US100")["spread"]) / (px * QQQ_TO_US100) * 100
        return spread + 0.01, spread
    c = CFG["markets"][m]["cost_pct"]
    return c, c - 0.01


def news_times(days) -> np.ndarray:
    """FOMC 14:00 and ISM 10:00 (first and third session of each month) New York."""
    out = [pd.Timestamp(f"{d} 14:00", tz=ET) for d in pd.read_csv(ROOT / "research/lab/fomc_dates.csv")["decision_date"]]
    s = pd.Series(sorted(days))
    for _, g in s.groupby([pd.to_datetime(s).dt.year, pd.to_datetime(s).dt.month]):
        out += [pd.Timestamp(f"{g.iloc[k]} 10:00", tz=ET) for k in (0, 2) if k < len(g)]
    return np.sort(pd.DatetimeIndex([x.tz_convert("UTC") for x in out]).as_unit("ns").asi8)


def market(args) -> pd.DataFrame:
    m, part = args
    c, st, rules = CFG["markets"][m], BarStore(), P.load_rules()
    end = SPLIT if part == "dev" else None
    d15, q15 = (P.regular(st.load(x, "15m", "alpaca", None, end)) for x in (c["symbol"], c["partner"]))
    m1 = st.load(c["symbol"], "1m", "alpaca", None if part == "dev" else SPLIT, end)
    m1 = m1[P.label_sessions(m1.index, "1m") == "regular"]
    if part == "dev":
        assert max(d15.index[-1], q15.index[-1], m1.index[-1]) < SPLIT
    d15 = d15[d15.index < m1.index[-1]]
    mins, (rt, spread) = M.Minutes.of(m1), cost_pct(m)
    news = news_times({x for x in d15.index.tz_convert(ET).date})
    rows = []
    for s in S.scan(d15, q15, rules, CFG, rt):
        if part == "test" and s.known < SPLIT or s.known > m1.index[-1]:
            continue
        x = M.run(mins, s, CFG, rt, c["long_yr"], c["short_yr"], news, spread)
        rows.append({"market": m, "type": c["type"], "strategy": s.strategy, "tf": s.tf, "side": s.side, "known": s.known, "entry": s.entry, "stop": s.stop,
                     "target": s.target, "plan_r": s.r_after_cost, "zone": s.zone, "trend": s.trend, "cats": len(s.categories), "categories": "|".join(s.categories),
                     "anchor": s.anchor, **x})
    return pd.DataFrame(rows)


def select(t: pd.DataFrame, flt: str) -> pd.DataFrame:
    """The filter's trades with one open at a time per market, strategy, timeframe and side."""
    t = t[t["status"] == "traded"]
    t = t[{"all": t["cats"] > 0, "trend": t["trend"] == 1, "3plus": t["cats"] >= 3, "4plus": t["cats"] >= 4}[flt]].sort_values("entry_time")
    keep, busy = [], {}
    for i, k, a, b in zip(t.index, zip(t["market"], t["strategy"], t["tf"], t["side"]), t["alert"], t["exit_time"]):
        if k not in busy or a >= busy[k]:
            keep.append(i)
            busy[k] = b
    return t.loc[keep]


def interval(t: pd.DataFrame, level: float, n: int = 20000) -> list:
    g = t.groupby(t["alert"].dt.tz_convert(ET).dt.date)["r"].agg(["sum", "count"]).to_numpy(float)
    if len(g) < 10:
        return [None, None]
    rng, out = np.random.default_rng(24), []
    for _ in range(20):
        w = rng.integers(0, len(g), (n // 20, len(g)))
        out.append(g[w, 0].sum(1) / g[w, 1].sum(1))
    return [round(float(x), 3) for x in np.quantile(np.concatenate(out), [(1 - level) / 2, (1 + level) / 2])]


def stats(t: pd.DataFrame, bounds: bool = True) -> dict:
    if not len(t):
        return {"trades": 0}
    r = t.sort_values("exit_time")["r"]
    eq = np.r_[0, r.cumsum()]
    f = lambda x: round(float(x), 3)
    out = {"trades": len(t), "win": f((r > 0).mean()), "avg_r": f(r.mean()), "gross_r": f(t["r_gross"].mean()), "perfect_r": f(t["r_perfect"].mean()),
           "stress_r": f((t["r_gross"] - CFG["finalist"]["stress"] * t["cost_r"]).mean()), "total_r": f(r.sum()), "max_dd_r": f((np.maximum.accumulate(eq) - eq).max()),
           "years": {str(y): [len(g), f(g["r"].mean())] for y, g in t.groupby(t["alert"].dt.year)},
           "long": [int((t.side > 0).sum()), f(t[t.side > 0]["r"].mean()) if (t.side > 0).any() else None],
           "short": [int((t.side < 0).sum()), f(t[t.side < 0]["r"].mean()) if (t.side < 0).any() else None]}
    if bounds:
        out["ci95"], out["ci_strict"] = interval(t, .95), interval(t, 1 - .05 / CFG["cells_tried"], 100000)
    return out


def finalist(s: dict) -> bool:
    c = CFG["finalist"]
    return s["trades"] >= c["trades"] and s["avg_r"] > 0 and s["stress_r"] > 0 and sum(v[1] > 0 for v in s["years"].values()) >= c["years_positive"]


def cells(t: pd.DataFrame):
    for st in CFG["strategies"]:
        for tf in CFG["timeframes"]:
            for flt in CFG["filters"]:
                sub = select(t[(t.strategy == st) & (t.tf == tf)], flt)
                for pool in ("all", *CFG["markets"]):
                    yield {"strategy": st, "tf": tf, "filter": flt, "pool": pool}, sub if pool == "all" else sub[sub.market == pool]


def alerts(dev: pd.DataFrame, test: pd.DataFrame) -> tuple:
    """The alert rules replayed day by day over the test years."""
    tag = lambda t: t.assign(sess=np.where(t["alert"].dt.tz_convert(ET).dt.hour < 12, "am", "pm"), day=t["alert"].dt.tz_convert(ET).dt.date)
    parent, group = ["strategy", "type", "tf"], ["strategy", "type", "tf", "trend", "sess"]
    a, b = tag(select(dev, "all")), tag(select(test, "all"))
    both = pd.concat([a, b])
    sent, why, today = [], {}, {}
    for i, x in b.sort_values("alert").iterrows():
        past = both[both["exit_time"] < pd.Timestamp(x["day"], tz=ET).tz_convert("UTC")]
        g = past[(past[group] == x[group]).all(axis=1)]
        q = past[(past[parent] == x[parent]).all(axis=1)]
        unseen = g[g["known"] >= SPLIT]
        if any(len(z) >= 100 and z["r"].mean() < 0 for z in (g, q)):
            k = "blocked: 100+ past examples, negative"
        elif len(unseen) >= 100 and unseen["r"].mean() > 0:
            k = "A"
        elif x["cats"] >= 3:
            k = "B"
        else:
            k = "neither rule met"
        if k in "AB" and today.get(x["day"], 0) >= CFG["alerts_a_day"]:
            k = "over five that day"
        if k in "AB":
            today[x["day"]] = today.get(x["day"], 0) + 1
            sent.append(i)
        why[k] = why.get(k, 0) + 1
    return b.loc[sent], why


def main(part: str) -> None:
    if part == "test":
        if USED.exists():
            sys.exit("The one test has been used: " + USED.read_text())
        dirty = subprocess.run(["git", "status", "--porcelain", "quantscreen/scanner", "research/live_scanner", "config/scanner.yaml"], cwd=ROOT, capture_output=True, text=True).stdout
        if dirty.strip():
            sys.exit("Commit the code first:\n" + dirty)
        USED.write_text(json.dumps({"id": CFG["id"], "run": pd.Timestamp.now(tz="UTC").isoformat()}))
    OUT.mkdir(parents=True, exist_ok=True)
    with ProcessPoolExecutor(3) as ex:
        t = pd.concat(ex.map(market, [(m, part) for m in CFG["markets"]]), ignore_index=True)
    t.to_pickle(OUT / f"{part}.pkl")
    res = {"id": CFG["id"], "part": part, "first": str(t.known.min()), "last": str(t.known.max()), "cost_pct": {m: round(cost_pct(m)[0], 4) for m in CFG["markets"]},
           "setups": {f"{k[0]} {k[1]}": v for k, v in t.groupby(["strategy", "tf"])["status"].value_counts().unstack(fill_value=0).to_dict("index").items()}, "cells": []}
    fin = {tuple(x) for x in json.loads((ROOT / "backtests/research/live_scanner_dev.json").read_text())["finalists"]} if part == "test" else set()
    for key, sub in cells(t):
        if part == "test" and key["filter"] != "all" and tuple(key.values()) not in fin:
            continue
        res["cells"].append({**key, **stats(sub, part == "test" or key["filter"] == "all" or len(sub) >= 100)})
    if part == "dev":
        res["finalists"] = [[c[k] for k in ("strategy", "tf", "filter", "pool")] for c in res["cells"] if c["trades"] and finalist(c)]
    else:
        sent, why = alerts(pd.read_pickle(OUT / "dev.pkl"), t)
        res["alerts"] = {"decisions": why, "sent": stats(sent)}
        for c in res["cells"]:
            if (c["strategy"], c["tf"], c["filter"], c["pool"]) in fin:
                c["passes"] = bool(c["trades"] >= CFG["pass_trades"] and c["ci_strict"][0] is not None and c["ci_strict"][0] > 0)
    (ROOT / f"backtests/research/live_scanner_{part}.json").write_text(json.dumps(res, indent=1, default=str))
    show(res)


def show(res):
    print(res["part"], res["first"][:10], res["last"][:10], res["cost_pct"])
    for k, v in res["setups"].items():
        print("  setups", k, v)
    for c in res["cells"]:
        if c["trades"]:
            print(f"{c['strategy']:11}{c['tf']:4}{c['filter']:6}{c['pool']:6}{c['trades']:5} win {c['win']:.0%} avg {c['avg_r']:+.3f} gross {c['gross_r']:+.3f} "
                  f"perfect {c['perfect_r']:+.3f} ci {c.get('ci95')} dd {c['max_dd_r']:.0f} +yrs {sum(v[1] > 0 for v in c['years'].values())}/{len(c['years'])}{' PASS' if c.get('passes') else ''}")
    print("finalists", res.get("finalists"), "| alerts", res.get("alerts"))


if __name__ == "__main__":
    main(sys.argv[1])

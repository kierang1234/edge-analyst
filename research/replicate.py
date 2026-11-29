"""research/replicate_positive.json: every positive strategy, frozen, on data it has never seen. One look.
python -m research.replicate -> research/results/2026-11-29/REPLICATION.md, backtests/research/replication.json"""
from __future__ import annotations

import importlib
import json
import warnings
from pathlib import Path

import numpy as np
import pandas as pd

warnings.filterwarnings("ignore")

from research.harness import data as D  # noqa: E402
from research.harness import protocol as P  # noqa: E402
from research.harness import sim as S  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
PRE = json.loads((ROOT / "research" / "replicate_positive.json").read_text())
FROZEN = {"E20": ("e20_dip_buy", "rsi2_10_2.5_pdh"), "E22": ("e22_weekly_pullback", "rsi3_extreme5_long"),
          "E24": ("e24_turn_of_month", "second_last_day3"), "E21a": ("e21a_trend_short", "mom252_week5")}
US_EARLY = {"^GSPC": "1950-01-01", "^IXIC": "1971-01-01", "^NDX": "1985-01-01", "^RUT": "1987-01-01"}
INTL = ["^GDAXI", "^FTSE", "^N225", "^STOXX50E", "^FCHI", "^AXJO", "^HSI", "^GSPTSE", "^AEX", "^IBEX", "^SSMI", "^KS11", "^BVSP", "^MXX", "^NSEI"]


def window(t, a, b):
    if t.empty:
        return t
    st = pd.to_datetime(t["signal_time"], utc=True)
    return t[(st >= pd.Timestamp(a, tz="UTC")) & (st < pd.Timestamp(b, tz="UTC"))]


def daily_strategy(sid, sym, keep_open=False):
    mod_name, var = FROZEN[sid]
    mod = importlib.import_module(f"research.strategies.{mod_name}")
    v = next(x for x in mod.grid() if x["id"] == var)
    df = D.daily(sym)
    if df.empty or len(df) < 300:
        return pd.DataFrame()
    orders = []
    for sg in mod.signals(df, v, sym):
        st = mod.stops_targets(df, dict(sg), v)
        ex = mod.exits(df, dict(sg), v) if st else None
        if st and ex:
            o = {**sg, **st, **ex}
            for k in ("_x", "_d", "_l", "_s"):
                o.pop(k, None)
            orders.append(o)
    t = pd.DataFrame(S.run(df, orders, sym, atr_col="atr"))
    if t.empty:
        return t
    if not keep_open:
        t = t[t["exit_reason"] != "end_of_data"]
    t = S.add_costs(t)
    return S.add_costs(t, 1.5, 1.5, "net_r_stress").assign(strategy=sid, market=sym)


def trend(sym, keep_open=False):
    """The monthly trend rule on an index (5 ATR stop, out at the open after the first failing month-end)."""
    df = D.daily(sym)
    if df.empty or len(df) < 300:
        return pd.DataFrame()
    c = df["Close"]
    ok = ((c > c.rolling(210).mean()) & (c > c.shift(252))).to_numpy()
    me = np.r_[df.index.to_period("M")[1:] != df.index.to_period("M")[:-1], False]
    a = df["atr"].to_numpy(float)
    orders, i, n = [], 0, len(df)
    ends = np.flatnonzero(me)
    k = 0
    while k < len(ends):
        i = ends[k]
        if ok[i] and np.isfinite(a[i]):
            out = next((e for e in ends[k + 1:] if not ok[e]), None)
            if out is None or out + 1 >= n:
                if keep_open and i + 1 < n:  # still in: open position (marked at the last close)
                    orders.append({"i": int(i), "side": 1, "stop_dist": 5 * a[i], "targets": []})
                break
            orders.append({"i": int(i), "side": 1, "stop_dist": 5 * a[i], "targets": [], "exit_open_at": int(out + 1)})
            k = int(np.searchsorted(ends, out))
        k += 1
    t = pd.DataFrame(S.run(df, orders, sym, atr_col="atr"))
    if t.empty:
        return t
    if not keep_open:
        t = t[t["exit_reason"] != "end_of_data"]
    t = S.add_costs(t)
    t = S.add_costs(t, 1.5, 1.5, "net_r_stress")
    t["net_r_shares"] = t["gross_r"] - np.array([S.C.spread_price(s, f) for s, f in zip(t["symbol"], t["fill"])]) / t["risk"]
    return t.assign(strategy="TREND", market=sym)


def ensemble(parts):
    t = pd.concat([p for p in parts if len(p)], ignore_index=True) if any(len(p) for p in parts) else pd.DataFrame()
    if t.empty:
        return t
    t["d"] = pd.to_datetime(t["signal_time"], utc=True).dt.normalize()
    keep = []
    for (m, sd), g in t.groupby(["market", "side"]):
        d = g["d"].dt.tz_localize(None).values.astype("datetime64[D]")
        strat = g["strategy"].to_numpy()
        order = np.argsort(d)
        d, strat, rows = d[order], strat[order], g.iloc[order]
        for k in range(len(d)):
            lo, hi = np.searchsorted(d, d[k] - 4), np.searchsorted(d, d[k] + 4, side="right")
            near = [j for j in range(lo, hi) if strat[j] != strat[k] and abs(np.busday_count(min(d[j], d[k]), max(d[j], d[k]))) <= 1]
            if near:
                keep.append(rows.iloc[k])
    if not keep:
        return pd.DataFrame()
    return pd.DataFrame(keep).sort_values("signal_time").drop_duplicates(["market", "d"]).drop(columns=["d"]).assign(strategy="E34")


def intraday():
    import research.rulebook.ctx as X
    from research.rulebook import core as K
    from research.rulebook.run import contexts, simulate
    X.START = pd.Timestamp("2016-01-01", tz="UTC")
    out = []
    cxs = {}
    for s in ("QQQ", "SPY", "DIA", "IWM"):
        cx = {"5m": X.Ctx(s, "5m")}
        cx["5m"].df["atr_bar"] = cx["5m"].a
        cxs[s] = cx
    for s in ("QQQ", "SPY"):
        cxs[s]["partner"] = cxs["SPY" if s == "QQQ" else "QQQ"]["5m"]
    for s, cx in cxs.items():
        for sid, fn in (("U17", K.u17), ("H1", K.h1)):
            if sid == "H1" and s not in ("QQQ", "SPY"):
                continue
            t = simulate(cx, fn(cx, {"exit": "r2"}), s)
            if len(t):
                ds = "intraday_early" if s in ("QQQ", "SPY") else "intraday_new_markets"
                t = window(t, "2016-01-01", "2020-01-01") if ds == "intraday_early" else t
                out.append(t.assign(strategy=sid, market=s, dataset=ds))
    return out


def verdict(t, col="net_r"):
    r = t[col].to_numpy(float)
    days = pd.to_datetime(t["signal_time"], utc=True).dt.date.to_numpy()
    lo, hi = P.day_ci(r, days)
    by = t.groupby("market")[col].agg(["size", "mean"])
    big = by[by["size"] >= 30]
    pos_share = float((big["mean"] > 0).mean()) if len(big) else None
    v = "fails" if r.mean() <= 0 else ("replicates" if lo is not None and lo > 0 and (pos_share or 0) > 0.5 else "consistent")
    return {"trades": int(len(r)), "win_pct": round(float((r > 0).mean() * 100), 1), "avg_r": round(float(r.mean()), 4),
            "avg_r_stress": round(float(t["net_r_stress"].mean()), 4) if "net_r_stress" in t else None,
            "ci95": [None if lo is None else round(lo, 4), None if hi is None else round(hi, 4)], "markets_positive": pos_share,
            "from": str(pd.to_datetime(t["signal_time"]).min().date()), "to": str(pd.to_datetime(t["signal_time"]).max().date()),
            "max_losing_run": P.max_losing_run(r), "by_market": {m: {"trades": int(x["size"]), "avg_r": round(float(x["mean"]), 4)} for m, x in by.iterrows()},
            "verdict": v}


def main():
    rows = []
    for ds, syms in (("us_early", US_EARLY), ("international", {s: "1900-01-01" for s in INTL})):
        for sym, start in syms.items():
            end = "1993-01-01" if ds == "us_early" else "2100-01-01"
            parts = []
            for sid in FROZEN:
                t = window(daily_strategy(sid, sym), start, end)
                if len(t):
                    rows.append(t.assign(dataset=ds))
                    if sid in ("E20", "E22", "E24"):
                        parts.append(t)
            e = ensemble(parts)
            if len(e):
                rows.append(e.assign(dataset=ds))
            t = window(trend(sym), start, end)
            if len(t):
                rows.append(t.assign(dataset=ds))
            print(ds, sym, "done", flush=True)
    rows += intraday()
    allt = pd.concat(rows, ignore_index=True)
    res = {}
    for (sid, ds), g in allt.groupby(["strategy", "dataset"]):
        res.setdefault(sid, {})[ds] = verdict(g)
        if sid == "TREND":
            res[sid][ds + " (as shares, no financing)"] = verdict(g.assign(net_r=g["net_r_shares"]), "net_r")
    out = ROOT / "research" / "results" / "2026-11-29"
    allt.drop(columns=[c for c in allt.columns if c.endswith("_i") or c == "meta"], errors="ignore").to_csv(out / "replication_trades.csv.gz", index=False)
    (ROOT / "backtests" / "research" / "replication.json").write_text(json.dumps({"built": str(pd.Timestamp.now(tz="UTC"))[:16],
                                                                                  "prereg": "research/replicate_positive.json", "results": res}, indent=1, default=str))
    L = ["# Replication: every positive strategy on data it has never seen (one look)", "",
         "Pre-registration: `research/replicate_positive.json` (frozen rules, nothing re-picked). After Trading 212 CFD costs (index spreads as today's % "
         "of price; estimates outside DE40 / UK100 / JP225 / US500 / US100), financing every night held, stop slippage.", "",
         "| Strategy | Dataset | Trades | Won | Avg R | At 1.5x costs | 95% interval | Markets positive | Longest losing run | Verdict |",
         "|---|---|---|---|---|---|---|---|---|---|"]
    for sid, d in res.items():
        for ds, x in d.items():
            st = "–" if x["avg_r_stress"] is None else f"{x['avg_r_stress']:+.3f}"
            mp = "–" if x["markets_positive"] is None else f"{x['markets_positive']:.0%}"
            L.append(f"| {sid} | {ds} ({x['from']} to {x['to']}) | {x['trades']} | {x['win_pct']}% | {x['avg_r']:+.3f} | {st} | "
                     f"{x['ci95'][0]} to {x['ci95'][1]} | {mp} | {x['max_losing_run']} | **{x['verdict']}** |")
    L += ["", "By market: `backtests/research/replication.json`."]
    (out / "REPLICATION.md").write_text("\n".join(L) + "\n")
    print("\n".join(L))


if __name__ == "__main__":
    main()

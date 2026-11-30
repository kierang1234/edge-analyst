"""Registry amendment 7, batch 3: C1 oops reversal, C2 52-week high, C3 sector rotation, C4 index pair reversion, C5 FX trend. One look.
python -m research.batch3 -> research/results/2026-11-30-new/BATCH3.md, backtests/research/batch3.json"""
from __future__ import annotations

import json
import warnings
from pathlib import Path

import numpy as np
import pandas as pd

warnings.filterwarnings("ignore")

from research import replicate as R  # noqa: E402
from research.batch2 import finish  # noqa: E402
from research.harness import data as D  # noqa: E402
from research.harness import sim as S  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "research" / "results" / "2026-11-30-new"
US = ["SPY", "QQQ", "DIA", "IWM"]
SECTORS = ["XLB", "XLE", "XLF", "XLI", "XLK", "XLP", "XLU", "XLV", "XLY"]
FX = ["EURUSD=X", "GBPUSD=X", "USDJPY=X", "AUDUSD=X", "USDCAD=X", "USDCHF=X", "NZDUSD=X"]
PAIRS = {"US500/US30": ("^GSPC", "^DJI", "development"), "DE40/EU50": ("^GDAXI", "^STOXX50E", "unseen"), "UK100/EU50": ("^FTSE", "^STOXX50E", "unseen")}


def oops(sym):
    df = D.daily(sym)
    if df.empty:
        return pd.DataFrame()
    o, h, l, c, a, m = (df[k].to_numpy(float) for k in ("Open", "High", "Low", "Close", "atr", "sma200"))
    out = []
    for k in range(1, len(df)):
        if not (np.isfinite(a[k - 1]) and np.isfinite(m[k - 1]) and c[k - 1] > m[k - 1]):
            continue
        if not (o[k] < l[k - 1] and h[k] >= l[k - 1]):
            continue
        fill = l[k - 1]
        risk = a[k - 1]
        stop = fill - risk
        px, why = (stop, "stop") if l[k] <= stop else (c[k], "time")  # a daily bar can't say which came first: assume the worst
        out.append({"symbol": sym, "side": 1, "signal_i": k - 1, "fill_i": k, "exit_i": k, "signal_time": df.index[k - 1], "fill_time": df.index[k],
                    "exit_time": df.index[k], "fill": fill, "stop": stop, "risk": risk, "gross_r": (px - fill) / risk, "exit_reason": why,
                    "mfe_r": np.nan, "mae_r": np.nan, "nights": 0, "hold_bars": 1, "atr": risk})
    return finish(out, "C1_oops", sym)


def high52(sym):
    df = D.daily(sym)
    if df.empty:
        return pd.DataFrame()
    c = df["Close"]
    cond = (c >= 0.97 * c.rolling(252).max()).to_numpy()
    a = df["atr"].to_numpy(float)
    orders, k, n = [], 1, len(df)
    while k < n - 1:
        if cond[k] and not cond[k - 1] and np.isfinite(a[k]):
            e = next((j for j in range(k + 1, n) if not cond[j]), None)
            if e is None or e + 1 >= n:
                break
            orders.append({"i": k, "side": 1, "stop_dist": 5 * a[k], "targets": [], "exit_open_at": e + 1})
            k = e + 1
            continue
        k += 1
    return finish(S.run(df, orders, sym, atr_col="atr"), "C2_52w_high", sym)


def monthly_hold(symbols, score, k_top, sid):
    closes = pd.concat({s: D.daily(s)["Close"] for s in symbols}, axis=1).sort_index().ffill()
    me = closes.groupby(closes.index.to_period("M")).tail(1).index[:-1]
    held, rows = {}, []
    for t in me:
        sc = score(closes, t)
        top = set(sc.dropna().sort_values(ascending=False).index[:k_top])
        for s in list(held):
            if s not in top:
                rows.append((s, held.pop(s), t))
        for s in top:
            held.setdefault(s, t)
    out = []
    for s in symbols:
        df = D.daily(s)
        idx, a = df.index, df["atr"].to_numpy(float)
        orders = []
        for sym, t_in, t_out in rows:
            if sym != s:
                continue
            i = int(np.searchsorted(idx.values, np.datetime64(t_in), side="right") - 1)
            o = int(np.searchsorted(idx.values, np.datetime64(t_out), side="right"))
            if 0 <= i < len(df) - 1 and o < len(df) and np.isfinite(a[i]):
                orders.append({"i": i, "side": 1, "stop_dist": 5 * a[i], "targets": [], "exit_open_at": o})
        out.append(finish(S.run(df, orders, s, atr_col="atr"), sid, s))
    keep = [x for x in out if len(x)]
    return pd.concat(keep, ignore_index=True) if keep else pd.DataFrame()


def pair(name, a_sym, b_sym):
    A, B = D.daily(a_sym), D.daily(b_sym)
    j = A.index.intersection(B.index)
    A, B = A.loc[j], B.loc[j]
    lr = np.log(A["Close"] / B["Close"])
    z = ((lr - lr.rolling(60).mean()) / lr.rolling(60).std()).to_numpy()
    orders = {a_sym: [], b_sym: []}
    k, n = 60, len(j)
    while k < n - 1:
        if np.isfinite(z[k]) and abs(z[k]) > 2:
            side_a = -1 if z[k] > 0 else 1
            e = next((q for q in range(k + 1, min(k + 10, n - 1) + 1) if np.isfinite(z[q]) and abs(z[q]) < 0.5), None)
            for sym, df, sd in ((a_sym, A, side_a), (b_sym, B, -side_a)):
                at = df["atr"].to_numpy(float)[k]
                if np.isfinite(at):
                    od = {"i": k, "side": sd, "stop_dist": 3 * at, "targets": []}
                    od.update({"exit_open_at": e + 1} if e is not None and e + 1 < n else {"exit_close_at": min(k + 10, n - 1)})
                    orders[sym].append(od)
            k = (e + 1) if e is not None else k + 10
            continue
        k += 1
    out = [finish(S.run(df, orders[sym], sym, atr_col="atr"), "C4_pairs", sym).assign(pair=name) for sym, df in ((a_sym, A), (b_sym, B))]
    keep = [x for x in out if len(x)]
    return pd.concat(keep, ignore_index=True) if keep else pd.DataFrame()


def fx_trend(sym):
    df = D.daily(sym)
    if df.empty:
        return pd.DataFrame()
    c = df["Close"]
    st = np.where((c > c.rolling(210).mean()) & (c > c.shift(252)), 1, np.where((c < c.rolling(210).mean()) & (c < c.shift(252)), -1, 0))
    me = np.flatnonzero(np.r_[df.index.to_period("M")[1:] != df.index.to_period("M")[:-1], False])
    a = df["atr"].to_numpy(float)
    orders, k = [], 0
    while k < len(me):
        i = me[k]
        if st[i] != 0 and np.isfinite(a[i]):
            e = next((q for q in me[k + 1:] if st[q] != st[i]), None)
            if e is None or e + 1 >= len(df):
                break
            orders.append({"i": int(i), "side": int(st[i]), "stop_dist": 5 * a[i], "targets": [], "exit_open_at": int(e + 1)})
            k = int(np.searchsorted(me, e))
            continue
        k += 1
    return finish(S.run(df, orders, sym, atr_col="atr"), "C5_fx_trend", sym)


def main():
    parts = []
    for fn in (oops, high52):
        parts += [fn(s).assign(dataset="development (US proxies)") for s in US]
        parts += [R.window(fn(s), st, "1993-01-01").assign(dataset="us_early") for s, st in R.US_EARLY.items()]
        parts += [fn(s).assign(dataset="international") for s in R.INTL]
    parts.append(monthly_hold(SECTORS, lambda cl, t: cl.loc[t] / cl.shift(126).loc[t] - 1, 3, "C3_sector_rotation").assign(dataset="9 sector ETFs 1999-2026"))
    for name, (a_sym, b_sym, kind) in PAIRS.items():
        parts.append(pair(name, a_sym, b_sym).assign(dataset=f"{kind} pairs"))
    parts += [fx_trend(s).assign(dataset="7 FX majors 2003-2026") for s in FX]
    allt = pd.concat([p for p in parts if len(p)], ignore_index=True)
    res = {}
    for (sid, ds), g in allt.groupby(["strategy", "dataset"]):
        res.setdefault(sid, {})[ds] = R.verdict(g)
        if sid in ("C2_52w_high", "C3_sector_rotation"):
            res[sid][ds + " (as shares)"] = R.verdict(g.assign(net_r=g["net_r_shares"]))
    allt["era"] = pd.to_datetime(allt["signal_time"], utc=True).dt.year.map(lambda y: "1960-89" if y < 1990 else "1990-99" if y < 2000 else "2000-09" if y < 2010 else "2010-19" if y < 2020 else "2020-26")
    era = {s: {e: {"trades": int(len(x)), "avg_r": round(float(x.net_r.mean()), 4)} for e, x in g.groupby("era")} for s, g in allt.groupby("strategy")}
    allt.drop(columns=[c for c in allt.columns if c.endswith("_i")], errors="ignore").to_csv(OUT / "batch3_trades.csv.gz", index=False)
    (ROOT / "backtests" / "research" / "batch3.json").write_text(json.dumps({"built": str(pd.Timestamp.now(tz="UTC"))[:16], "registry": "amendment 7",
                                                                              "results": res, "by_era": era}, indent=1, default=str))
    L = ["# Batch 3 (registry amendment 7): fixed rules, one look", "", "| Strategy | Data | Trades | Won | Avg R | At 1.5x costs | 95% interval | Markets positive | Verdict |",
         "|---|---|---|---|---|---|---|---|---|"]
    for sid, d in res.items():
        for ds, x in d.items():
            st = "–" if x["avg_r_stress"] is None else f"{x['avg_r_stress']:+.3f}"
            mp = "–" if x["markets_positive"] is None else f"{x['markets_positive']:.0%}"
            L.append(f"| {sid} | {ds} | {x['trades']} | {x['win_pct']}% | {x['avg_r']:+.3f} | {st} | {x['ci95'][0]} to {x['ci95'][1]} | {mp} | **{x['verdict']}** |")
    L += ["", "## By era", ""] + [f"- {s}: " + ", ".join(f"{e} {v['avg_r']:+.3f} ({v['trades']})" for e, v in d.items()) for s, d in era.items()]
    (OUT / "BATCH3.md").write_text("\n".join(L) + "\n")
    print("\n".join(L))


if __name__ == "__main__":
    main()

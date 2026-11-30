"""Registry amendment 6: B1 pre-holiday, B2 options-expiry week, B3 index momentum rotation, B4 trend on commodities. Fixed rules, one look.
python -m research.batch2 -> research/results/2026-11-30-new/BATCH2.md, backtests/research/batch2.json"""
from __future__ import annotations

import json
import warnings
from pathlib import Path

import numpy as np
import pandas as pd

warnings.filterwarnings("ignore")

from research import replicate as R  # noqa: E402
from research.harness import data as D  # noqa: E402
from research.harness import sim as S  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "research" / "results" / "2026-11-30-new"
US = ["SPY", "QQQ", "DIA", "IWM"]
ROT = ["^GSPC", "^NDX", "^DJI", "^RUT", "^GDAXI", "^FTSE", "^N225", "^STOXX50E"]
COMMOD = ["GC=F", "SI=F", "PL=F", "PA=F", "HG=F", "CL=F", "BZ=F", "NG=F", "RB=F", "HO=F", "ZC=F", "ZW=F", "ZS=F", "KC=F", "SB=F", "CC=F", "CT=F", "LE=F"]


def finish(t, sid, sym):
    t = pd.DataFrame(t)
    if t.empty:
        return t
    t = t[t["exit_reason"] != "end_of_data"]
    t = S.add_costs(t)
    t = S.add_costs(t, 1.5, 1.5, "net_r_stress")
    t["net_r_shares"] = t["gross_r"] - [S.C.spread_price(s, f) / r for s, f, r in zip(t["symbol"], t["fill"], t["risk"])]
    return t.assign(strategy=sid, market=sym)


def _keep(t, sid, sym):
    t = pd.DataFrame(t)
    if t.empty:
        return t
    t = S.add_costs(t)
    return t.assign(strategy=sid, market=sym)


def holidays(dates: pd.DatetimeIndex) -> set:
    d = pd.DatetimeIndex(sorted(dates))
    bd = pd.bdate_range(d.min(), d.max())
    return set(bd.difference(d))


def pre_holiday(sym, variant, hol_from):
    df = D.daily(sym)
    if df.empty:
        return pd.DataFrame()
    idx = df.index.tz_localize(None) if df.index.tz is not None else df.index
    hol = holidays(D.daily(hol_from).index.tz_localize(None))
    a = df["atr"].to_numpy(float)
    orders = []
    for k in range(2, len(df) - 1):
        nxt = pd.bdate_range(idx[k] + pd.Timedelta(days=1), periods=1)[0]
        if nxt in hol and np.isfinite(a[k]):
            j = k if variant == "1d" else k - 1
            orders.append({"i": j - 1, "side": 1, "type": "at", "at": j, "stop_dist": 3 * a[j - 1], "targets": [], "exit_close_at": k})
    return finish(S.run(df, orders, sym, atr_col="atr"), f"B1_{variant}", sym)


def opex_week(sym, trend):
    df = D.daily(sym)
    if df.empty:
        return pd.DataFrame()
    idx = df.index.tz_localize(None) if df.index.tz is not None else df.index
    fr = pd.Series(idx[idx.weekday == 4], index=idx[idx.weekday == 4])
    third = set(fr.groupby(fr.index.to_period("M")).nth(2).values)
    a, c, m = df["atr"].to_numpy(float), df["Close"].to_numpy(float), df["sma200"].to_numpy(float)
    orders, wk = [], idx.to_period("W-FRI")
    for k in np.flatnonzero(np.isin(idx.values, list(third))):
        same = np.flatnonzero(wk == wk[k])
        j = int(same[0])
        if j < 1 or not np.isfinite(a[j - 1]):
            continue
        if trend and not (c[j - 1] > m[j - 1]):
            continue
        orders.append({"i": j - 1, "side": 1, "type": "at", "at": j, "stop_dist": 3 * a[j - 1], "targets": [], "exit_close_at": int(k)})
    return finish(S.run(df, orders, sym, atr_col="atr"), f"B2_{'trend' if trend else 'always'}", sym)


def rotation_state(k_top: int) -> dict:
    """The current holdings after the last completed month-end (for callouts)."""
    closes = pd.concat({s: D.daily(s)["Close"] for s in ROT}, axis=1).sort_index().ffill()
    last = closes.index[-1]
    nxt = pd.bdate_range(last + pd.Timedelta(days=1), periods=1)[0]
    me = last if nxt.month != last.month else closes.groupby(closes.index.to_period("M")).tail(1).index[-2]
    c = closes.loc[me]
    r252 = c / closes.shift(252).loc[me] - 1
    ok = c > closes.rolling(210).mean().loc[me]
    ranked = r252[ok & r252.notna()].sort_values(ascending=False)
    return {"month_end": str(me.date()), "hold": list(ranked.index[:k_top]), "ranking": {k: round(float(v) * 100, 1) for k, v in r252.sort_values(ascending=False).items() if pd.notna(v)},
            "above_210d": {k: bool(v) for k, v in ok.items()}}


def rotation(k_top, keep_open=False):
    closes = pd.concat({s: D.daily(s)["Close"] for s in ROT}, axis=1).sort_index().ffill()
    me = closes.groupby(closes.index.to_period("M")).tail(1).index[:-1]
    held, rows = {}, []
    for t in me:
        c = closes.loc[t]
        r252 = c / closes.shift(252).loc[t] - 1
        ok = c > closes.rolling(210).mean().loc[t]
        top = set(r252[ok & r252.notna()].sort_values(ascending=False).index[:k_top])
        for s in list(held):
            if s not in top:
                rows.append((s, held.pop(s), t))
        for s in top:
            held.setdefault(s, t)
    if keep_open:
        rows += [(s, t_in, None) for s, t_in in held.items()]
    out = []
    for s in ROT:
        df = D.daily(s)
        if df.empty:
            continue
        idx = df.index
        a = df["atr"].to_numpy(float)
        orders = []
        for sym, t_in, t_out in rows:
            if sym != s:
                continue
            i = int(np.searchsorted(idx.values, np.datetime64(t_in), side="right") - 1)
            if t_out is None:  # still held: an open position
                if 0 <= i < len(df) - 1 and np.isfinite(a[i]):
                    orders.append({"i": i, "side": 1, "stop_dist": 5 * a[i], "targets": []})
                continue
            o = int(np.searchsorted(idx.values, np.datetime64(t_out), side="right"))
            if 0 <= i < len(df) - 1 and o < len(df) and np.isfinite(a[i]):
                orders.append({"i": i, "side": 1, "stop_dist": 5 * a[i], "targets": [], "exit_open_at": o})
        t = S.run(df, orders, s, atr_col="atr")
        out.append(finish(t, f"B3_top{k_top}", s) if not keep_open else _keep(t, f"B3_top{k_top}", s))
    keep = [x for x in out if len(x)]
    return pd.concat(keep, ignore_index=True) if keep else pd.DataFrame()


def main():
    parts = []
    for v in ("1d", "2d"):
        parts += [pre_holiday(s, v, "SPY").assign(dataset="development (US proxies)") for s in US]
        parts += [R.window(pre_holiday(s, v, "^GSPC"), st, "1993-01-01").assign(dataset="us_early") for s, st in R.US_EARLY.items()]
    for tr in (False, True):
        parts += [opex_week(s, tr).assign(dataset="development (US proxies)") for s in US]
        parts += [R.window(opex_week(s, tr), "1983-01-01", "1993-01-01").assign(dataset="us_early (1983-92)") for s in ("^GSPC", "^NDX", "^RUT")]
        parts += [opex_week(s, tr).assign(dataset="international") for s in R.INTL]
    for k in (2, 3):
        parts.append(rotation(k).assign(dataset="8 index CFDs, whole history"))
    parts += [R.trend(s).assign(strategy="B4_trend_commodities", dataset="commodity futures (unseen)") for s in COMMOD]
    allt = pd.concat([p for p in parts if len(p)], ignore_index=True)
    res = {}
    for (sid, ds), g in allt.groupby(["strategy", "dataset"]):
        res.setdefault(sid, {})[ds] = R.verdict(g)
        if sid.startswith(("B3", "B4")):
            res[sid][ds + " (as shares)"] = R.verdict(g.assign(net_r=g["net_r_shares"]))
    allt["era"] = pd.to_datetime(allt["signal_time"], utc=True).dt.year.map(lambda y: "1960-89" if y < 1990 else "1990-99" if y < 2000 else "2000-09" if y < 2010 else "2010-19" if y < 2020 else "2020-26")
    era = {s: {e: {"trades": int(len(x)), "avg_r": round(float(x.net_r.mean()), 4)} for e, x in g.groupby("era")} for s, g in allt.groupby("strategy")}
    allt.drop(columns=[c for c in allt.columns if c.endswith("_i")], errors="ignore").to_csv(OUT / "batch2_trades.csv.gz", index=False)
    (ROOT / "backtests" / "research" / "batch2.json").write_text(json.dumps({"built": str(pd.Timestamp.now(tz="UTC"))[:16], "registry": "amendment 6",
                                                                              "results": res, "by_era": era}, indent=1, default=str))
    L = ["# Batch 2 (registry amendment 6): fixed rules, one look", "", "| Strategy | Data | Trades | Won | Avg R | At 1.5x costs | 95% interval | Markets positive | Verdict |",
         "|---|---|---|---|---|---|---|---|---|"]
    for sid, d in res.items():
        for ds, x in d.items():
            st = "–" if x["avg_r_stress"] is None else f"{x['avg_r_stress']:+.3f}"
            mp = "–" if x["markets_positive"] is None else f"{x['markets_positive']:.0%}"
            L.append(f"| {sid} | {ds} | {x['trades']} | {x['win_pct']}% | {x['avg_r']:+.3f} | {st} | {x['ci95'][0]} to {x['ci95'][1]} | {mp} | **{x['verdict']}** |")
    L += ["", "## By era", ""] + [f"- {s}: " + ", ".join(f"{e} {v['avg_r']:+.3f} ({v['trades']})" for e, v in d.items()) for s, d in era.items()]
    (OUT / "BATCH2.md").write_text("\n".join(L) + "\n")
    print("\n".join(L))


if __name__ == "__main__":
    main()

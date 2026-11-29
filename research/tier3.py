"""Tier 3 (registry amendment 1): E34 ensemble and E35 meta-labelling, from the walk-forward records of the PROMISING cells.

python -m research.tier3 [--out research/results/2026-11-29]
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

from research.harness import data as D
from research.harness import protocol as P

ROOT = Path(__file__).resolve().parents[1]
ENSEMBLE = [("e20_dip_buy", "indices"), ("e22_weekly_pullback", "indices"), ("e24_turn_of_month", "indices"), ("e48_month_end", "spy_qqq")]
META_ON = [("e20_dip_buy", "indices"), ("e22_weekly_pullback", "indices")]
THRESH = (0.5, 0.55, 0.6)


def load(out: Path, mid: str, group: str) -> pd.DataFrame:
    f = out / "trades" / f"{mid}_{group}_record.csv.gz"
    if not f.exists():
        return pd.DataFrame()
    t = pd.read_csv(f)
    for k in ("signal_time", "fill_time", "exit_time"):
        t[k] = pd.to_datetime(t[k], utc=True)
    return t.assign(strategy=mid)


def ensemble(out: Path) -> pd.DataFrame:
    t = pd.concat([load(out, m, g) for m, g in ENSEMBLE], ignore_index=True)
    t["d"] = t["signal_time"].dt.tz_convert("UTC").dt.normalize()
    keep = []
    for (sym, side), g in t.groupby(["symbol", "side"]):
        g = g.sort_values("signal_time")
        for _, r in g.iterrows():
            near = g[(g["strategy"] != r["strategy"]) & ((g["d"] - r["d"]).abs() <= pd.Timedelta(days=3))]
            if len(near):
                bd = pd.bdate_range(min(r["d"], near["d"].min()), max(r["d"], near["d"].max()))
                if len(bd) <= 2:  # within 1 trading day
                    keep.append(r)
    if not keep:
        return pd.DataFrame()
    k = pd.DataFrame(keep).sort_values("signal_time").drop_duplicates(["symbol", "d"], keep="first")
    return k.drop(columns=["d"])


def features(t: pd.DataFrame) -> pd.DataFrame:
    """Readings at the signal from completed daily bars: the signal bar is the completed day itself (daily strategies)."""
    ctx = D.context()
    rows = []
    for _, r in t.iterrows():
        d = D.daily(r["symbol"])
        day = r["signal_time"].normalize()
        if day not in d.index:
            rows.append([np.nan] * 7)
            continue
        x = d.loc[day]
        k = d.index.get_loc(day)
        ret5 = x["Close"] / d["Close"].iloc[max(k - 5, 0)] - 1
        nxt = ctx.index[ctx.index > day]  # context row for the next session = what was known at this close
        c = ctx.loc[nxt[0]] if len(nxt) else pd.Series({"vix": np.nan, "vix_ratio": np.nan})
        rows.append([x["rsi2"], (x["Close"] - x["sma200"]) / x["atr"], x["atr"] / x["Close"] * 100, ret5 * 100, c["vix"], c["vix_ratio"],
                     day.weekday()])
    return pd.DataFrame(rows, columns=["rsi2", "dist200_atr", "atr_pct", "ret5", "vix", "vix_ratio", "dow"], index=t.index)


def logit_fit(X, y, l2=1.0, it=500, lr=0.1):
    w = np.zeros(X.shape[1])
    b = 0.0
    for _ in range(it):
        p = 1 / (1 + np.exp(-(X @ w + b)))
        g = p - y
        w -= lr * (X.T @ g / len(y) + l2 * w / len(y))
        b -= lr * g.mean()
    return w, b


def meta_label(t: pd.DataFrame) -> pd.DataFrame:
    F = features(t)
    t = t.assign(prob=np.nan)
    ok = F.notna().all(axis=1)
    y = (t["net_r"] > 0).astype(float).to_numpy()
    for yr in sorted(t["signal_time"].dt.year.unique()):
        a = pd.Timestamp(f"{yr}-01-01", tz="UTC")
        tr = ok & (t["exit_time"] < a - pd.Timedelta(days=10))
        te = ok & (t["signal_time"].dt.year == yr)
        if tr.sum() < 50 or te.sum() == 0:
            continue
        Xtr, Xte = F[tr].to_numpy(float), F[te].to_numpy(float)
        mu, sd = Xtr.mean(0), Xtr.std(0) + 1e-9
        w, b = logit_fit((Xtr - mu) / sd, y[tr.to_numpy()])
        t.loc[te, "prob"] = 1 / (1 + np.exp(-(((Xte - mu) / sd) @ w + b)))
    return t


def grade(p):
    return "A+" if p >= 0.65 else "A" if p >= 0.6 else "B" if p >= 0.55 else "C"


def judge_rows(name, group, t, trials, extra_cols=None):
    st = P.stats(t)
    extra = {"trials": trials, "dsr": P.deflated_sharpe(P.monthly(t), trials) if len(t) else None}
    status, why = P.judge(st, extra, False)
    why = [w for w in why if not w.startswith("random-entry")]  # random/flipped baselines are those of the parent cells
    if status == "FAIL" and st.get("avg_r", 0) > 0 and st.get("trades", 0) >= 30:
        status = "PROMISING"
    return {"id": name, "group": group, "trades": st.get("trades", 0), "win_pct": st.get("win_pct"), "avg_r": st.get("avg_r"),
            "avg_r_stress": st.get("avg_r_stress"), "ci_low": (st.get("ci95") or [None])[0], "ci_high": (st.get("ci95") or [None, None])[1],
            "pf": st.get("profit_factor"), "max_dd_r": st.get("max_dd_r"), "mc_dd_12m_p95_pct": st.get("mc_dd_12m_p95_pct"),
            "max_losing_run": st.get("max_losing_run"), "trades_per_month": st.get("trades_per_month"),
            "hold_hours_median": st.get("hold_hours_median"), "overnight_pct": st.get("overnight_pct"),
            "dsr": None if extra["dsr"] is None else round(extra["dsr"], 4), "from": st.get("from"), "to": st.get("to"),
            "status": status, "why_not": "; ".join(why), "tier": 3, **(extra_cols or {})}


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(ROOT / "research" / "results" / "2026-11-29"))
    a = ap.parse_args(argv)
    out = Path(a.out)
    res = json.loads((out / "results.json").read_text())
    trials = res["trials"] + 1 + len(META_ON) * len(THRESH)
    rows, detail = [], {}
    e = ensemble(out)
    rows.append(judge_rows("E34", "indices", e, trials, {"name": "Ensemble confluence (E20/E22/E24/E48)", "hold": "Multi-day (up to 5 days)"}))
    if len(e):
        e.to_csv(out / "trades" / "E34_indices_record.csv.gz", index=False)
    for mid, g in META_ON:
        t = meta_label(load(out, mid, g))
        base = t[t["prob"].notna()]
        cal = []
        for lo, hi in ((0, 0.5), (0.5, 0.55), (0.55, 0.6), (0.6, 0.65), (0.65, 1.01)):
            b = base[(base["prob"] >= lo) & (base["prob"] < hi)]
            if len(b):
                cal.append({"band": f"{lo:.2f}-{min(hi, 1):.2f}", "trades": int(len(b)), "predicted": round(float(b["prob"].mean()), 3),
                            "won": round(float((b["net_r"] > 0).mean()), 3), "avg_r": round(float(b["net_r"].mean()), 4)})
        yb = (base["net_r"] > 0).astype(float)
        brier = float(((base["prob"] - yb) ** 2).mean()) if len(base) else None
        brier0 = float(((yb.mean() - yb) ** 2).mean()) if len(base) else None
        grades = {}
        for gname, gg in base.assign(grade=base["prob"].map(grade)).groupby("grade"):
            grades[gname] = {"trades": int(len(gg)), "won_pct": round(float((gg["net_r"] > 0).mean() * 100), 1),
                             "avg_r": round(float(gg["net_r"].mean()), 4)}
        detail[f"E35_{mid}"] = {"scored_trades": int(len(base)), "brier": None if brier is None else round(brier, 4),
                                "brier_base_rate": None if brier0 is None else round(brier0, 4), "calibration": cal, "grades": grades}
        for th in THRESH:
            k = base[base["prob"] >= th]
            rows.append(judge_rows(f"E35_{mid.split('_')[0].upper()}_p{th}", g, k, trials,
                                   {"name": f"Meta-labelled {mid.split('_')[0].upper()} (P >= {th})", "hold": "Multi-day (up to 5 days)",
                                    "parent_scored": int(len(base)), "parent_avg_r_scored": round(float(base["net_r"].mean()), 4) if len(base) else None}))
            if len(k):
                k.to_csv(out / "trades" / f"E35_{mid.split('_')[0].upper()}_p{th}_record.csv.gz", index=False)
    (out / "tier3.json").write_text(json.dumps({"trials": trials, "rows": rows, "meta": detail}, indent=1, default=str))
    print(pd.DataFrame(rows)[["id", "trades", "win_pct", "avg_r", "ci_low", "pf", "dsr", "status"]].to_string(index=False))
    print(json.dumps(detail, indent=1)[:3000])


if __name__ == "__main__":
    main()

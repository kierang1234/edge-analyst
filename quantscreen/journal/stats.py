"""Journal statistics: how the plans actually did."""
from __future__ import annotations

import numpy as np
import pandas as pd

MIN_SAMPLE = 30


def summarise(r: np.ndarray) -> dict:
    """Stats for a sequence of realised R values in the order the trades closed."""
    r = np.asarray(r, float)
    n = len(r)
    if not n:
        return {"n": 0}
    wins, losses = r[r > 0], r[r <= 0]
    eq = np.cumsum(r)
    peak = np.maximum.accumulate(np.concatenate([[0.0], eq]))[1:]
    streak = best = 0
    for x in r:
        streak = streak + 1 if x <= 0 else 0
        best = max(best, streak)
    gross_loss = -losses.sum()
    return {
        "n": n, "win_rate": round(float(len(wins) / n * 100), 1),
        "avg_win": round(float(wins.mean()), 3) if len(wins) else None,
        "avg_loss": round(float(losses.mean()), 3) if len(losses) else None,
        "expectancy": round(float(r.mean()), 3), "total_r": round(float(r.sum()), 2),
        "profit_factor": round(float(wins.sum() / gross_loss), 2) if gross_loss > 0 else None,
        "max_drawdown": round(float((peak - eq).max()), 2), "longest_losing_streak": int(best),
        "enough": n >= MIN_SAMPLE,
    }


def report(plans: list, by: tuple = ("setup_id", "settle_tf", "session", "taken")) -> dict:
    """Overall and grouped stats over settled, triggered plans (realised R, after cost)."""
    df = pd.DataFrame(plans)
    if df.empty:
        return {"overall": {"n": 0}, "groups": {}, "counts": {}}
    settled = df[df["status"] == "settled"]
    counts = {"logged": len(df), "open": int((df["status"] == "open").sum()),
              "triggered": int((settled["triggered"] == 1).sum()),
              "not_triggered": int((settled["exit_reason"] == "not_triggered").sum()),
              "no_data": int((settled["exit_reason"] == "no_data").sum())}
    t = settled[(settled["triggered"] == 1) & settled["realised_r"].notna()].sort_values("exit_utc")
    t = t.assign(taken=np.where(t["off_system"] == 1, "off-system", np.where(t["taken"] == 1, "taken", "skipped")),
                 settle_tf=t["settle_tf"].map({"15m": "intraday", "1d": "daily+"}).fillna(t["settle_tf"]))
    out = {"overall": summarise(t["realised_r"].to_numpy()), "counts": counts, "groups": {}}
    out["overall"]["gross_expectancy"] = round(float(t["gross_r"].mean()), 3) if len(t) else None
    for col in by:
        if col not in t:
            continue
        out["groups"][col] = [{"key": str(k), **summarise(g["realised_r"].to_numpy())} for k, g in t.groupby(col)]
    out["groups"].update(confluence_groups(t))
    out["note"] = (f"{len(t)} settled trades. Under {MIN_SAMPLE} trades a group is too small to judge: "
                   "a few lucky or unlucky trades swing the numbers.")
    return out


def trade_report(trades: list) -> dict:
    """Real trades (imported or entered by hand). R only where a stop was recorded."""
    df = pd.DataFrame(trades)
    if df.empty:
        return {"n": 0}
    df = df.sort_values("close_utc")
    with_r = df[df["r"].notna()]
    out = {"n": len(df), "pnl": round(float(df["pnl"].fillna(0).sum()), 2),
           "win_rate_pnl": round(float((df["pnl"] > 0).mean() * 100), 1),
           "with_stop": summarise(with_r["r"].to_numpy())}
    out["by_setup"] = [{"key": k, **summarise(g["r"].dropna().to_numpy()), "trades": len(g)} for k, g in df.groupby("setup_id")]
    return out


def confluence_groups(t: pd.DataFrame) -> dict:
    """Results by each ticked confluence, and by how many were ticked (hand-entered trades only)."""
    if "confluences" not in t or t["confluences"].fillna("").str.len().sum() == 0:
        return {}
    c = t[t["confluences"].fillna("") != ""]
    lists = c["confluences"].str.split(",").apply(lambda xs: [x.strip() for x in xs if x.strip()])
    long = c.assign(conf=lists).explode("conf")
    by = [{"key": str(k), **summarise(g["realised_r"].to_numpy())} for k, g in long.groupby("conf")]
    cnt = c.assign(k=lists.str.len().astype(str) + " confluences")
    by_n = [{"key": k, **summarise(g["realised_r"].to_numpy())} for k, g in cnt.groupby("k")]
    return {"confluence": by, "confluence_count": by_n}

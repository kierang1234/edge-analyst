"""Event features. Every lookup uses items with public_utc <= t only."""
from __future__ import annotations

import numpy as np
import pandas as pd

from ..data.base import et_time


def asof(events: pd.DataFrame, times, cols: list[str], max_age: pd.Timedelta | None = None) -> pd.DataFrame:
    """The latest item public at or before each time (no older than max_age). Pass one market's / company's events."""
    t = pd.DataFrame({"t": pd.to_datetime(pd.Index(times), utc=True)})
    e = events.sort_values("public_utc")[["public_utc"] + cols]
    out = pd.merge_asof(t.sort_values("t"), e, left_on="t", right_on="public_utc", direction="backward")
    if max_age is not None:
        old = (out["t"] - out["public_utc"]) > max_age
        out.loc[old, cols + ["public_utc"]] = np.nan
    return out.set_index("t")[["public_utc"] + cols]


def surprise_percentile(earn: pd.DataFrame, min_history: int = 8) -> pd.Series:
    """Each report's EPS surprise as a percentile of the SAME company's earlier surprises (NaN until min_history)."""
    e = earn.dropna(subset=["surprise_pct"]).sort_values("public_utc")
    s = e["surprise_pct"].to_numpy(float)
    out = [np.nan if i < min_history else float((s[:i] < s[i]).mean() * 100 + (s[:i] == s[i]).mean() * 50)
           for i in range(len(s))]
    return pd.Series(out, index=e.index)


def insider_public(ins: pd.DataFrame) -> pd.DataFrame:
    """altdata `insider` rows -> public_utc = filing date 22:00 New York (EDGAR's latest same-day acceptance; the data sets
    carry the date only, so nothing is used before it could have been seen)."""
    d = ins.copy()
    d["public_utc"] = et_time(pd.to_datetime(d["filing_date"]), "22:00").array
    return d


def insider_cluster(ins: pd.DataFrame, times, code: str = "P", days: int = 30) -> pd.DataFrame:
    """Distinct insiders with open-market `code` transactions public in (t - days, t], and their total value."""
    d = insider_public(ins) if "public_utc" not in ins else ins
    d = d[d["code"] == code].sort_values("public_utc")
    pub = pd.to_datetime(d["public_utc"], utc=True)
    rows = []
    for t in pd.to_datetime(pd.Index(times), utc=True):
        w = d[(pub <= t) & (pub > t - pd.Timedelta(days=days))]
        rows.append({"t": t, "insiders": w["owner_cik"].nunique(), "value": float(w["value"].sum())})
    return pd.DataFrame(rows).set_index("t")


def analyst_hit_rate(ratings: pd.DataFrame, close: pd.Series, horizon: int = 5) -> pd.DataFrame:
    """Per rating change: the firm's earlier calls on this stock whose outcome was KNOWN before this one became public
    (horizon sessions after the earlier call's public time) and the share that went the called way (up for upgrades /
    raised targets, down for downgrades)."""
    r = ratings.sort_values("public_utc").copy()
    c = close.sort_index()
    idx = c.index
    side = np.where(r["action"].isin(["up", "init"]) | (r.get("pt_change_pct", 0) > 0), 1, np.where(r["action"] == "down", -1, 0))
    r["side"] = side
    outs, known = [], []
    for t, s in zip(r["public_utc"], r["side"]):
        i = idx.searchsorted(t)  # first bar on/after public time
        if s == 0 or i + horizon >= len(idx) or i == 0:
            outs.append(np.nan); known.append(pd.NaT); continue
        ret = c.iloc[i + horizon] / c.iloc[i - 1] - 1
        outs.append(float(np.sign(ret) == s)); known.append(idx[i + horizon] + pd.Timedelta(days=1))
    r["hit"], r["known_utc"] = outs, known
    calls, rate = [], []
    for k, row in r.iterrows():
        past = r[(r["firm"] == row["firm"]) & (r["known_utc"] <= row["public_utc"]) & r["hit"].notna()]
        calls.append(len(past)); rate.append(past["hit"].mean() * 100 if len(past) else np.nan)
    r["firm_calls_before"], r["firm_hit_rate_before"] = calls, rate
    return r


def has_catalyst(items: pd.DataFrame, times, minutes: int = 60, exclude_types=("other",)) -> pd.DataFrame:
    """Whether a filing / news item became public in (t - minutes, t], and the newest one's type; `no_news` is its opposite."""
    d = items[~items.get("type", pd.Series("", index=items.index)).isin(exclude_types)].sort_values("public_utc")
    pub = d["public_utc"]
    rows = []
    for t in pd.to_datetime(pd.Index(times), utc=True):
        w = d[(pub <= t) & (pub > t - pd.Timedelta(minutes=minutes))]
        rows.append({"t": t, "catalyst": len(w) > 0, "type": w["type"].iloc[-1] if len(w) and "type" in w else None})
    out = pd.DataFrame(rows).set_index("t")
    out["no_news"] = ~out["catalyst"]
    return out


REVENUE_TAGS = ("Revenues", "RevenueFromContractWithCustomerExcludingAssessedTax", "SalesRevenueNet")


def revenue_quarters(facts: dict) -> pd.DataFrame:
    """SEC companyfacts JSON -> one row per 3-month revenue figure with the date it was FILED (first filing only, so a
    later restatement doesn't overwrite what was known then). public_utc = filed date 22:00 New York."""
    rows = []
    gaap = facts.get("facts", {}).get("us-gaap", {})
    for tag in REVENUE_TAGS:
        for u in gaap.get(tag, {}).get("units", {}).get("USD", []):
            if u.get("form") not in ("10-Q", "10-K", "10-Q/A", "10-K/A") or not u.get("start"):
                continue
            days = (pd.Timestamp(u["end"]) - pd.Timestamp(u["start"])).days
            if 80 <= days <= 100:
                rows.append({"end": pd.Timestamp(u["end"]), "value": float(u["val"]), "filed": pd.Timestamp(u["filed"]), "tag": tag})
    if not rows:
        return pd.DataFrame(columns=["end", "value", "filed", "public_utc"])
    d = pd.DataFrame(rows).sort_values("filed").drop_duplicates("end", keep="first").sort_values("end")
    d["public_utc"] = et_time(d["filed"], "22:00").array
    return d.reset_index(drop=True)


def revenue_growth(facts: dict, times) -> pd.Series:
    """Year-on-year growth (%) of the latest quarter public at each time vs the same quarter a year earlier (also public then)."""
    q = revenue_quarters(facts)
    out = []
    for t in pd.to_datetime(pd.Index(times), utc=True):
        k = q[q["public_utc"] <= t]
        if k.empty:
            out.append(np.nan); continue
        last = k.iloc[-1]
        prior = k[(k["end"] - (last["end"] - pd.DateOffset(years=1))).abs() <= pd.Timedelta(days=10)]
        out.append(float((last["value"] / prior["value"].iloc[0] - 1) * 100) if len(prior) and prior["value"].iloc[0] > 0 else np.nan)
    return pd.Series(out, index=pd.to_datetime(pd.Index(times), utc=True))

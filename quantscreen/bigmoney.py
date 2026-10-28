"""Tracking institutional ("big money") activity from free data:
volume footprints, accumulation/distribution days, options premium flow,
13F holder changes, and insider transactions. Dark-pool prints and real-time
block trades need a paid feed and are not included.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from .flow import daily_indicators, options_positioning
from .providers import YahooProvider, _cached


def acc_dist_days(df: pd.DataFrame, n: int = 25) -> dict:
    """IBD-style: an accumulation (distribution) day closes up (down) >= 0.2%
    on volume higher than the prior session."""
    w = df.iloc[-n:]
    chg = df["Close"].pct_change().iloc[-n:]
    vol_up = (df["Volume"] > df["Volume"].shift(1)).iloc[-n:]
    acc = int(((chg >= 0.002) & vol_up).sum())
    dist = int(((chg <= -0.002) & vol_up).sum())
    if acc - dist >= 3:
        verdict = "Accumulation"
    elif dist - acc >= 3:
        verdict = "Distribution"
    else:
        verdict = "Balanced"
    return {"sessions": len(w), "accumulation_days": acc, "distribution_days": dist, "verdict": verdict}


def volume_footprints(df: pd.DataFrame, lookback: int = 60, threshold: float = 2.0) -> list:
    """Sessions with RVOL >= threshold: where institutions left footprints."""
    w = df.iloc[-lookback:]
    rng = (w["High"] - w["Low"]).replace(0, np.nan)
    clv = ((w["Close"] - w["Low"]) / rng).fillna(0.5)
    ret = df["Close"].pct_change().reindex(w.index)
    out = []
    for d in w.index[w["rvol"] >= threshold]:
        side = "Buying" if ret[d] > 0 and clv[d] >= 0.5 else ("Selling" if ret[d] < 0 and clv[d] < 0.5 else "Contested")
        out.append({"date": str(d.date()), "rvol": round(float(w.loc[d, "rvol"]), 2),
                    "change_pct": round(float(ret[d] * 100), 2),
                    "close_in_range_pct": round(float(clv[d] * 100)), "read": side,
                    "volume": int(w.loc[d, "Volume"])})
    return out[::-1]


def holders(y: YahooProvider) -> dict:
    def load():
        t = y.t
        out = {}
        try:
            ih = t.institutional_holders
            if ih is not None and not ih.empty:
                out["top_institutions"] = [
                    {"holder": r["Holder"], "pct_held": round(float(r["pctHeld"]) * 100, 2),
                     "value_usd": float(r["Value"]), "change_pct": round(float(r["pctChange"]) * 100, 2),
                     "reported": str(r["Date Reported"])[:10]}
                    for _, r in ih.head(10).iterrows()]
        except Exception:
            pass
        try:
            mh = t.major_holders
            if mh is not None and not mh.empty:
                v = mh["Value"].to_dict()
                out["ownership"] = {"insiders_pct": round(v.get("insidersPercentHeld", np.nan) * 100, 2),
                                    "institutions_pct": round(v.get("institutionsPercentHeld", np.nan) * 100, 2),
                                    "institutions_count": int(v.get("institutionsCount", 0))}
        except Exception:
            pass
        try:
            it = t.insider_transactions
            if it is not None and not it.empty:
                rows = []
                for _, r in it.head(15).iterrows():
                    txt = str(r.get("Text") or "")
                    kind = "Buy" if "Purchase" in txt else ("Sale" if "Sale" in txt else
                           ("Option exercise" if "Exercise" in txt or "Conversion" in txt else "Other"))
                    rows.append({"date": str(r["Start Date"])[:10], "insider": r["Insider"],
                                 "role": r["Position"], "type": kind, "shares": int(r["Shares"] or 0),
                                 "value_usd": float(r["Value"] or 0), "detail": txt})
                out["insider_transactions"] = rows
        except Exception:
            pass
        try:
            ip = t.insider_purchases
            if ip is not None and not ip.empty:
                d = dict(zip(ip.iloc[:, 0], ip["Shares"]))
                out["insider_6m"] = {"bought_shares": float(d.get("Purchases", 0) or 0),
                                     "sold_shares": float(d.get("Sales", 0) or 0),
                                     "net_shares": float(d.get("Net Shares Purchased (Sold)", 0) or 0)}
        except Exception:
            pass
        if not out:  # every holder/insider lookup failed: report it rather than look empty
            raise RuntimeError("Too Many Requests (holder data unavailable)")
        return out
    try:
        return _cached(f"yf_holders_{y.symbol}", 12, load)
    except Exception:
        return {"holders_unavailable": True}


def big_money(symbol: str) -> dict:
    y = YahooProvider(symbol)
    df = daily_indicators(y.prices("2y"))
    try:
        opts = options_positioning(y, float(df["Close"].iloc[-1]))
    except Exception:  # options chains can be blocked on cloud hosts; volume-based tracking still works
        opts = {}
    big_opts = []
    if "unusual_activity" in opts:
        big_opts = [o for o in opts["unusual_activity"] if o["premium_usd"] >= 250_000]
    h = holders(y)
    adds = [x for x in h.get("top_institutions", []) if x["change_pct"] > 5]
    cuts = [x for x in h.get("top_institutions", []) if x["change_pct"] < -5]
    buys = [x for x in h.get("insider_transactions", []) if x["type"] == "Buy"]
    summary = []
    ad = acc_dist_days(df)
    summary.append(f"Last 25 sessions: {ad['accumulation_days']} accumulation vs "
                   f"{ad['distribution_days']} distribution days ({ad['verdict']}).")
    fp = volume_footprints(df)
    if fp:
        b = sum(1 for f in fp if f["read"] == "Buying")
        s = sum(1 for f in fp if f["read"] == "Selling")
        summary.append(f"{len(fp)} institutional-volume sessions (RVOL>=2) in 60 days: {b} buying, {s} selling.")
    if "call_premium_share" in opts and opts["call_premium_share"] == opts["call_premium_share"]:
        cps = opts["call_premium_share"] * 100
        summary.append(f"Options premium today is {cps:.0f}% calls / {100-cps:.0f}% puts.")
    if adds or cuts:
        summary.append(f"Top-10 holders: {len(adds)} added >5%, {len(cuts)} cut >5% last filing.")
    if buys:
        summary.append(f"{len(buys)} open-market insider purchase(s) in recent filings.")
    return {
        "summary": summary,
        "acc_dist": ad,
        "volume_footprints": fp,
        "options": {k: opts.get(k) for k in ("put_call_volume", "put_call_oi", "call_premium_share",
                                             "max_call_oi_strike", "max_put_oi_strike", "expirations")},
        "big_options_trades": big_opts,
        **h,
        "not_covered": "Dark-pool prints and real-time block trades need a paid feed (e.g. Polygon, Unusual Whales).",
    }

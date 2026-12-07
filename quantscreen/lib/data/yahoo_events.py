"""Yahoo earnings dates (EPS estimate / reported / surprise) and analyst rating changes, via yfinance.

Earnings: `public_utc` = the time Yahoo gives. A time of exactly 00:00 New York means unknown: stamped 16:05 New York that day
(after the close), so an unknown-time report is never used before it could have been out. Session: BMO (before 09:30),
AMC (16:00 on), DMT (during), unknown.
Analyst changes: Yahoo gives a date only, so `public_utc` = the next US business day 09:30 New York (the brief's rule: an
action counts only if dated the day before). Same-day pre-market actions can't be told apart, so that version is untestable.
"""
from __future__ import annotations

import pandas as pd

from .base import ET, NYSE_BDAY, check, et_time, roll_business


def parse_earnings(df: pd.DataFrame, sym: str) -> pd.DataFrame:
    d = df.copy()
    d.index = pd.to_datetime(d.index)
    if d.index.tz is None:
        d.index = d.index.tz_localize(ET)
    local = d.index.tz_convert(ET)
    mins = local.hour * 60 + local.minute
    session = pd.Series("DMT", index=d.index)
    session[mins < 570] = "BMO"
    session[mins >= 960] = "AMC"
    unknown = mins == 0
    session[unknown] = "unknown"
    pub = pd.Series(local.tz_convert("UTC"), index=d.index)
    if unknown.any():
        pub[unknown] = et_time(local[unknown].tz_localize(None).normalize(), "16:05").array
    ren = {"EPS Estimate": "eps_estimate", "Reported EPS": "eps_actual", "Surprise(%)": "surprise_pct"}
    out = pd.DataFrame({"symbol": sym.upper(), "event_time": local.tz_convert("UTC"), "session": session.values,
                        "public_utc": pd.to_datetime(pub.values, utc=True)})
    for k, v in ren.items():
        out[v] = pd.to_numeric(d[k], errors="coerce").values if k in d.columns else float("nan")
    return check(out)


def earnings(sym: str, limit: int = 100, fetch=None) -> pd.DataFrame:
    if fetch is None:
        import yfinance as yf
        fetch = lambda s: yf.Ticker(s).get_earnings_dates(limit=limit)  # noqa: E731
    raw = fetch(sym)
    if raw is None or len(raw) == 0:
        return parse_earnings(pd.DataFrame(index=pd.DatetimeIndex([], tz=ET)), sym)
    return parse_earnings(raw, sym)


def parse_ratings(df: pd.DataFrame, sym: str) -> pd.DataFrame:
    d = df.reset_index()
    d = d.rename(columns={"GradeDate": "date", "Firm": "firm", "ToGrade": "to_grade", "FromGrade": "from_grade",
                          "Action": "action", "priceTargetAction": "pt_action", "currentPriceTarget": "pt_now",
                          "priorPriceTarget": "pt_prior"})
    d["date"] = pd.to_datetime(d["date"]).dt.tz_localize(None).dt.normalize()
    d["public_utc"] = et_time(roll_business(d["date"], 1, NYSE_BDAY), "09:30").array
    d["symbol"] = sym.upper()
    if "pt_now" in d and "pt_prior" in d:
        prior = pd.to_numeric(d["pt_prior"], errors="coerce")
        d["pt_change_pct"] = (pd.to_numeric(d["pt_now"], errors="coerce") / prior.where(prior > 0) - 1) * 100  # no prior target: NaN
    return check(d)


def ratings(sym: str, fetch=None) -> pd.DataFrame:
    if fetch is None:
        import yfinance as yf
        fetch = lambda s: yf.Ticker(s).upgrades_downgrades  # noqa: E731
    raw = fetch(sym)
    if raw is None or len(raw) == 0:
        return pd.DataFrame(columns=["symbol", "date", "firm", "action", "public_utc"])
    return parse_ratings(raw, sym)

"""Phase 4 (v2 upgrade): the new readings pre-registered in validation/phase4_factors.json, computed at each trade's signal bar.

Everything is vectorised per market from the stored 15m bars (regular session, 09:30-16:00 ET) and daily bars, then looked up at
the last bar that closed by the decision (bar open = as_of - 15 min). Day-level inputs use earlier sessions only (previous close,
daily ATR to yesterday, 14-session baselines shifted by a day). Breadth comes from the universe's own stock bars at the same bar.
P(trend day) is a logistic model refitted each calendar quarter on earlier days only.

The factor audit (factorlab.py) judges these readings exactly like the engine's own: nothing here is fitted to trade results.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from . import data as ed
from ..data.store import BarStore
from ..engine import indicators as ind

ET = "America/New_York"
OPEN, OR_END = 570, 600     # 09:30 ET; the 30-minute opening range is complete when the 09:45 bar closes (10:00)
BASE_DAYS = 14
NON_STOCKS = {"QQQ", "US100", "OIL", "SMH", "XLK"}
SEMIS = {"NVDA", "AMD", "AVGO", "QCOM", "INTC", "MU", "AMAT", "LRCX", "KLAC", "ASML", "MRVL", "ADI", "NXPI", "TXN", "ON", "MCHP",
         "ARM", "GFS", "SMCI"}


def _store_15m(sym: str) -> pd.DataFrame:
    s, f = BarStore(), ed.feed_for(sym)
    for prov in ("alpaca", "yahoo"):
        df = s.load(f, "15m", prov)
        if len(df) > 1000:
            return df[["Open", "High", "Low", "Close", "Volume"]]
    return pd.DataFrame()


def _daily(sym: str) -> pd.DataFrame:
    df = BarStore().load(sym if sym.startswith("^") or "=" in sym or "." in sym else ed.feed_for(sym), "1d", "yahoo")
    if df.empty:
        return df
    out = df[["Open", "High", "Low", "Close", "Volume"]].copy()
    out.index = pd.DatetimeIndex(out.index.tz_convert(None).normalize())
    return out


def panel(t15: pd.DataFrame, d1: pd.DataFrame) -> tuple:
    """Per-bar readings for one market (index: bar open, UTC) and a per-day table (features at 10:00, trend-day label)."""
    if t15.empty or d1.empty:
        return pd.DataFrame(), pd.DataFrame()
    et = t15.index.tz_convert(ET)
    mins = np.asarray(et.hour * 60 + et.minute)
    keep = (mins >= OPEN) & (mins < 960) & (np.asarray(et.dayofweek) < 5)
    t = t15[keep].copy()
    et = et[keep]
    t["tod"] = mins[keep]
    t["date"] = et.tz_localize(None).normalize()
    g = t.groupby("date")
    first_tod = g["tod"].transform("min")
    t["day_open"] = g["Open"].transform("first").where(first_tod == OPEN)
    days = g.agg(close=("Close", "last"), high=("High", "max"), low=("Low", "min"), last_tod=("tod", "max"))
    days["prev_close"] = days["close"].shift(1)
    # daily ATR and prior-day range from daily bars, known before today's open
    atr_d = ind.atr(d1).shift(1)
    pdh, pdl = d1["High"].shift(1), d1["Low"].shift(1)
    days["atr_d"] = atr_d.reindex(days.index)
    days["pdh"], days["pdl"] = pdh.reindex(days.index), pdl.reindex(days.index)
    t = t.join(days[["prev_close", "atr_d", "pdh", "pdl"]], on="date")
    c = t["Close"]
    # noise band: mean |close / open - 1| at this time of day over the previous 14 sessions
    mv = (c / t["day_open"] - 1).abs()
    wide = pd.DataFrame({"date": t["date"], "tod": t["tod"], "v": mv}).pivot_table(index="date", columns="tod", values="v")
    sig = wide.shift(1).rolling(BASE_DAYS, min_periods=10).mean()
    sl = sig.stack().rename("sigma")
    t = t.join(sl, on=["date", "tod"])
    tp = (t["High"] + t["Low"] + c) / 3
    pv = (tp * t["Volume"]).groupby(t["date"]).cumsum()
    cv = t["Volume"].groupby(t["date"]).cumsum()
    t["vwap"] = (pv / cv).where(cv > 0)
    up = np.maximum(t["day_open"], t["prev_close"]) * (1 + t["sigma"])
    lo = np.minimum(t["day_open"], t["prev_close"]) * (1 - t["sigma"])
    t["noise_pos"] = (c / t["day_open"] - 1) / t["sigma"]
    t["outside"] = np.where((c > up) & (c > t["vwap"]), 1.0, np.where((c < lo) & (c < t["vwap"]), -1.0, 0.0))
    t.loc[t["sigma"].isna() | t["vwap"].isna(), "outside"] = np.nan
    # opening bar volume vs the previous 14 sessions
    ov = t[t["tod"] == OPEN].set_index("date")["Volume"]
    orv = (ov / ov.shift(1).rolling(BASE_DAYS, min_periods=10).mean()).where(ov.shift(1).rolling(BASE_DAYS, min_periods=10).mean() > 0)
    days["open_rvol"] = orv.reindex(days.index)
    # 30-minute opening range and the first half-hour return
    o30 = t[t["tod"] < OR_END].groupby("date").agg(orh=("High", "max"), orl=("Low", "min"), n=("tod", "size"))
    c945 = t[t["tod"] == OR_END - 15].set_index("date")["Close"]
    days = days.join(o30)
    days.loc[days["n"] != 2, ["orh", "orl"]] = np.nan
    days["r1"] = c945.reindex(days.index) / days["prev_close"] - 1
    days["day_open"] = t.groupby("date")["day_open"].first()
    t = t.join(days[["open_rvol", "orh", "orl", "r1"]], on="date")
    after_or = t["tod"] >= OR_END - 15          # the 09:45 bar closes at 10:00: the range is known from then
    t.loc[~after_or, ["r1", "orh", "orl"]] = np.nan
    t["above_orh"] = (c > t["orh"]).astype(float).where(t["tod"] >= OR_END)
    t["below_orl"] = (c < t["orl"]).astype(float).where(t["tod"] >= OR_END)
    t["above_vwap"] = (c > t["vwap"]).astype(float).where(t["vwap"].notna())
    t["upv"] = t["Volume"].where(c > t["Open"], 0.0).groupby(t["date"]).cumsum()
    t["dnv"] = t["Volume"].where(c < t["Open"], 0.0).groupby(t["date"]).cumsum()
    t["ret_open"] = c / t["day_open"] - 1
    same = t["date"].eq(t["date"].shift(4))
    t["ret_1h"] = (c / c.shift(4) - 1).where(same)
    # per-day features at 10:00 and the trend-day label (from the full day: used only as a training label for later quarters)
    rng = days["high"] - days["low"]
    days["or_w"] = (days["orh"] - days["orl"]) / days["atr_d"]
    days["gap"] = (days["day_open"] - days["prev_close"]) / days["atr_d"]
    days["open_pdr"] = np.clip(2 * (days["day_open"] - days["pdl"]) / (days["pdh"] - days["pdl"]) - 1, -3, 3)
    loc = (days["close"] - days["low"]) / rng
    days["trend_day"] = (((loc >= 0.8) | (loc <= 0.2)) & (rng >= days["atr_d"])).astype(float).where(rng > 0)
    days.loc[days["last_tod"] < 945, "trend_day"] = np.nan  # half days / missing bars: no label
    t = t.join(days[["or_w", "gap", "open_pdr"]], on="date")
    return t, days


def trend_model(days_all: pd.DataFrame) -> pd.Series:
    """P(trend day) for each (symbol, date), from a logistic model refitted each quarter on earlier days only."""
    from .factorlab import _std, fit_logit, predict
    X_cols = ["or_w", "log_rvol", "gap_abs", "open_pdr_abs"]
    d = days_all.copy()
    d["log_rvol"] = np.log(d["open_rvol"].clip(lower=0.05))
    d["gap_abs"] = d["gap"].abs()
    d["open_pdr_abs"] = d["open_pdr"].abs()
    q = d["date"].dt.to_period("Q")
    out = pd.Series(np.nan, index=d.index)
    for qq in sorted(q.unique())[2:]:
        start = qq.start_time
        tr = d[(d["date"] < start - pd.Timedelta(days=1)) & d["trend_day"].notna()].dropna(subset=X_cols)
        te = d[q == qq]
        if len(tr) < 500 or not len(te):
            continue
        A, B = _std(tr[X_cols].to_numpy(float), te[X_cols].to_numpy(float))
        w = fit_logit(A, tr["trend_day"].to_numpy(float))
        p = predict(w, B)
        p[te[X_cols].isna().any(axis=1).to_numpy()] = np.nan
        out.loc[te.index] = p
    return out


def _events_days() -> dict:
    from .run import _events
    ev = _events()
    days = sorted({pd.Timestamp(e["ts_utc"]).tz_convert(ET).tz_localize(None).normalize() for e in ev
                   if e.get("kind") == "fomc" or "CPI" in str(e.get("name", "")).upper() or "CONSUMER PRICE" in str(e.get("name", "")).upper()})
    first = min((pd.Timestamp(e["ts_utc"]).tz_convert(ET).tz_localize(None).normalize() for e in ev if e.get("kind") in ("fomc", "economic")), default=None)
    return {"days": set(days), "first": first}


def _daily_context() -> pd.DataFrame:
    vix, v3, tnx, dxy, qqq = (_daily(s) for s in ("^VIX", "^VIX3M", "^TNX", "DX-Y.NYB", "QQQ"))
    out = pd.DataFrame(index=vix.index)
    out["vix_term"] = vix["Close"] / v3["Close"].reindex(vix.index)
    out["vix_chg5"] = vix["Close"] / vix["Close"].shift(5) - 1
    rv = np.log(qqq["Close"]).diff().rolling(20).std() * np.sqrt(252) * 100
    out["rv_minus_iv"] = rv.reindex(vix.index) - vix["Close"]
    out["tnx_dir"] = -np.sign(tnx["Close"] - tnx["Close"].shift(5)).reindex(vix.index)
    out["dxy_dir"] = -np.sign(dxy["Close"] - dxy["Close"].shift(5)).reindex(vix.index)
    return out.shift(1)  # each date gets the PREVIOUS session's values


def _third_friday(d: pd.Timestamp) -> bool:
    return d.dayofweek == 4 and 15 <= d.day <= 21


def build(symbols: list, log=print) -> dict:
    """Panels for every market in the trades, QQQ and the sector ETFs, breadth across the stocks, P(trend day)."""
    need = sorted(set(symbols) | {"QQQ", "SMH", "XLK"} | {s for s in ed.UNIVERSES["all"] if s not in NON_STOCKS})
    panels, days = {}, []
    for i, s in enumerate(need, 1):
        try:
            p, d = panel(_store_15m(s), _daily(s))
        except Exception as e:
            log(f"  {s}: {type(e).__name__}: {e}"[:160])
            continue
        if len(p):
            panels[s] = p
            days.append(d.assign(symbol=s).reset_index().rename(columns={"index": "date"}))
        if i % 15 == 0:
            log(f"  panels: {i} of {len(need)}")
    stocks = [s for s in panels if s not in NON_STOCKS]
    rows = pd.concat([panels[s][["above_vwap", "above_orh", "below_orl", "upv", "dnv", "date"]].assign(symbol=s) for s in stocks])
    g = rows.groupby(level=0)
    breadth = pd.DataFrame({"b_vwap": g["above_vwap"].mean(), "b_or": g["above_orh"].mean() - g["below_orl"].mean(),
                            "b_vol": np.log(g["upv"].sum().clip(lower=1) / g["dnv"].sum().clip(lower=1)), "b_n": g["above_vwap"].count()})
    breadth = breadth[breadth["b_n"] >= 10]
    dd = pd.concat(days, ignore_index=True)
    dd["date"] = pd.to_datetime(dd["date"])
    dd["p_trend"] = trend_model(dd)
    st = dd[~dd["symbol"].isin(NON_STOCKS)]
    dd["rvol_rank"] = st.groupby("date")["open_rvol"].rank(pct=True).reindex(dd.index)
    return {"panels": panels, "breadth": breadth, "days": dd.set_index(["symbol", "date"]), "ctx": _daily_context(), "events": _events_days()}


def trade_readings(trades: pd.DataFrame, b: dict | None = None, log=print) -> pd.DataFrame:
    """The pre-registered new readings for each trade (rows aligned with `trades`), signed by side where directional."""
    b = b or build(sorted(trades["symbol"].unique()), log)
    P, br, D, cx, ev = b["panels"], b["breadth"], b["days"], b["ctx"], b["events"]
    out = []
    for r in trades.itertuples(index=False):
        at = pd.Timestamp(r.as_of)
        bar = at - pd.Timedelta(minutes=15)
        s = 1.0 if r.side == "long" else -1.0
        date = bar.tz_convert(ET).tz_localize(None).normalize()
        f = {}
        p = P.get(r.symbol)
        row = p.loc[bar] if p is not None and bar in p.index else None
        q = P["QQQ"].loc[bar] if bar in P["QQQ"].index else None
        sec = P["SMH" if r.symbol in SEMIS else "XLK"]
        sq = sec.loc[bar] if bar in sec.index else None
        day = D.loc[(r.symbol, date)] if (r.symbol, date) in D.index else None
        val = lambda x: None if x is None or pd.isna(x) else float(x)  # noqa: E731
        f["new/opening RVOL 15m"] = val(row["open_rvol"]) if row is not None else None
        f["new/opening RVOL rank"] = val(day["rvol_rank"]) if day is not None and row is not None else None
        f["new/noise band position"] = None if row is None or val(row["noise_pos"]) is None else s * float(row["noise_pos"])
        f["new/outside noise band with VWAP"] = None if row is None or val(row["outside"]) is None else s * float(row["outside"])
        f["new/first half-hour return (own)"] = None if row is None or val(row["r1"]) is None else s * 100 * float(row["r1"])
        f["new/first half-hour return (QQQ)"] = None if q is None or val(q["r1"]) is None else s * 100 * float(q["r1"])
        known10 = row is not None and val(row["r1"]) is not None
        f["new/P(trend day)"] = val(day["p_trend"]) if day is not None and known10 else None
        f["new/opening range width (daily ATRs)"] = val(row["or_w"]) if known10 else None
        g = val(row["gap"]) if row is not None else None
        f["new/gap (daily ATRs)"] = None if g is None else s * g
        f["new/gap size (daily ATRs)"] = None if g is None else abs(g)
        op = val(row["open_pdr"]) if row is not None else None
        f["new/open vs prior-day range"] = None if op is None else s * op
        stock = r.symbol not in NON_STOCKS
        ro, qo = (val(row["ret_open"]) if row is not None else None), (val(q["ret_open"]) if q is not None else None)
        f["new/RS vs QQQ since the open"] = s * 100 * (ro - qo) if stock and ro is not None and qo is not None else None
        rh, qh = (val(row["ret_1h"]) if row is not None else None), (val(q["ret_1h"]) if q is not None else None)
        f["new/RS vs QQQ last hour"] = s * 100 * (rh - qh) if stock and rh is not None and qh is not None else None
        so = val(sq["ret_open"]) if sq is not None else None
        f["new/RS vs sector since the open"] = s * 100 * (ro - so) if stock and ro is not None and so is not None else None
        bb = br.loc[bar] if bar in br.index else None
        f["new/breadth above VWAP"] = None if bb is None or val(bb["b_vwap"]) is None else s * (float(bb["b_vwap"]) - 0.5)
        f["new/breadth vs opening range"] = None if bb is None or val(bb["b_or"]) is None else s * float(bb["b_or"])
        f["new/up/down volume ratio"] = None if bb is None or val(bb["b_vol"]) is None else s * float(bb["b_vol"])
        f["new/day of week"] = float(date.dayofweek)
        f["new/monthly options expiry"] = float(_third_friday(date))
        f["new/FOMC or CPI day"] = None if ev["first"] is None or date < ev["first"] else float(date in ev["days"])
        c = cx.loc[date] if date in cx.index else None
        f["new/VIX term structure"] = val(c["vix_term"]) if c is not None else None
        f["new/VIX change (5 days)"] = val(c["vix_chg5"]) if c is not None else None
        f["new/realised minus implied vol"] = val(c["rv_minus_iv"]) if c is not None else None
        f["new/yields 5-day direction"] = None if c is None or val(c["tnx_dir"]) is None else s * float(c["tnx_dir"])
        f["new/dollar 5-day direction"] = None if c is None or val(c["dxy_dir"]) is None else s * float(c["dxy_dir"])
        out.append(f)
    return pd.DataFrame(out, index=trades.index)

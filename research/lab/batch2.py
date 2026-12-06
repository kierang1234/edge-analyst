"""Backtest lab batch 2 (research/lab/PREREG2.md): event, flow and cross-market strategies. Same order format as batch 1."""
from __future__ import annotations

import sqlite3
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
ETFS = {"QQQ", "SPY", "DIA", "IWM", "GLD", "SLV", "USO", "UNG", "HYG", "TLT", "XLK", "XLF", "XLE", "XLV", "XLI", "XLY", "XLP", "XLU",
        "XLB", "XLRE", "XLC", "SMH", "IEF", "SHY", "LQD", "EEM", "EFA", "FXI", "VXX", "UVXY", "TQQQ", "SQQQ", "RSP", "TIP", "GDX",
        "ARKK", "BNO", "CORN", "CPER", "DBA", "EWG", "EWJ", "EWU", "EWZ", "GDXJ", "IBB", "INDA", "ITB", "KRE", "OIH", "PALL", "PPLT",
        "SOYB", "TAN", "UGA", "VNQ", "WEAT", "XBI", "XHB", "XOP", "SPCX"}


@lru_cache(maxsize=4)
def _with(tf: str) -> tuple:
    con = sqlite3.connect(ROOT / "data" / "bars.db")
    syms = [r[0] for r in con.execute("select distinct symbol from bars where tf = ? and provider = 'alpaca'", (tf,))]
    return tuple(sorted(s for s in syms if s not in ETFS and not s.startswith("^") and "=" not in s))


def stocks15() -> list:
    return list(_with("15m"))


def stocks5() -> list:
    return list(_with("5m"))


# ---------------- batch 2 strategies (PREREG2.md) ----------------
# Imports below the universes so research.lab.edgar can import stocks15() without the harness's bar store.
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from research.harness import data as D  # noqa: E402
from research.harness import helpers as H  # noqa: E402
from research.lab.strategies import BIG, EOD, EOD5, INTRA8, US4, arr, days, r_targets  # noqa: E402

NY = "America/New_York"
FEATS = ROOT / "data" / "lab_b2_feats.pkl"


# ---- external data, each behind one function so the tests can swap in synthetic tables ----

@lru_cache(maxsize=1)
def edgar() -> pd.DataFrame:
    from research.lab.edgar import events
    e = events()
    e["accepted"] = pd.to_datetime(e["accepted"], utc=True)
    e["items"] = e["items"].fillna("").astype(str)
    return e


def events_for(sym: str, kind: str) -> pd.Series:
    """Acceptance times (UTC) of one stock's events: kind '2.02' / '1.01' / ... (8-K items) or '13D' (new SC 13D only)."""
    e = edgar()
    e = e[e["symbol"] == sym]
    if kind == "13D":
        e = e[e["form"].isin(["SC 13D", "SCHEDULE 13D"])]
    else:
        e = e[(e["form"] == "8-K") & e["items"].str.split(",").map(lambda xs: kind in [x.strip() for x in xs])]
    return e["accepted"].sort_values().reset_index(drop=True)


@lru_cache(maxsize=1)
def quality() -> pd.DataFrame:
    from research.lab.edgar import quality as q
    return q()


@lru_cache(maxsize=1)
def finra() -> pd.DataFrame:
    from research.lab.finra import load
    return load()


def reaction_dates(acc: pd.Series) -> list:
    """Reaction session's calendar date for each acceptance: before 09:30 New York counts as that day, at or after 09:30 the next
    day (weekends and holidays roll forward to the frame's next session when the dates are matched)."""
    out = []
    for t in acc:
        ny = t.tz_convert(NY)
        d = pd.Timestamp(ny.date())
        out.append(d if ny.hour * 60 + ny.minute < 570 else d + pd.Timedelta(days=1))
    return out


def _naive(idx) -> pd.DatetimeIndex:
    return idx.tz_localize(None) if idx.tz is not None else idx


def session_index(df: pd.DataFrame, dates: list, max_gap: int = 5) -> list:
    """Daily frame position of the first session on or after each date (None if the data has a gap of more than max_gap days)."""
    ix = _naive(df.index)
    out = []
    for d in dates:
        k = int(ix.searchsorted(d))
        out.append(k if k < len(ix) and (ix[k] - d).days <= max_gap else None)
    return out


# ---- M53 PEAD, short hold (us_large, daily) ----

def _quality_ok(sym: str, day: pd.Timestamp) -> bool:
    q = quality()
    q = q[(q["symbol"] == sym) & (pd.to_datetime(q["filed"]) < day)]
    if q.empty:
        return False
    r = q.sort_values("filed").iloc[-1]
    return bool(pd.notna(r["gp_assets"]) and r["gp_assets"] >= 0.25 and pd.notna(r["fcf"]) and r["fcf"] > 0)


def M53(df, v, sym):
    o, h, l, c = arr(df, "Open", "High", "Low", "Close")
    g = float(v["g"]) / 100
    out = []
    for r in sorted({k for k in session_index(df, reaction_dates(events_for(sym, "2.02"))) if k}):
        if r + 1 >= len(df) or h[r] <= l[r]:
            continue
        gap = o[r] / c[r - 1] - 1
        pos = (c[r] - l[r]) / (h[r] - l[r])
        sd = 1 if gap >= g and pos >= 0.75 else -1 if gap <= -g and pos <= 0.25 else 0
        if not sd:
            continue
        if v["quality"] == "on" and not _quality_ok(sym, _naive(df.index)[r]):
            continue
        out.append({"i": r, "side": sd, "stop": l[r] if sd > 0 else h[r], "exit_close_at": r + int(v["hold"])})
    return out


# ---- M76 SC 13D (us_large, daily) ----

def M76(df, v, sym):
    a = df["atr"].to_numpy(float)
    out = []
    for r in sorted({k for k in session_index(df, reaction_dates(events_for(sym, "13D"))) if k}):
        i = r - 1  # the completed session before the reaction session; the filing is public before r's open
        if i < 1 or not np.isfinite(a[i]):
            continue
        out.append({"i": i, "side": 1, "stop_dist": 2 * a[i], "exit_close_at": r + int(v["hold"]) - 1})
    return out


# ---- intraday event helpers ----

def _reaction_day_pos(df, acc: pd.Series) -> dict:
    """{position list of the reaction session's bars} keyed by its date, for an intraday frame."""
    dd = days(df)
    keys = np.array(list(dd), dtype="datetime64[ns]")
    out = {}
    for d in reaction_dates(acc):
        k = int(np.searchsorted(keys, np.datetime64(d)))
        if k < len(keys) and (pd.Timestamp(keys[k]) - d).days <= 5:
            out[pd.Timestamp(keys[k])] = dd[pd.Timestamp(keys[k])]
    return out


# ---- M54 earnings gap fade (stocks15, 15m) ----

def M54(df, v, sym):
    o, h, l, c = arr(df, "Open", "High", "Low", "Close")
    tod = df["tod"].to_numpy()
    pc, pdh, pdl = arr(df, "prev_close", "pdh", "pdl")
    a = df["atr_bar"].to_numpy(float)
    end = H.session_exit(df, EOD)
    g = float(v["g"]) / 100
    out = []
    for _, pos in _reaction_day_pos(df, events_for(sym, "2.02")).items():
        if len(pos) < 3 or tod[pos[0]] != 570 or tod[pos[1]] != 585 or not np.isfinite(pc[pos[0]]):
            continue
        f, i = pos[0], pos[1]
        gap = o[f] / pc[f] - 1
        if gap >= g and c[i] < pdh[i]:
            sd = -1
        elif gap <= -g and c[i] > pdl[i]:
            sd = 1
        else:
            continue
        if v["stop"] == "extreme":
            od = {"stop": h[f:i + 1].max() if sd < 0 else l[f:i + 1].min()}
        else:  # reading: "1 ATR" in a 15m rule is the 15m ATR, as in batch 1 (L64)
            if not np.isfinite(a[i]):
                continue
            od = {"stop_dist": a[i]}
        out.append({"i": int(i), "side": sd, "target_px": float(pc[f]), "exit_close_at": int(end[i]), **od})
    return out


# ---- M71 8-K item reaction (stocks15, 15m) ----

def _next_session_end(df, end):
    """For each bar, the session-exit bar of the FOLLOWING session (or -1)."""
    dd = list(days(df).values())
    nxt = np.full(len(df), -1)
    for k in range(len(dd) - 1):
        nxt[dd[k]] = end[dd[k + 1][-1]]
    return nxt


def M71(df, v, sym):
    o, c = arr(df, "Open", "Close")
    tod = df["tod"].to_numpy()
    a, datr = df["atr_bar"].to_numpy(float), df["datr"].to_numpy(float)
    end = H.session_exit(df, EOD)
    nxt = _next_session_end(df, end) if v["hold"] == "2d" else None
    idx = df.index
    out = []
    for t in events_for(sym, str(v["item"])):
        m = t.tz_convert(NY)
        if not (570 <= m.hour * 60 + m.minute < 900):
            continue
        i = int(idx.searchsorted(t))  # first bar starting at or after the acceptance; it completes 15 minutes later
        if i >= len(df) or idx[i].tz_convert(NY).date() != m.date() or tod[i] > EOD - 15:
            continue
        sd = int(np.sign(c[i] - o[i]))
        if not sd:
            continue
        if v["hold"] == "eod":
            if np.isfinite(a[i]):
                out.append({"i": i, "side": sd, "stop_dist": a[i], "exit_close_at": int(end[i])})
        elif np.isfinite(datr[i]) and nxt[i] > 0:
            out.append({"i": i, "side": sd, "stop_dist": datr[i], "exit_close_at": int(nxt[i])})
    return out


# ---- M101 buyback blackout (QQQ, SPY, daily) ----

@lru_cache(maxsize=1)
def blackout_share() -> pd.Series:
    """Per calendar day: the share of the 30 large Nasdaq names inside [earnings - 30 days, earnings + 2 days]. Earnings = item 2.02
    reaction dates, treated as known in advance (companies announce them weeks ahead: an approximation). Denominator: the names
    with an item 2.02 filing within 120 days either side of the day (so a stock without filings yet doesn't count as 'open')."""
    dates = pd.date_range("2005-01-01", "2026-12-31")
    inside = pd.DataFrame(False, index=dates, columns=D.stocks())
    active = inside.copy()
    for s in D.stocks():
        for e in reaction_dates(events_for(s, "2.02")):
            inside.loc[e - pd.Timedelta(days=30):e + pd.Timedelta(days=2), s] = True
            active.loc[e - pd.Timedelta(days=120):e + pd.Timedelta(days=120), s] = True
    n = active.sum(axis=1)
    return (inside & active).sum(axis=1).div(n.where(n >= 10))


def M101(df, v, sym):
    a = df["atr"].to_numpy(float)
    sh = blackout_share().reindex(_naive(df.index)).to_numpy(float)
    out = []
    for r in range(1, len(df)):
        if np.isfinite(sh[r]) and sh[r] <= float(v["x"]) and np.isfinite(a[r - 1]):
            out.append({"i": r - 1, "side": 1, "stop_dist": a[r - 1], "exit_close_at": r, "after_exit_ok": True})
    return out


# ---- M68 FINRA short-volume ratio (stocks, daily) ----

def M68(df, v, sym):
    f = finra()
    f = f[f["symbol"] == sym]
    if f.empty:
        return []
    ratio = (f["short"] / f["total"].where(f["total"] > 0)).set_axis(pd.to_datetime(f["date"])).sort_index()
    ratio = ratio[~ratio.index.duplicated()]
    hi = ratio.rolling(252, min_periods=252).quantile(0.95).shift(1)
    lo = ratio.rolling(252, min_periods=252).quantile(0.05).shift(1)
    sig = pd.Series(np.where(ratio > hi, 1, np.where(ratio < lo, -1, 0)), index=ratio.index)
    s = sig.reindex(_naive(df.index)).fillna(0).to_numpy()
    a = df["atr"].to_numpy(float)
    sgn = -1 if v["mode"] == "contrarian" else 1  # contrarian: long after a top-5% day
    hold = int(v["hold"])
    return [{"i": i, "side": int(sgn * s[i]), "stop_dist": 2 * a[i], "exit_close_at": i + hold, "after_exit_ok": True}
            for i in np.flatnonzero(s) if np.isfinite(a[i]) and i + 1 < len(df)]


# ---- M2 ORB on stocks in play (stocks5, 5m) ----

def M2(df, v, sym):
    o, h, l, c = arr(df, "Open", "High", "Low", "Close")
    tod = df["tod"].to_numpy()
    pc, rv = df["prev_close"].to_numpy(float), df["rvol"].to_numpy(float)
    end = H.session_exit(df, EOD5)
    out = []
    for _, pos in days(df).items():
        f = pos[0]
        if tod[f] != 570 or not np.isfinite(pc[f]) or abs(o[f] / pc[f] - 1) < 0.01 or not rv[f] >= float(v["r"]) or c[f] == o[f]:
            continue
        upto = pos[tod[pos] < 630]  # the stop order rests until 10:30
        if len(upto) < 2:
            continue
        if c[f] > o[f]:
            od = {"entry_long": h[f], "stop_long": l[f], "entry_short": -BIG, "stop_short": BIG}
        else:
            od = {"entry_long": BIG, "stop_long": -BIG, "entry_short": l[f], "stop_short": h[f]}
        out.append({"i": int(f), "type": "oco", "valid_until": int(upto[-1]), "side": 1 if c[f] > o[f] else -1, **od,
                    "exit_close_at": int(end[f]), "targets": r_targets(v["exit"])})
    return out


# ---- shared 15m features of the stocks (M56 relative strength, M89 breadth) ----

def _stock_feats(sym: str) -> pd.DataFrame:
    df = D.intraday(sym, "15m", "alpaca")
    if df.empty:
        return pd.DataFrame()
    cum = df.groupby("date")["Volume"].cumsum()
    b645 = df[df["tod"] == 645]
    cv = pd.Series(cum[b645.index].to_numpy(float), index=b645["date"].to_numpy())
    base = cv.rolling(20, min_periods=10).mean().shift(1)
    b615 = df[df["tod"] == 615]
    above = pd.Series((b615["Close"] > b615["vwap"]).to_numpy(), index=b615["date"].to_numpy())
    return pd.DataFrame({"ret1045": pd.Series((b645["Close"] / b645["day_open"] - 1).to_numpy(), index=b645["date"].to_numpy()),
                         "rvol1045": cv / base, "above1015": above.astype(float)})


@lru_cache(maxsize=1)
def feats() -> dict:
    """{feature: DataFrame date x symbol} for stocks15 + QQQ. Built once and kept in data/lab_b2_feats.pkl (gitignored)."""
    if FEATS.exists():
        return pd.read_pickle(FEATS)
    parts = {}
    for s in stocks15() + ["QQQ"]:
        f = _stock_feats(s)
        if len(f):
            parts[s] = f
        D.intraday.cache_clear()
    out = {k: pd.DataFrame({s: f[k] for s, f in parts.items()}).sort_index() for k in ("ret1045", "rvol1045", "above1015")}
    pd.to_pickle(out, FEATS)
    return out


def M56(df, v, sym):
    F = feats()
    q = F["ret1045"].get("QQQ")
    if q is None or sym not in F["ret1045"]:
        return []
    ret, rv = F["ret1045"].drop(columns=["QQQ"]), F["rvol1045"].drop(columns=["QQQ"], errors="ignore")
    n = int(v["n"])
    l = df["Low"].to_numpy(float)
    tod = df["tod"].to_numpy()
    end = H.session_exit(df, EOD)
    nxt = _next_session_end(df, end) if v["exit"] == "next" else None
    out = []
    for d, pos in days(df).items():
        if d not in q.index or not q[d] <= -0.01:
            continue
        r = ret.loc[d]
        ok = r[(r > 0) & (rv.loc[d].reindex(r.index) >= 1.5)].sort_values(ascending=False)
        if sym not in ok.index[:n]:
            continue
        hit = pos[tod[pos] == 645]
        if not len(hit):
            continue
        i = int(hit[0])
        ex = int(end[i]) if v["exit"] == "eod" else int(nxt[i])
        if ex > i:
            out.append({"i": i, "side": 1, "stop": float(l[pos[0]:i + 1].min()), "exit_close_at": ex})
    return out


# ---- M89 breadth (QQQ, 15m) ----

@lru_cache(maxsize=4096)
def _members(d):
    from quantscreen.data.n100_history import members
    return members(d)


@lru_cache(maxsize=1)
def breadth() -> pd.Series:
    """Share of point-in-time Nasdaq-100 members (those in the bar store) above their session VWAP at the 10:15 bar's close."""
    ab = feats()["above1015"].drop(columns=["QQQ"], errors="ignore")
    out = {}
    for d, row in ab.iterrows():
        m = _members(pd.Timestamp(d).date())
        if not m:
            continue
        x = row.reindex(sorted(set(m) & set(row.index))).dropna()
        if len(x) >= 20:
            out[pd.Timestamp(d)] = float(x.mean())
    return pd.Series(out).sort_index()


def M89(df, v, sym):
    b = breadth()
    a = df["atr_bar"].to_numpy(float)
    tod = df["tod"].to_numpy()
    end = H.session_exit(df, EOD)
    th = float(v["b"])
    out = []
    for d, pos in days(df).items():
        if d not in b.index:
            continue
        hit = pos[tod[pos] == 615]
        if not len(hit) or not np.isfinite(a[hit[0]]):
            continue
        sd = 1 if b[d] >= th else -1 if b[d] <= 1 - th else 0
        if sd:
            i = int(hit[0])
            out.append({"i": i, "side": sd, "stop_dist": float(v["s"]) * a[i], "exit_close_at": int(end[i])})
    return out


# ---- M90 lead-lag (QQQ, 5m) ----

LEADERS = ["NVDA", "MSFT", "AAPL", "AMZN"]


def _bar_ret(df):
    r = df["Close"].pct_change()
    r[df["date"] != df["date"].shift(1)] = np.nan  # no overnight returns
    return r


def leaders_ret() -> pd.Series:
    rs = [_bar_ret(D.intraday(s, "5m", "alpaca")) for s in LEADERS]
    return pd.concat(rs, axis=1).dropna().mean(axis=1)


def M90(df, v, sym):
    b = leaders_ret().reindex(df.index)
    q = _bar_ret(df)
    key = pd.DataFrame({"date": df["date"], "tod": df["tod"], "b": b})
    piv = key.pivot_table(index="date", columns="tod", values="b")
    mu, sdv = piv.rolling(20, min_periods=15).mean().shift(1), piv.rolling(20, min_periods=15).std().shift(1)
    m = pd.Series(list(zip(key["date"], key["tod"]))).map(mu.stack().to_dict()).to_numpy(float)
    s = pd.Series(list(zip(key["date"], key["tod"]))).map(sdv.stack().to_dict()).to_numpy(float)
    z = (b.to_numpy(float) - m) / s
    qq, bb = q.to_numpy(float), b.to_numpy(float)
    a = df["atr_bar"].to_numpy(float)
    tod = df["tod"].to_numpy()
    end = H.session_exit(df, EOD5)
    out = []
    for i in np.flatnonzero(np.isfinite(z) & (np.abs(z) >= float(v["z"]))):
        sd = int(np.sign(bb[i]))
        if not np.isfinite(qq[i]) or sd * qq[i] >= 0.5 * abs(bb[i]) or tod[i] >= EOD5 or not np.isfinite(a[i]):
            continue
        out.append({"i": int(i), "side": sd, "stop_dist": a[i], "max_bars": int(v["hold"]), "exit_close_at": int(end[i])})
    return out


def load_qqq_5m_2020(sym):
    df = D.intraday(sym, "5m", "alpaca")
    return df[df.index >= pd.Timestamp("2020-01-01", tz="UTC")]


# ---- M74 FOMC statement reaction (US4, 15m) ----

def M74(df, v, sym):
    from research.lab.fomc import load
    dec = set(load())
    o, h, l, c = arr(df, "Open", "High", "Low", "Close")
    tod = df["tod"].to_numpy()
    end = H.session_exit(df, EOD)
    out = []
    for d, pos in days(df).items():
        if d.date() not in dec:
            continue
        b0, b1 = pos[tod[pos] == 840], pos[tod[pos] == 855]
        if not len(b0) or not len(b1):
            continue
        i0, i1 = int(b0[0]), int(b1[0])
        sd = int(np.sign(c[i0] - o[i0]))
        if not sd:
            continue
        if v["mode"] == "follow":
            out.append({"i": i0, "side": sd, "stop": l[i0] if sd > 0 else h[i0], "exit_close_at": int(end[i0])})
        else:
            mid = (h[i0] + l[i0]) / 2
            if sd * (c[i1] - mid) < 0:  # the 14:15 bar closed back through the midpoint: trade the reversal from 14:30
                out.append({"i": i1, "side": -sd, "stop": h[i0] if sd > 0 else l[i0], "exit_close_at": int(end[i1])})
    return out


# ---- M63 absorption at key levels (intra8, 15m) ----

def M63(df, v, sym):
    o, h, l, c = arr(df, "Open", "High", "Low", "Close")
    a, rv = df["atr_bar"].to_numpy(float), df["rvol"].to_numpy(float)
    levels = [df["pdh"].to_numpy(float), df["pdl"].to_numpy(float), df["vwap"].to_numpy(float)]
    tod = df["tod"].to_numpy()
    end = H.session_exit(df, EOD)
    out = []
    for i in range(1, len(df)):
        if tod[i] >= EOD or not (rv[i] >= 3) or not np.isfinite(a[i - 1]) or h[i] - l[i] > 0.5 * a[i - 1]:
            continue
        for L in levels:
            if not np.isfinite(L[i]) or not (l[i] <= L[i] <= h[i]):
                continue
            if o[i] < L[i] and c[i] < L[i]:  # pushed up into the level from below and failed: short
                out.append({"i": i, "side": -1, "stop": h[i], "exit_close_at": int(end[i]), "targets": r_targets(v["exit"])})
                break
            if o[i] > L[i] and c[i] > L[i]:
                out.append({"i": i, "side": 1, "stop": l[i], "exit_close_at": int(end[i]), "targets": r_targets(v["exit"])})
                break
    return out


# ---- QQQ tape (M61, M62) ----

def tape15() -> pd.DataFrame:
    from research.lab.tape import load
    m = load("QQQ")
    if m.empty:
        return m
    m = m.drop(columns=["sym"], errors="ignore")
    return m.groupby(m.index.floor("15min")).sum()


def load_qqq_tape(sym):
    df = D.intraday(sym, "15m", "alpaca")
    t = tape15()
    df = df[df["date"].isin(pd.to_datetime(pd.Series(t.index.tz_convert(NY).date).unique()))].copy()
    return df.join(t[["buy", "sell", "large_buy", "large_sell"]], how="left").fillna({"buy": 0, "sell": 0, "large_buy": 0, "large_sell": 0})


def M61(df, v, sym):
    net = (df["large_buy"] - df["large_sell"]).to_numpy(float)
    g = pd.DataFrame({"d": df["date"].to_numpy(), "x": net, "x2": net ** 2})
    per = g.groupby("d").agg(s=("x", "sum"), s2=("x2", "sum"), n=("x", "size"))
    roll = per.rolling(20, min_periods=20).sum().shift(1)  # the previous 20 sessions' bars, never today's
    mu = roll["s"] / roll["n"]
    sd = np.sqrt((roll["s2"] / roll["n"] - mu ** 2).clip(lower=0))
    z = (net - df["date"].map(mu).to_numpy(float)) / df["date"].map(sd).to_numpy(float)
    a = df["atr_bar"].to_numpy(float)
    tod = df["tod"].to_numpy()
    end = H.session_exit(df, EOD)
    return [{"i": int(i), "side": int(np.sign(net[i])), "stop_dist": 1.5 * a[i], "max_bars": int(v["hold"]), "exit_close_at": int(end[i])}
            for i in np.flatnonzero(np.isfinite(z) & (np.abs(z) >= float(v["z"])))
            if tod[i] < EOD and np.isfinite(a[i]) and net[i] != 0]


def M62(df, v, sym):
    h, l, c = arr(df, "High", "Low", "Close")
    a = df["atr_bar"].to_numpy(float)
    tod = df["tod"].to_numpy()
    cvd = (df["buy"] - df["sell"]).groupby(df["date"]).cumsum().to_numpy(float)
    end = H.session_exit(df, EOD)
    out = []
    for _, pos in days(df).items():
        for k in range(1, len(pos)):
            i = int(pos[k])
            if tod[i] < 600 or tod[i] >= EOD:  # reading: "after 10:00" = bars starting 10:00 or later
                continue
            prev = pos[:k]
            for sd in (1, -1):
                ext = prev[np.argmax(h[prev])] if sd > 0 else prev[np.argmin(l[prev])]
                new = c[i] > h[ext] if sd > 0 else c[i] < l[ext]
                if not new:
                    continue
                if v["mode"] == "fade" and sd * (cvd[i] - cvd[ext]) < 0:
                    stop = max(h[prev].max(), h[i]) if sd > 0 else min(l[prev].min(), l[i])
                    out.append({"i": i, "side": -sd, "stop": stop, "exit_close_at": int(end[i]), "targets": r_targets(v["exit"])})
                elif v["mode"] == "confirm" and sd * (cvd[i] - (cvd[prev].max() if sd > 0 else cvd[prev].min())) > 0 and np.isfinite(a[i]):
                    out.append({"i": i, "side": sd, "stop_dist": a[i], "exit_close_at": int(end[i]), "targets": r_targets(v["exit"])})
    return out


# ---------------- the registry ----------------

def S(id_, cat, name, tf, syms, params, fn, oos=None, load=None, stocks=False, markets=None):
    return {"id": id_, "cat": cat, "name": name, "tf": tf, "syms": syms, "params": params, "fn": fn, "cross": None, "oos": oos,
            "load": load, "stocks": stocks, "markets": markets}


LARGE = "us_large (346 stocks, today's liquid names: survivorship-biased)"
S15 = "stocks with Alpaca 15m bars (today's names: survivorship-biased)"

STRATS = [
    S("M53", "53", "PEAD short hold (earnings gap + strong close)", "1d", D.us_large, {"g": [3, 5], "hold": [2, 5], "quality": ["off", "on"]},
      M53, stocks=True, markets=LARGE),
    S("M54", "54", "Earnings gap fade", "15m", stocks15, {"g": [5, 8], "stop": ["extreme", "atr"]}, M54, stocks=True, markets=S15),
    S("M71", "71", "8-K item reaction", "15m", stocks15, {"item": ["1.01", "2.02", "5.02", "8.01"], "hold": ["eod", "2d"]}, M71,
      stocks=True, markets=S15),
    S("M76", "76", "SC 13D filings", "1d", D.us_large, {"hold": [1, 3, 5]}, M76, stocks=True, markets=LARGE),
    S("M101", "101", "Buyback-blackout regime", "1d", ["QQQ", "SPY"], {"x": [0.3, 0.5]}, M101),
    S("M68", "68", "FINRA short-volume ratio", "1d", "stocks", {"mode": ["contrarian", "follow"], "hold": [1, 5]}, M68, oos="2023-01-01"),
    S("M2", "2", "ORB on stocks in play", "5m", stocks5, {"r": [2, 3], "exit": ["eod", "2R"]}, M2, stocks=True,
      markets="stocks with Alpaca 5m bars, 2020 on (today's names: survivorship-biased)"),
    S("M56", "56", "Relative strength on weak days", "15m", stocks15, {"n": [3, 5], "exit": ["eod", "next"]}, M56, stocks=True, markets=S15),
    S("M89", "89", "Breadth (Nasdaq-100 above VWAP)", "15m", ["QQQ"], {"b": [0.6, 0.7], "s": [1, 2]}, M89),
    S("M90", "90", "Lead-lag (mega-caps lead QQQ)", "5m", ["QQQ"], {"z": [2, 3], "hold": [1, 3]}, M90, load=load_qqq_5m_2020),
    S("M74", "74", "FOMC statement reaction", "15m", US4, {"mode": ["follow", "fade"]}, M74),
    S("M63", "63", "Absorption at key levels", "15m", INTRA8, {"exit": ["2R", "eod"]}, M63),
    S("M61", "61", "Large-print imbalance (QQQ tape)", "15m", ["QQQ"], {"z": [2, 3], "hold": [2, 8]}, M61, oos="2025-01-01",
      load=load_qqq_tape, markets="QQQ, 2024-2026 tape only (short)"),
    S("M62", "62", "CVD divergence / confirmation (QQQ tape)", "15m", ["QQQ"], {"mode": ["fade", "confirm"], "exit": ["2R", "eod"]}, M62,
      oos="2025-01-01", load=load_qqq_tape, markets="QQQ, 2024-2026 tape only (short)"),
]

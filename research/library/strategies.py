"""Strategy library A-S as written in research/library/PREREG.md (committed before this file). Each strategy's `fn(sym, v)` returns
(frame, orders) for research.harness.sim. Signals use completed bars and items public by the signal bar's close only.
Pair / cross strategies take a tuple key and return the traded market's frame."""
from __future__ import annotations

import itertools

import numpy as np
import pandas as pd

from quantscreen.lib.features.cross import catch_up_rate
from quantscreen.lib.features.events import surprise_percentile
from research.library import common as C
from research.library.fetch import n100

DAY = pd.Timedelta(days=1)


def _arr(f):
    return (f[k].to_numpy(float) for k in ("Open", "High", "Low", "Close"))


def _days(f):
    d = f["date"].to_numpy()
    u, first = np.unique(d, return_index=True)
    last = np.r_[first[1:] - 1, len(f) - 1]
    return list(zip(u, first, last))


def _utc(ts):
    return pd.Timestamp(ts).tz_convert("UTC") if pd.Timestamp(ts).tzinfo else pd.Timestamp(ts, tz="UTC")


def _close_time(f, i):
    """When bar i closed (UTC)."""
    return f.index[i] + pd.Timedelta(minutes=f.attrs.get("bar_min", 5))


def _session_open_utc(day) -> pd.Timestamp:
    return pd.Timestamp(day).tz_localize(None).normalize().tz_localize("America/New_York").replace(hour=9, minute=30).tz_convert("UTC")


def _prev_close_utc(day) -> pd.Timestamp:
    d = pd.Timestamp(day).normalize()
    prev = d - C.NYSE_BDAY
    return prev.tz_localize("America/New_York").replace(hour=16).tz_convert("UTC")


def _frame5(sym, keep_pre=False):
    f = C.intraday(sym, "5m", keep_pre)
    if f is None or f.empty:
        return f
    f = f.copy()
    f.attrs["bar_min"] = 5
    return f


def _earn(sym):
    e = C.cached("earnings").get(sym)
    if e is None or e.empty:
        return None
    e = e.dropna(subset=["surprise_pct"]).copy()
    e["pctile"] = surprise_percentile(e)
    return e


def _8k(sym, exclude_other=True):
    k = C.cached("eightk").get(sym)
    if k is None or k.empty:
        return None
    return k[k["type"] != "other"] if exclude_other else k


def _qqq_daily_up():
    d = C.daily("QQQ")
    return C.Before((d["Close"] > d["sma20"]).astype(float).where(d["sma20"].notna()))  # as of the previous session


# =============================================================== A. earnings gap continuation
def A(sym, v):
    f = _frame5(sym)
    e = _earn(sym)
    if f is None or f.empty or e is None:
        return f, []
    o, h, l, c = _arr(f)
    vw, rv, atr = f["vwap"].to_numpy(float), f["cum_rvol"].to_numpy(float), f["atr_bar"].to_numpy(float)
    eod = C.last_bar_by(f)
    up = _qqq_daily_up()
    out = []
    for day, s, t in _days(f):
        a, b = _prev_close_utc(day), _session_open_utc(day)
        ev = e[(e["public_utc"] >= a) & (e["public_utc"] < b)]  # a report AT the 16:00 close is after it
        if ev.empty:
            continue
        sur = float(ev["surprise_pct"].iloc[-1])
        pc = f["prev_close"].iloc[s]
        if not np.isfinite(pc):
            continue
        gap = (o[s] / pc - 1) * 100
        side = 1 if (sur > 0 and gap >= v["gap"]) else -1 if (sur < 0 and gap <= -v["gap"]) else 0
        if side == 0:
            continue
        if v["index"]:
            u = up.get(day)
            if not np.isfinite(u) or (u == 1) != (side > 0):
                continue
        orh, orl = h[s:s + 3].max(), l[s:s + 3].min()
        gap_lvl = pc + 0.5 * (o[s] - pc)
        pb_low = None
        for i in range(s + 3, min(t, eod[s]) + 1):
            if pb_low is None and (C.holds(l, h, c, i, vw[i], atr[i], side) or C.holds(l, h, c, i, gap_lvl, atr[i], side)):
                pb_low = l[i] if side > 0 else h[i]
            elif pb_low is not None:
                pb_low = min(pb_low, l[i]) if side > 0 else max(pb_low, h[i])
            if pb_low is not None and ((c[i] > orh) if side > 0 else (c[i] < orl)) and rv[i] >= v["rvol"]:
                if i < eod[s]:
                    out.append(C.order(i, side, pb_low, c[i], atr[i], exit_close_at=int(eod[s]), keep=("event",), event="earnings"))
                break
    return f, out


# =============================================================== C. news catalyst momentum
def Cn(sym, v):
    f = _frame5(sym)
    k = _8k(sym)
    if f is None or f.empty or k is None:
        return f, []
    o, h, l, c = _arr(f)
    vw, rv, atr = f["vwap"].to_numpy(float), f["cum_rvol"].to_numpy(float), f["atr_bar"].to_numpy(float)
    pmh, datr = f["pm_high"].to_numpy(float), f["datr"].to_numpy(float)
    eod = C.last_bar_by(f)
    pub = k["public_utc"]
    out = []
    for day, s, t in _days(f):
        a = _session_open_utc(day) - pd.Timedelta(minutes=v["age"])
        if not ((pub > a) & (pub <= _session_open_utc(day) + pd.Timedelta(hours=6.5))).any() or not np.isfinite(pmh[s]):
            continue
        stage, pb_hi, pb_lo = 0, None, None
        for i in range(s, min(t, eod[s]) + 1):
            if stage == 0 and c[i] > pmh[s]:
                stage = 1
                continue
            if stage == 1 and C.holds(l, h, c, i, vw[i], atr[i], 1):
                stage, pb_hi, pb_lo = 2, h[i], l[i]
                continue
            if stage == 2:
                if c[i] > pb_hi:
                    tclose = _close_time(f, i)
                    fresh = ((pub > tclose - pd.Timedelta(minutes=v["age"])) & (pub <= tclose)).any()
                    if fresh and rv[i] >= v["rvol"] and i < eod[s]:
                        stop = pb_lo
                        if np.isfinite(datr[s]) and c[i] - stop > 0.5 * datr[s]:
                            stop = c[i] - 0.5 * datr[s]
                        out.append(C.order(i, 1, stop, c[i], atr[i], targets=[(1.5, 0.5), (2.5, 0.5)], max_bars=18,
                                           exit_close_at=int(eod[s])))
                    break
                pb_lo = min(pb_lo, l[i])
    return f, out


# =============================================================== D. failed-news fade (short)
def Dn(sym, v):
    f = _frame5(sym)
    k = _8k(sym)
    if f is None or f.empty or k is None:
        return f, []
    o, h, l, c = _arr(f)
    vw, rv, atr = f["vwap"].to_numpy(float), f["cum_rvol"].to_numpy(float), f["atr_bar"].to_numpy(float)
    pmh = f["pm_high"].to_numpy(float)
    eod = C.last_bar_by(f)
    out = []
    for day, s, t in _days(f):
        pc = f["prev_close"].iloc[s]
        if not np.isfinite(pc) or not np.isfinite(pmh[s]) or (o[s] / pc - 1) * 100 < v["gap"]:
            continue
        if C.items_between(k, _prev_close_utc(day), _session_open_utc(day)).empty:
            continue
        sw_hi = None
        for i in range(s, min(t, eod[s]) + 1):
            if sw_hi is None:
                if C.swept(h, l, c, i, pmh[s], -1):
                    sw_hi = h[i]
                continue
            sw_hi = max(sw_hi, h[i])
            if c[i] < vw[i] and rv[i] >= v["rvol"]:
                if i < eod[s]:
                    t1, t2 = pc + 0.5 * (o[s] - pc), pc
                    out.append(C.order(i, -1, sw_hi, c[i], atr[i], targets=None, target_prices=[(t1, 0.5), (t2, 0.5)],
                                       exit_close_at=int(eod[s])))
                break
    return f, out


# =============================================================== E. post-earnings drift (1h)
def E(sym, v):
    f = C.hourly(sym)
    e = _earn(sym)
    if f is None or f.empty or e is None:
        return f, []
    f = f.copy()
    f.attrs["bar_min"] = 60
    o, h, l, c = _arr(f)
    atr = f["atr_bar"].to_numpy(float)
    days = _days(f)
    dates = np.array([d for d, _, _ in days])
    out = []
    for _, ev in e.dropna(subset=["pctile"]).iterrows():
        p = ev["pctile"]
        side = 1 if p >= 100 - v["p"] else -1 if (v["both"] and p <= v["p"]) else 0
        if side == 0:
            continue
        pub = ev["public_utc"]
        # day 1 = first session whose open is after the public time
        k = next((n for n, (d, s, t) in enumerate(days) if f.index[s] >= pub), None)
        if k is None or k + 2 >= len(days):
            continue
        _, s1, t1 = days[k]
        d1 = l[s1:t1 + 1].min() if side > 0 else h[s1:t1 + 1].max()
        s2, t3 = days[k + 1][1], days[k + 2][2]
        end = days[min(k + 5, len(days) - 1)][2]
        for j in range(s2, t3 + 1):
            if C.holds(l, h, c, j, d1, atr[j], side):
                i = C.bos_after(h, l, c, j, side, 6, t3)
                if i is not None and i < end:
                    stop = l[j:i + 1].min() if side > 0 else h[j:i + 1].max()
                    out.append(C.order(i, side, stop, c[i], atr[i], targets=[(3.0, 0.5)], be_after_t1=False,
                                       trail=2 * atr[i], exit_close_at=int(end)))
                break
    return f, out


# =============================================================== G. short squeeze (15m from 5m)
_SHARES = {}


def G(sym, v):
    f5 = _frame5(sym)
    si = C.cached("finra").get(sym)
    if f5 is None or f5.empty or si is None or si.empty:
        return f5, []
    f = C.resample(f5, 15)
    f.attrs["bar_min"] = 15
    k = _8k(sym, exclude_other=False)
    o, h, l, c = _arr(f)
    vw, rv, atr = f["vwap"].to_numpy(float), f["cum_rvol"].to_numpy(float), f["atr_bar"].to_numpy(float)
    eod = C.last_bar_by(f)
    end3 = C.sessions_later(f, 2)
    floats = (C.cached("shares").get(sym) or {}).get("float")
    out = []
    si = si.sort_values("public_utc")
    for day, s, t in _days(f):
        op = _session_open_utc(day)
        last = si[si["public_utc"] <= op]
        if last.empty:
            continue
        r = last.iloc[-1]
        if v["float"]:
            if not floats or r["short_qty"] / floats * 100 < 15:
                continue
        elif not (r["days_to_cover"] >= v["dtc"]):
            continue
        lvl = np.nanmax([f["pm_high"].iloc[s], f["h20"].iloc[s]])
        if not np.isfinite(lvl):
            continue
        for i in range(s, min(t, eod[s])):
            if c[i] > lvl and rv[i] >= 3:
                if v["catalyst"]:
                    tc = _close_time(f, i)
                    if k is None or C.items_between(k, tc - pd.Timedelta(hours=24), tc).empty:
                        break
                j = i + 1
                if j < eod[s] and l[j] >= vw[j]:
                    out.append(C.order(j, 1, c[j] - 1.5 * atr[j], c[j], atr[j], targets=[(2.0, 0.5)], be_after_t1=False,
                                       trail=2 * atr[j], exit_close_at=int(end3[j])))
                break
    return f, out


# =============================================================== H. analyst upgrade + RS
_HIT = {}


def _firm_table(horizon=5):
    """Every N100 rating change with its 5-session outcome and the time that outcome was known (pooled across stocks)."""
    if "t" in _HIT:
        return _HIT["t"]
    rows = []
    for sym, r in C.cached("ratings").items():
        if r is None or r.empty:
            continue
        d = C.daily(sym)
        if d.empty:
            continue
        idx = d.index if d.index.tz is not None else d.index.tz_localize("UTC")
        cl = d["Close"].to_numpy(float)
        for _, x in r.iterrows():
            up = x.get("action") in ("up", "init") or (x.get("pt_change_pct") or 0) > 0
            dn = x.get("action") == "down"
            side = 1 if up else -1 if dn else 0
            i = idx.searchsorted(x["public_utc"].normalize())
            if side == 0 or i == 0 or i + horizon >= len(idx):
                continue
            rows.append({"firm": x["firm"], "public_utc": x["public_utc"], "hit": float(np.sign(cl[i + horizon] / cl[i - 1] - 1) == side),
                         "known_utc": idx[i + horizon] + pd.Timedelta(hours=21)})
    t = pd.DataFrame(rows)
    _HIT["t"] = t
    return t


def H(sym, v):
    f = _frame5(sym)
    r = C.cached("ratings").get(sym)
    if f is None or f.empty or r is None or r.empty:
        return f, []
    q = _frame5("QQQ")
    qo = q["day_open"].reindex(f.index).to_numpy(float)
    qc = q["Close"].reindex(f.index).to_numpy(float)
    firms = _firm_table()
    o, h, l, c = _arr(f)
    atr = f["atr_bar"].to_numpy(float)
    eod = C.last_bar_by(f)
    end3 = C.sessions_later(f, 2)
    out = []
    for day, s, t in _days(f):
        op = _session_open_utc(day)
        ev = r[(r["public_utc"] == op)]
        ev = ev[(ev["action"] == "up") | (ev["pt_change_pct"].fillna(0) >= v["pt"])]
        if ev.empty:
            continue
        if v["firm"]:
            ok = False
            for fm in ev["firm"]:
                past = firms[(firms["firm"] == fm) & (firms["known_utc"] <= op)]
                if len(past) >= 20 and past["hit"].mean() * 100 >= v["hit"]:
                    ok = True
            if not ok:
                continue
        pc = f["prev_close"].iloc[s]
        if not np.isfinite(pc) or (c[s:s + 6] < pc).any():
            continue
        orh, orl = h[s:s + 6].max(), l[s:s + 6].min()
        for i in range(s + 6, min(t, eod[s])):
            if c[i] > orh and np.isfinite(qc[i]) and qc[i] >= qo[i]:
                out.append(C.order(i, 1, orl, c[i], atr[i], exit_close_at=int(end3[i])))
                break
    return f, out


# =============================================================== K. no-news gap fade
def K(sym, v):
    f = _frame5(sym)
    if f is None or f.empty:
        return f, []
    is_index = sym in ("QQQ", "SPY", "DIA", "IWM")
    thr = (0.75 if is_index else 2.5) * v["mult"]
    k = None if is_index else _8k(sym, exclude_other=False)
    ev = C.macro_events()
    ev_days = set(ev["t"].dt.tz_convert("America/New_York").dt.date)
    o, h, l, c = _arr(f)
    vw, atr = f["vwap"].to_numpy(float), f["atr_bar"].to_numpy(float)
    pmh, pml = f["pm_high"].to_numpy(float), f["pm_low"].to_numpy(float)
    eod = C.last_bar_by(f)
    out = []
    for day, s, t in _days(f):
        pc = f["prev_close"].iloc[s]
        if not np.isfinite(pc):
            continue
        gap = (o[s] / pc - 1) * 100
        if abs(gap) < thr:
            continue
        side = -1 if gap > 0 else 1  # fade
        if v["nonews"]:
            if is_index and pd.Timestamp(day).date() in ev_days:
                continue
            if not is_index and (k is None or not C.items_between(k, _session_open_utc(day) - pd.Timedelta(hours=18),
                                                                   _session_open_utc(day)).empty):
                continue
        ext_lvl = pmh[s] if gap > 0 else pml[s]
        if not np.isfinite(ext_lvl):
            continue
        sw = None
        for i in range(s, min(t, eod[s])):
            if sw is None:
                if i < s + 6 and C.swept(h, l, c, i, ext_lvl, side):
                    sw = h[i] if side < 0 else l[i]
                elif i >= s + 6:
                    break
                continue
            sw = max(sw, h[i]) if side < 0 else min(sw, l[i])
            if (c[i] < vw[i]) if side < 0 else (c[i] > vw[i]):
                ext = h[s:i + 1].max() if side < 0 else l[s:i + 1].min()
                if (pc - c[i]) * side > 0:
                    out.append(C.order(i, side, ext, c[i], atr[i], targets=None, target_px=pc, be_after_t1=False,
                                       exit_close_at=int(eod[s])))
                break
    return f, out


STOCK_INTRADAY = None  # filled below


# =============================================================== B / L. insider cluster (1h)
def _insider_count(sym, code):
    ins = C.insider()
    d = ins[(ins["symbol"] == sym) & (ins["code"] == code)].sort_values("public_utc")
    return d


def _distinct_in(d, t, days=30):
    w = d[(d["public_utc"] <= t) & (d["public_utc"] > t - pd.Timedelta(days=days))]
    return w["owner_cik"].nunique(), float(w["value"].sum())


def B(sym, v):
    f = C.hourly(sym)
    if f is None or f.empty:
        return f, []
    f = f.copy()
    f.attrs["bar_min"] = 60
    d = _insider_count(sym, "P")
    if d.empty:
        return f, []
    dly = C.daily(sym)
    spy = C.daily("SPY")["Close"]
    rs = C.Before(dly["Close"].pct_change(63) - spy.reindex(dly.index).ffill().pct_change(63))
    trend = C.Before((dly["Close"] > dly["sma20"]).astype(float))
    cl_prev = C.Before(dly["Close"])
    shares = (C.cached("shares").get(sym) or {}).get("shares")
    o, h, l, c = _arr(f)
    atr = f["atr_bar"].to_numpy(float)
    end5 = C.sessions_later(f, 4)
    lo20 = pd.Series(l).rolling(20).min().shift(1).to_numpy()
    out, busy_day = [], None
    for k in range(20, len(f) - 1):
        if not C.swept(h, l, c, k, lo20[k], 1):
            continue
        day = f["date"].iloc[k]
        n, val = _distinct_in(d, _close_time(f, k))
        if n < v["m"]:
            continue
        if v["mcap"]:
            px = cl_prev.get(day)
            if not shares or px is None or not np.isfinite(px) or val < 0.0001 * shares * px:
                continue
        if v["trend"] and not (trend.get(day) == 1.0 and rs.get(day) > 0):
            continue
        i = C.bos_after(h, l, c, k, 1, 6, len(f) - 2)
        if i is not None and day != busy_day:
            out.append(C.order(i, 1, l[k], c[i], atr[i], exit_close_at=int(end5[i])))
            busy_day = day
    return f, out


def L(sym, v):
    f = C.hourly(sym)
    if f is None or f.empty:
        return f, []
    f = f.copy()
    f.attrs["bar_min"] = 60
    d = _insider_count(sym, "S")
    dly = C.daily(sym)
    h20 = C.Before(dly["High"].rolling(20).max())
    lvl = np.array([h20.get(x) for x in f["date"]], dtype=float)
    o, h, l, c = _arr(f)
    vw, atr = f["vwap"].to_numpy(float), f["atr_bar"].to_numpy(float)
    end3 = C.sessions_later(f, 2)
    out, busy_day = [], None
    for k in range(len(f) - 1):
        if not C.swept(h, l, c, k, lvl[k], -1):
            continue
        if v["insider"]:
            n, _ = _distinct_in(d, _close_time(f, k))
            if n < v["m"]:
                continue
        i = C.bos_after(h, l, c, k, -1, 6, len(f) - 2)
        day = f["date"].iloc[k]
        if i is not None and c[i] < vw[i] and day != busy_day:
            out.append(C.order(i, -1, h[k:i + 1].max(), c[i], atr[i], exit_close_at=int(end3[i])))
            busy_day = day
    return f, out


# =============================================================== I. growth quality breakout (daily signal, 1h limit entry)
def _growth(sym):
    from quantscreen.lib.features.events import revenue_quarters
    facts = C.cached("xbrl").get(sym)
    return revenue_quarters(facts) if facts else None


def I(sym, v):
    f = C.hourly(sym)
    dly = C.daily(sym)
    if f is None or f.empty or dly.empty:
        return f, []
    f = f.copy()
    f.attrs["bar_min"] = 60
    q = _growth(sym) if v["growth"] else None
    if v["growth"] and (q is None or q.empty):
        return f, []
    hi, lo, cl, vol = dly["High"], dly["Low"], dly["Close"], dly["Volume"]
    rng10 = hi.rolling(10).max().shift(1) - lo.rolling(10).min().shift(1)
    avg50 = (hi - lo).rolling(50).mean().shift(1)
    h10 = hi.rolling(10).max().shift(1)
    l10 = lo.rolling(10).min().shift(1)
    hi52 = cl.rolling(252).max()
    rvol = vol / vol.rolling(20).mean().shift(1)
    sig = (rng10 <= v["comp"] * avg50 * 10) & (cl >= 0.95 * hi52) & (cl > h10) & (rvol >= v["rvol"])
    days = _days(f)
    pos = {pd.Timestamp(d): (s, t) for d, s, t in days}
    atr_d = dly["atr"]
    atr = f["atr_bar"].to_numpy(float)
    end5 = C.sessions_later(f, 5)
    out = []
    for day in sig[sig].index:
        dn = pd.Timestamp(day).tz_localize(None) if pd.Timestamp(day).tzinfo else pd.Timestamp(day)
        if dn not in pos:
            continue
        s, t = pos[dn]
        if v["growth"]:
            t_pub = f.index[t] + pd.Timedelta(hours=1)
            k = q[q["public_utc"] <= t_pub]
            if len(k) < 5:
                continue
            last = k.iloc[-1]
            prior = k[(k["end"] - (last["end"] - pd.DateOffset(years=1))).abs() <= pd.Timedelta(days=10)]
            if prior.empty or prior["value"].iloc[0] <= 0 or (last["value"] / prior["value"].iloc[0] - 1) * 100 < 20:
                continue
        level = float(h10.loc[day])
        stop = max(float(l10.loc[day]), level - float(atr_d.loc[day]))
        stop = min(stop, level - 0.25 * float(atr_d.loc[day]))
        out.append({"i": int(t), "side": 1, "type": "limit", "entry": level, "stop": stop, "valid_until": int(t + 4),
                    "targets": [(2.0, 0.5), (3.0, 0.5)], "be_after_t1": True, "exit_close_at": int(end5[t])})
    return f, out


# =============================================================== J / M. event reaction (5m with pre-market)
def _event_trades(f, times, v, bucket_fn):
    o, h, l, c = _arr(f)
    atr = f["atr_bar"].to_numpy(float)
    eod = C.last_bar_by(f)
    idx = f.index
    out, hist = [], []
    for T, extra in times:
        a = idx.searchsorted(T - pd.Timedelta(minutes=30))
        b = idx.searchsorted(T)
        if b - a < 3 or b >= len(f) - 1 or idx[b] - T > pd.Timedelta(minutes=5):
            continue
        rh, rl = h[a:b].max(), l[a:b].min()
        spike = None
        for k in range(b, min(b + 3, len(f))):
            if h[k] > rh:
                spike = 1
                break
            if l[k] < rl:
                spike = -1
                break
        size = bucket_fn(o, c, atr, b, extra)
        if v["skip"]:
            ok = bucket_fn.threshold(hist, size) if hasattr(bucket_fn, "threshold") else True
            hist.append(size)
            if not ok:
                continue
        else:
            hist.append(size)
        if spike is None:
            continue
        end = min(b + 23, int(eod[b]) if eod[b] >= b else b + 23)
        if v["mode"] == "reversal":
            i = C.bos_after(h, l, c, k, -spike, 24, end)
            if i is not None and i < end:
                ext = h[b:i + 1].max() if spike > 0 else l[b:i + 1].min()
                out.append(C.order(i, -spike, ext, c[i], atr[i], max_bars=24, exit_close_at=int(end)))
        else:
            edge, opp = (rh, rl) if spike > 0 else (rl, rh)
            for i in range(k, end):  # from the spike bar on: the spike's direction is known only at its close
                if (c[i] > edge) if spike > 0 else (c[i] < edge):
                    out.append({"i": int(i), "side": spike, "type": "limit", "entry": float(edge), "stop": float(opp),
                                "valid_until": int(i + 4), "targets": [(2.0, 0.5), (3.0, 0.5)], "be_after_t1": True,
                                "max_bars": 24, "exit_close_at": int(end)})
                    break
    return out


def _first_move(o, c, atr, b, extra):
    return abs(c[b] - o[b]) / atr[b] if np.isfinite(atr[b]) and atr[b] > 0 else np.nan


def _past_third(hist, size):
    """Skip the smallest third, judged on earlier events of the same type and market only (6+ needed; before that, no trade)."""
    past = [x for x in hist if np.isfinite(x)]
    return len(past) >= 6 and np.isfinite(size) and size > np.quantile(past, 1 / 3)


_first_move.threshold = _past_third


def J(key, v):
    sym, kind = key
    f = C.intraday(sym, "5m", True).copy()
    f.attrs["bar_min"] = 5
    ev = C.macro_events()
    times = [(t, None) for t in ev[ev["kind"] == kind]["t"]]
    return f, _event_trades(f, times, v, _first_move)


def _z(o, c, atr, b, extra):
    return abs(extra) if extra is not None and np.isfinite(extra) else np.nan


_z.threshold = lambda hist, size: np.isfinite(size) and size >= 0.5


def M(key, v):
    from quantscreen.lib.data import eia
    sym, report = key
    f = C.intraday(sym, "5m", True).copy()
    f.attrs["bar_min"] = 5
    raw = C.cached("eia_crude" if report == "crude" else "eia_gas")
    if raw is None:
        from research.library.fetch import load
        raw = load("eia_crude" if report == "crude" else "eia_gas")
    s = eia.surprise(raw)
    wd = 2 if report == "crude" else 3
    s = s[s["public_utc"].dt.tz_convert("America/New_York").dt.weekday == wd]  # holiday-shifted weeks dropped (time unknown)
    times = [(t, z) for t, z in zip(s["public_utc"], s["surprise_z"])]
    return f, _event_trades(f, times, v, _z)


# =============================================================== F. sympathy laggard
MEGA = ["AAPL", "MSFT", "NVDA", "AMZN", "GOOGL", "META", "TSLA", "AVGO"]
F_STOCK_PAIRS = [p for p in itertools.permutations(MEGA, 2)]
F_COMMOD_PAIRS = [("GLD", "GDX"), ("USO", "XLE")]
_CU = {}


def _catch_up(lead, lag, year):
    key = (lead, lag, year)
    if key not in _CU:
        _CU[key] = catch_up_rate(C.daily(lead), C.daily(lag), f"{year}-01-01")
    return _CU[key]


def F(key, v):
    lead, lag = key
    tf = "15m" if lead in ("GLD", "USO") else "5m"
    fl = C.intraday(lead, tf).copy()
    fg = C.intraday(lag, tf).copy()
    if fl.empty or fg.empty:
        return fg, []
    j = fl.index.intersection(fg.index)
    fl, fg = fl.loc[j], fg.loc[j]
    fg.attrs["bar_min"] = int(tf[:-1])
    corr = C.Before(C.daily(lead)["Close"].pct_change().rolling(60).corr(C.daily(lag)["Close"].pct_change()))
    k8 = _8k(lead) if tf == "5m" else None
    lo_, lh, ll, lc = _arr(fl)
    go, gh, gl, gc = _arr(fg)
    la, ga = fl["atr_bar"].to_numpy(float), fg["atr_bar"].to_numpy(float)
    eod = C.last_bar_by(fg)
    end_next = C.sessions_later(fg, 1)
    bars_30 = 30 // int(tf[:-1])
    out = []
    for day, s, t in _days(fg):
        if t - s < bars_30 + 4:
            continue
        cr = corr.get(day)
        if not np.isfinite(cr) or cr < v["corr"]:
            continue
        cu = _catch_up(lead, lag, pd.Timestamp(day).year)
        if not (cu["events"] >= 10 and cu["rate"] >= 55):
            continue
        if v["catalyst"] and tf == "5m":
            if k8 is None or C.items_between(k8, _prev_close_utc(day), _session_open_utc(day) + pd.Timedelta(hours=6.5)).empty:
                continue
        orh, orl = lh[s:s + bars_30].max(), ll[s:s + bars_30].min()
        for i in range(s + bars_30, min(t, eod[s]) - 1):
            mv_l = (lc[i] - lo_[s]) / la[i] if la[i] > 0 else 0
            mv_g = (gc[i] - go[s]) / ga[i] if ga[i] > 0 else 0
            side = 1 if mv_l >= 2 else -1 if mv_l <= -2 else 0
            if side == 0 or abs(mv_g) > 0.5:
                continue
            if v["catalyst"] and tf == "5m" and C.items_between(k8, _prev_close_utc(day), _close_time(fg, i)).empty:
                continue
            # SMT: leader at a new session extreme in the last 3 bars, laggard not
            w0 = max(s, i - 2)
            lead_new = (lh[w0:i + 1].max() >= lh[s:i + 1].max()) if side > 0 else (ll[w0:i + 1].min() <= ll[s:i + 1].min())
            lag_new = (gh[w0:i + 1].max() >= gh[s:w0].max()) if side > 0 else (gl[w0:i + 1].min() <= gl[s:w0].min())
            if not lead_new or lag_new:
                continue
            # laggard sweeps its opposite session extreme, then BOS the leader's way
            done = False
            for k in range(i, min(i + 6, eod[s])):
                lvl = gl[s:k].min() if side > 0 else gh[s:k].max()
                if C.swept(gh, gl, gc, k, lvl, side):
                    b = C.bos_after(gh, gl, gc, k, side, 6, int(eod[s]) - 1)
                    if b is not None:
                        inside = np.flatnonzero((lc[b + 1:end_next[b] + 1] < orh) & (lc[b + 1:end_next[b] + 1] > orl))
                        ex = int(b + 2 + inside[0]) if len(inside) else None
                        stop = gl[k] if side > 0 else gh[k]
                        od = C.order(b, side, stop, gc[b], ga[b], exit_close_at=int(end_next[b]))
                        if ex is not None and ex <= end_next[b]:
                            od["exit_open_at"] = ex
                        out.append(od)
                    done = True
                    break
            if done:
                break
    return fg, out


# =============================================================== N. cross-index SMT (15m)
N_PAIRS = [("QQQ", "SPY"), ("QQQ", "DIA"), ("SPY", "DIA")]


def N(key, v):
    a_sym, b_sym = key
    fa, fb = C.intraday(a_sym, "15m").copy(), C.intraday(b_sym, "15m").copy()
    j = fa.index.intersection(fb.index)
    fa, fb = fa.loc[j], fb.loc[j]
    for f in (fa, fb):
        f.attrs["bar_min"] = 15
    ev = C.macro_events()["t"]
    A_ = dict(zip("ohlc", _arr(fa)))
    B_ = dict(zip("ohlc", _arr(fb)))
    eod = C.last_bar_by(fa)
    orders = {a_sym: [], b_sym: []}
    W = v["within"]
    for day, s, t in _days(fa):
        busy = False
        for i in range(s + 2, min(t, eod[s])):
            if busy:
                break
            for side in (-1, 1):  # -1: high-side SMT (bearish)
                def new(X, k):
                    return (X["h"][k] > X["h"][s:k].max()) if side < 0 else (X["l"][k] < X["l"][s:k].min())
                w = range(max(s + 1, i - W + 1), i + 1)
                a_new, b_new = any(new(A_, k) for k in w), any(new(B_, k) for k in w)
                if a_new == b_new:
                    continue
                fail_sym, X, f = (b_sym, B_, fb) if a_new else (a_sym, A_, fa)
                k0 = max(s + 1, i - W + 1)
                b = C.bos_after(X["h"], X["l"], X["c"], k0, side, 6, int(eod[s]) - 1)
                if b is None or b <= i:
                    continue
                tb = f.index[b] + pd.Timedelta(minutes=15)
                if v["blackout"] and ((ev > tb - pd.Timedelta(minutes=30)) & (ev < tb + pd.Timedelta(minutes=30))).any():
                    continue
                stop = X["h"][s:b + 1].max() if side < 0 else X["l"][s:b + 1].min()
                orders[fail_sym].append(C.order(b, side, stop, X["c"][b], f["atr_bar"].iloc[b], exit_close_at=int(eod[s])))
                busy = True
                break
    return {a_sym: fa, b_sym: fb}, orders


# =============================================================== O. gold / silver vs dollar and real yields (1h)
def _shift_naive(s):
    s.index = s.index.tz_localize(None) if s.index.tz is not None else s.index
    return s


def O(sym, v):
    f = C.hourly(sym).copy()
    u = C.hourly("UUP")
    if f.empty or u.empty:
        return f, []
    f.attrs["bar_min"] = 60
    uh = u["High"].reindex(f.index).to_numpy(float)
    uh20 = pd.Series(uh).rolling(20).max().shift(1).to_numpy()
    ul = u["Low"].reindex(f.index).to_numpy(float)
    ul20 = pd.Series(ul).rolling(20).min().shift(1).to_numpy()
    dxy = C.daily("DX-Y.NYB")["Close"]
    dxy5 = C.Before(dxy / dxy.shift(5) - 1)  # as of the previous session
    ry = C.cached("dfii10")
    ry = ry.assign(chg=ry["value"] - ry["value"].shift(5)) if len(ry) else ry
    fomc = C.macro_events()
    fomc = fomc[fomc["kind"] == "FOMC"]["t"]
    o, h, l, c = _arr(f)
    atr = f["atr_bar"].to_numpy(float)
    lo20 = pd.Series(l).rolling(20).min().shift(1).to_numpy()
    hi20 = pd.Series(h).rolling(20).max().shift(1).to_numpy()
    end3 = C.sessions_later(f, 2)
    out, busy_day = [], None
    for k in range(25, len(f) - 2):
        for side in ((1, -1) if v["both"] else (1,)):
            lvl = lo20[k] if side > 0 else hi20[k]
            if not C.swept(h, l, c, k, lvl, side):
                continue
            # SMT with inverted UUP: metal at a new 20-bar low while UUP is NOT at a new 20-bar high (mirror for shorts)
            if (uh[k] > uh20[k]) if side > 0 else (ul[k] < ul20[k]):
                continue
            day = f["date"].iloc[k]
            if day == busy_day:
                continue
            if v["dxy"]:
                d5 = dxy5.get(day)
                if not np.isfinite(d5) or np.sign(d5) != -side:
                    continue
            tclose = _close_time(f, k)
            if v["yields"]:
                kn = ry[ry["public_utc"] <= tclose]
                if kn.empty or not np.isfinite(kn["chg"].iloc[-1]) or np.sign(kn["chg"].iloc[-1]) != -side:
                    continue
            if ((fomc > tclose - pd.Timedelta(hours=24)) & (fomc < tclose + pd.Timedelta(hours=24))).any():
                continue
            i = C.bos_after(h, l, c, k, side, 6, len(f) - 2)
            if i is not None:
                ti = _close_time(f, i)
                if ((fomc > ti - pd.Timedelta(hours=24)) & (fomc < ti + pd.Timedelta(hours=24))).any():
                    continue  # no Fed event within 24 h of the entry signal either
                out.append(C.order(i, side, l[k] if side > 0 else h[k], c[i], atr[i], exit_close_at=int(end3[i])))
                busy_day = day
    return f, out


# =============================================================== P. COT extreme + reversal (daily sweep, 4h BOS)
P_MAP = {"GLD": "GOLD", "SLV": "SILVER", "USO": "OIL", "UNG": "NATGAS", "CPER": "COPPER",
         "QQQ": "US100", "SPY": "US500", "DIA": "US30", "IWM": "US2000"}
_COTP = {}


def _cot_pct(market):
    if market not in _COTP:
        from quantscreen.lib.data import cot
        df = cot.for_market(C.cached("cot"), market)
        df = df[~df["public_uncertain"]].copy()
        df["pct"] = cot.percentile(df, 3).to_numpy()
        _COTP[market] = df
    return _COTP[market]


def P(sym, v):
    f = C.four_hour(sym).copy()
    d = C.daily(sym)
    if f.empty or d.empty:
        return f, []
    f.attrs["bar_min"] = 240
    cp = _cot_pct(P_MAP[sym])
    h20 = d["High"].rolling(20).max().shift(1)
    l20 = d["Low"].rolling(20).min().shift(1)
    o, h, l, c = _arr(f)
    atr = f["atr_bar"].to_numpy(float)
    end10 = C.sessions_later(f, 10)
    days = _days(f)
    pos = {pd.Timestamp(dd): (s, t) for dd, s, t in days}
    out, busy = [], -1
    for day in d.index:
        dn = pd.Timestamp(day).tz_localize(None) if pd.Timestamp(day).tzinfo else pd.Timestamp(day)
        if dn not in pos:
            continue
        s, t = pos[dn]
        if s <= busy:
            continue
        op = _session_open_utc(dn)
        known = cp[cp["public_utc"] <= op]
        if known.empty or not np.isfinite(known["pct"].iloc[-1]):
            continue
        pct = known["pct"].iloc[-1]
        crowd = 1 if pct >= 100 - v["x"] else -1 if pct <= v["x"] else 0
        if crowd == 0:
            continue
        hi, lo, cl = d.loc[day, "High"], d.loc[day, "Low"], d.loc[day, "Close"]
        swept_ = (hi > h20.loc[day] and cl < h20.loc[day]) if crowd > 0 else (lo < l20.loc[day] and cl > l20.loc[day])
        if not swept_:
            continue
        side = -crowd
        i = C.bos_after(h, l, c, t, side, 6, len(f) - 2)
        if i is not None:
            stop = h[s:i + 1].max() if side < 0 else l[s:i + 1].min()
            out.append(C.order(i, side, stop, c[i], atr[i], exit_close_at=int(end10[i])))
            busy = int(end10[i])
    return f, out


# =============================================================== Q. mega-cap earnings -> QQQ
TOP10 = ["AAPL", "MSFT", "NVDA", "AMZN", "GOOGL", "META", "AVGO", "TSLA", "COST", "NFLX"]


def Q(sym, v):
    f = _frame5("QQQ")
    o, h, l, c = _arr(f)
    atr = f["atr_bar"].to_numpy(float)
    pml, pmh = f["pm_low"].to_numpy(float), f["pm_high"].to_numpy(float)
    eod = C.last_bar_by(f)
    evs = [e.assign(sym=s) for s in TOP10 if (e := _earn(s)) is not None]
    allev = pd.concat(evs).dropna(subset=["pctile"])
    out = []
    for day, s, t in _days(f):
        ev = allev[(allev["public_utc"] >= _prev_close_utc(day)) & (allev["public_utc"] < _session_open_utc(day))]
        if ev.empty:
            continue
        dirs = {1 if p >= v["hi"] else -1 if p <= 100 - v["hi"] else 0 for p in ev["pctile"]} - {0}
        if len(dirs) != 1:
            continue
        side = dirs.pop()
        if v["mode"] == "with":
            lvl = pml[s] if side > 0 else pmh[s]
            for k in range(s, s + 3):
                if C.swept(h, l, c, k, lvl, side):
                    i = C.bos_after(h, l, c, k, side, 6, int(eod[s]) - 1)
                    if i is not None:
                        out.append(C.order(i, side, l[k] if side > 0 else h[k], c[i], atr[i], exit_close_at=int(eod[s])))
                    break
        else:
            orh, orl = h[s:s + 3].max(), l[s:s + 3].min()
            for i in range(s + 3, int(eod[s])):
                if (c[i] < orl) if side > 0 else (c[i] > orh):
                    out.append(C.order(i, -side, orh if side > 0 else orl, c[i], atr[i], exit_close_at=int(eod[s])))
                    break
    return f, out


# =============================================================== R. breadth divergence (QQQ)
_BREADTH = {}


def _breadth():
    if "b" not in _BREADTH:
        closes = pd.DataFrame({s: C.daily(s)["Close"] for s in n100() if not C.daily(s).empty})
        ma = closes.rolling(50).mean()
        _BREADTH["b"] = ((closes > ma).where(ma.notna()).mean(axis=1) * 100)
    return _BREADTH["b"]


def R(sym, v):
    f = C.hourly("QQQ").copy()
    f.attrs["bar_min"] = 60
    d = C.daily("QQQ")
    br = _breadth().reindex(d.index)
    cl = d["Close"]
    hi_c = cl >= cl.rolling(20).max()
    lo_c = cl <= cl.rolling(20).min()
    o, h, l, c = _arr(f)
    atr = f["atr_bar"].to_numpy(float)
    end3 = C.sessions_later(f, 2)
    pos = {pd.Timestamp(dd): (s, t) for dd, s, t in _days(f)}
    keys = sorted(pos)
    out, busy = [], -1
    last_hi_b, last_lo_b = None, None
    for day in d.index:
        dn = pd.Timestamp(day).tz_localize(None) if pd.Timestamp(day).tzinfo else pd.Timestamp(day)
        for side, flag in ((-1, hi_c.loc[day]), (1, lo_c.loc[day])):
            if not flag or not np.isfinite(br.loc[day]):
                continue
            ref = last_hi_b if side < 0 else last_lo_b
            div = ref is not None and ((br.loc[day] <= ref - v["b"]) if side < 0 else (br.loc[day] >= ref + v["b"]))
            if side < 0:
                last_hi_b = br.loc[day]
            else:
                last_lo_b = br.loc[day]
            if not div or (side > 0 and v["bear_only"]) or dn not in pos:
                continue
            lvl = d["High"].loc[:day].tail(20).max() if side < 0 else d["Low"].loc[:day].tail(20).min()
            n0 = keys.index(dn)
            for dd in keys[n0 + 1:n0 + 4]:
                s, t = pos[dd]
                hit = False
                for k in range(s, t + 1):
                    if k <= busy:
                        continue
                    if C.swept(h, l, c, k, lvl, side):
                        i = C.bos_after(h, l, c, k, side, 6, len(f) - 2)
                        if i is not None:
                            out.append(C.order(i, side, h[k] if side < 0 else l[k], c[i], atr[i], exit_close_at=int(end3[i])))
                            busy = int(end3[i])
                        hit = True
                        break
                if hit:
                    break
    return f, out


# =============================================================== S. seasonality + trigger (daily sweep, 4h BOS)
S_FUT = {"GLD": "GC=F", "SLV": "SI=F", "USO": "CL=F", "UNG": "NG=F", "CPER": "HG=F"}


def _season(fut, year, month, min_years, q):
    d = C.daily(fut)["Close"]
    rets = []
    for y in range(2001, year):
        s = d[(d.index.year == y) & (d.index.month == month)]
        if len(s) == 0:
            continue
        start = d.index.get_loc(s.index[0])
        if start + 10 < len(d) and start > 0:
            rets.append(d.iloc[start + 9] / d.iloc[start - 1] - 1)
    if len(rets) < min_years:
        return 0
    r = np.array(rets)
    sgn = np.sign(r.mean())
    return int(sgn) if (np.sign(r) == sgn).mean() * 100 >= q else 0


def S(sym, v):
    f = C.four_hour(sym).copy()
    d = C.daily(sym)
    if f.empty or d.empty:
        return f, []
    f.attrs["bar_min"] = 240
    o, h, l, c = _arr(f)
    atr = f["atr_bar"].to_numpy(float)
    days = _days(f)
    dates = [pd.Timestamp(x) for x, _, _ in days]
    pos = {x: (s, t) for x, (_, s, t) in zip(dates, days)}
    l5 = d["Low"].rolling(5).min().shift(1)
    h5 = d["High"].rolling(5).max().shift(1)
    out, busy = [], -1
    month_first = {}
    for x in dates:
        month_first.setdefault((x.year, x.month), x)
    for (y, m), first in month_first.items():
        side = _season(S_FUT[sym], y, m, v["years"], v["q"])
        if side == 0:
            continue
        n0 = dates.index(first)
        window = dates[n0:n0 + 10]
        w_end = pos[window[-1]][1]
        for x in window:
            s, t = pos[x]
            if s <= busy:
                continue
            dk = x.tz_localize("UTC") if d.index.tz is not None else x
            if dk not in d.index:
                continue
            row = d.loc[dk]
            lvl = l5.loc[dk] if side > 0 else h5.loc[dk]
            ok = (row["Low"] < lvl and row["Close"] > lvl) if side > 0 else (row["High"] > lvl and row["Close"] < lvl)
            if not ok:
                continue
            i = C.bos_after(h, l, c, t, side, 6, w_end)
            if i is not None and i < w_end:
                stop = l[s:i + 1].min() if side > 0 else h[s:i + 1].max()
                out.append(C.order(i, side, stop, c[i], atr[i], exit_close_at=int(min(w_end, C.sessions_later(f, 10)[i]))))
                busy = int(w_end)
                break
    return f, out


# =============================================================== registry (PREREG "Rules and variant menus")
def _menu(**axes):
    keys = list(axes)
    return [dict(zip(keys, vals)) for vals in itertools.product(*axes.values())]


IDX = ["QQQ", "SPY", "DIA", "IWM"]
END = "2026-12-01"
END_NEAR = "2024-01-01"


def registry() -> list:
    stocks = n100()
    J_MK = ["QQQ", "SPY", "GLD", "USO"]
    cells = []

    def add(sid, name, fn, groups, fold, start, menu, filters=(), end=END, stock=False):
        cells.append({"id": sid, "name": name, "fn": fn, "groups": groups, "fold": fold, "start": start, "end": end,
                  "menu": menu, "filters": list(filters), "stock": stock})

    add("A", "Earnings gap continuation", A, {"stocks: N100": stocks}, "Q", "2021-01-01",
        _menu(gap=[4, 2.5], rvol=[3, 2], index=[True, False]), ["index"], stock=True)
    add("B", "Insider cluster + trigger", B, {"stocks: N100": stocks}, "Y", "2018-01-01",
        _menu(m=[2, 1], mcap=[True, False], trend=[True, False]), ["mcap", "trend"], end=END_NEAR, stock=True)
    add("C", "News catalyst momentum", Cn, {"stocks: N100": stocks}, "Q", "2021-01-01", _menu(age=[60, 390], rvol=[5, 3]), stock=True)
    add("D", "Failed-news fade", Dn, {"stocks: N100": stocks}, "Q", "2021-01-01", _menu(gap=[3, 2], rvol=[2, 1.5]), stock=True)
    add("E", "Post-earnings drift", E, {"stocks: N100": stocks}, "Y", "2018-01-01", _menu(p=[20, 10], both=[False, True]), stock=True)
    add("F", "Sympathy laggard", F, {"stocks: mega-cap pairs": F_STOCK_PAIRS}, "Q", "2021-01-01",
        _menu(corr=[0.6, 0.4], catalyst=[True, False]), ["catalyst"], stock=True)
    add("F", "Sympathy laggard", F, {"commodities: commodity -> equity pairs": F_COMMOD_PAIRS}, "Q", "2017-01-01",
        _menu(corr=[0.6, 0.4], catalyst=[False]))
    add("G", "Short squeeze", G, {"stocks: N100": stocks}, "Q", "2021-01-01",
        _menu(dtc=[5, 3], catalyst=[True, False], float=[False, True]), ["catalyst"], stock=True)
    add("H", "Analyst upgrade + RS", H, {"stocks: N100": stocks}, "Q", "2021-01-01",
        _menu(pt=[10, 5], hit=[55, 50], firm=[True, False]), ["firm"], stock=True)
    add("I", "Growth quality breakout", I, {"stocks: N100": stocks}, "Y", "2018-01-01",
        _menu(growth=[True, False], comp=[0.6, 0.8], rvol=[2, 1.5]), ["growth"], end=END_NEAR, stock=True)
    for kind in ("FOMC", "ISM", "NFP"):
        add("J", "Macro event reaction", J, {f"cross-asset: {kind}": [(s, kind) for s in J_MK]}, "Q", "2017-01-01",
            _menu(mode=["reversal", "continuation"], skip=[True, False]), ["skip"])
    add("K", "No-news gap fade", K, {"indices: US index ETFs": IDX}, "Q", "2017-01-01",
        _menu(mult=[1.0, 1.5], nonews=[True, False]), ["nonews"], end=END_NEAR)
    add("K", "No-news gap fade", K, {"stocks: N100": stocks}, "Q", "2021-01-01",
        _menu(mult=[1.0, 1.5], nonews=[True, False]), ["nonews"], end=END_NEAR, stock=True)
    add("L", "Insider selling + failed breakout", L, {"stocks: N100": stocks}, "Y", "2018-01-01",
        _menu(m=[3, 2], insider=[True, False]), ["insider"], stock=True)
    add("M", "Inventory reaction", M, {"commodities: crude (USO)": [("USO", "crude")]}, "Q", "2021-01-01",
        _menu(mode=["reversal", "continuation"], skip=[True, False]), ["skip"])
    add("M", "Inventory reaction", M, {"commodities: gas (UNG)": [("UNG", "gas")]}, "Q", "2021-01-01",
        _menu(mode=["reversal", "continuation"], skip=[True, False]), ["skip"])
    for p in N_PAIRS:
        add("N", "Cross-index SMT", N, {f"indices: {p[0]}-{p[1]}": [p]}, "Q", "2017-01-01",
            _menu(within=[3, 5], blackout=[True, False]), ["blackout"], end=END_NEAR)
    add("O", "Gold / silver vs dollar and real yields", O, {"commodities: GLD SLV": ["GLD", "SLV"]}, "Y", "2017-01-01",
        _menu(yields=[True, False], dxy=[True, False], both=[True, False]), ["yields", "dxy"])
    add("P", "COT extreme + reversal", P, {"commodities: GLD SLV USO UNG CPER": ["GLD", "SLV", "USO", "UNG", "CPER"]}, "Y",
        "2018-01-01", _menu(x=[10, 5, 20]))
    add("P", "COT extreme + reversal", P, {"indices: US index ETFs": IDX}, "Y", "2018-01-01", _menu(x=[10, 5, 20]))
    add("Q", "Mega-cap earnings to index", Q, {"indices: QQQ": ["QQQ"]}, "Q", "2017-01-01", _menu(mode=["with", "fade"], hi=[80, 70]))
    add("R", "Breadth divergence", R, {"indices: QQQ": ["QQQ"]}, "Y", "2017-01-01", _menu(b=[10, 5], bear_only=[False, True]))
    add("S", "Seasonality + trigger", S, {"commodities: GLD SLV USO UNG CPER": ["GLD", "SLV", "USO", "UNG", "CPER"]}, "Y",
        "2018-01-01", _menu(q=[65, 60], years=[10, 8]), end=END_NEAR)
    return cells

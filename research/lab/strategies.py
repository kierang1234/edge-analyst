"""Backtest lab batch 1: the pre-registered price-only strategies (research/lab/PREREG.md). Each strategy turns completed bars into
orders for research.harness.sim.run (next-bar fills, stop first, gaps at the open). Nothing here looks past the signal bar except
the exit times, which the simulator only acts on as they arrive.

A strategy is a dict: id, cat (catalogue number), name, tf (15m / 5m / 1h / 1d), syms, params (ordered lists, so neighbours are
one step apart), and either `fn(df, v, sym) -> orders` or `cross(frames, v) -> {sym: orders}` for cross-sectional rules.
Where PREREG leaves a detail open, the choice is written next to the code (marked "reading:")."""
from __future__ import annotations

from itertools import product

import numpy as np
import pandas as pd

from research.harness import data as D
from research.harness import helpers as H

INTRA8 = ["QQQ", "SPY", "DIA", "IWM", "GLD", "SLV", "USO", "UNG"]
US4 = ["QQQ", "SPY", "DIA", "IWM"]
DAILY6 = ["^NDX", "^GSPC", "^GDAXI", "GC=F", "CL=F", "QQQ"]
ETF8 = INTRA8
BIG = 1e18
EOD = 15 * 60 + 30  # the 15:30 bar: 15m closes 15:45, 1h closes 16:00
EOD5 = 15 * 60 + 40  # 5m: the 15:40 bar closes 15:45


# ---------------- shared pieces ----------------

def ema(x, n):
    return pd.Series(np.asarray(x, float)).ewm(span=n, adjust=False).mean().to_numpy()


def arr(df, *cols):
    return tuple(df[c].to_numpy(float) for c in cols)


def days(df):
    """{date: positions} for intraday frames, in order."""
    return df.groupby("date", sort=True).indices


def exit_after(cond, start, n):
    """Index of the bar AFTER the first k in (start, start+n] with cond[k] (the open we exit at), else None. Called with start =
    the signal bar, so k starts at the fill bar: a close beyond the exit level on the fill bar exits at the next open."""
    seg = np.flatnonzero(cond[start + 1:start + n + 1])
    return int(start + 1 + seg[0] + 1) if len(seg) else None


def r_targets(ex):
    return [(float(ex[:-1]), 1.0)] if isinstance(ex, str) and ex.endswith("R") else []


def prev_daily_col(df, sym, col):
    """The previous completed session's value of a daily column, for each intraday bar."""
    d = with_daily_extras(sym)
    if d.empty or col not in d:
        return np.full(len(df), np.nan)
    s = d[col].shift(1)
    s.index = s.index.tz_localize(None) if s.index.tz is not None else s.index
    return df["date"].map(s).to_numpy(float)


def with_daily_extras(sym):
    d = D.daily(sym)
    if d.empty:
        return d
    if "ema50" not in d:
        d["ema50"] = d["Close"].ewm(span=50, adjust=False).mean()
        d["sma50"] = d["Close"].rolling(50, min_periods=50).mean()
        wk = d.index.to_period("W-FRI")
        g = d.groupby(wk)
        whi, wlo = g["High"].max(), g["Low"].min()
        d["pwh"] = pd.Series(wk, index=d.index).map(whi.shift(1)).to_numpy()
        d["pwl"] = pd.Series(wk, index=d.index).map(wlo.shift(1)).to_numpy()
    return d


def key_levels(df, sym):
    """Previous day high/low (already shifted) and previous week high/low, per intraday bar."""
    d = with_daily_extras(sym)
    pw = d[["pwh", "pwl"]].copy()
    pw.index = pw.index.tz_localize(None) if pw.index.tz is not None else pw.index
    return [df["pdh"].to_numpy(float), df["pdl"].to_numpy(float), df["date"].map(pw["pwh"]).to_numpy(float),
            df["date"].map(pw["pwl"]).to_numpy(float)]


def touches(lo, hi, levels):
    out = np.zeros(len(lo), bool)
    for L in levels:
        out |= np.isfinite(L) & (lo <= L) & (L <= hi)
    return out


def supertrend(h, l, c, n, m):
    a = D.atr(h, l, c, n)
    mid = (h + l) / 2
    ub, lb = mid + m * a, mid - m * a
    fu, fl = ub.copy(), lb.copy()
    tr = np.zeros(len(c), int)
    line = np.full(len(c), np.nan)
    for k in range(1, len(c)):
        if not np.isfinite(a[k]):
            continue
        fu[k] = ub[k] if (not np.isfinite(fu[k - 1]) or ub[k] < fu[k - 1] or c[k - 1] > fu[k - 1]) else fu[k - 1]
        fl[k] = lb[k] if (not np.isfinite(fl[k - 1]) or lb[k] > fl[k - 1] or c[k - 1] < fl[k - 1]) else fl[k - 1]
        prev = tr[k - 1] or 1
        tr[k] = 1 if c[k] > fu[k - 1] else -1 if c[k] < fl[k - 1] else prev
        line[k] = fl[k] if tr[k] > 0 else fu[k]
    return tr, line


def rsi_n(c, n):
    return D.rsi(np.asarray(c, float), n)


# ---------------- intraday, 15m ----------------

def L06(df, v, sym):
    o, h, l, c = arr(df, "Open", "High", "Low", "Close")
    tod = df["tod"].to_numpy()
    end = H.session_exit(df, EOD)
    dd = days(df)
    widths, rows = [], []
    for day, pos in dd.items():
        ib = pos[tod[pos] < 630]
        if len(ib) != 4:
            widths.append(np.nan)
            rows.append(None)
            continue
        widths.append(h[ib].max() - l[ib].min())
        rows.append((pos, h[ib].max(), l[ib].min()))
    avg10 = pd.Series(widths).rolling(10, min_periods=10).mean().shift(1).to_numpy()
    out = []
    for k, row in enumerate(rows):
        if row is None:
            continue
        pos, hi, lo = row
        if v["w"] != "none" and not (np.isfinite(avg10[k]) and widths[k] < float(v["w"]) * avg10[k]):
            continue
        for i in pos[(tod[pos] >= 630) & (tod[pos] < 900)]:
            sd = 1 if c[i] > hi else -1 if c[i] < lo else 0
            if sd:
                out.append({"i": int(i), "side": sd, "stop": (hi + lo) / 2, "exit_close_at": int(end[i]), "targets": r_targets(v["exit"])})
                break
    return out


def L07(df, v, sym):
    o, h, l, c = arr(df, "Open", "High", "Low", "Close")
    tod = df["tod"].to_numpy()
    datr = df["datr"].to_numpy(float)
    e9 = ema(c, 9)
    end = H.session_exit(df, EOD)
    out = []
    for day, pos in days(df).items():
        if tod[pos[0]] != 570 or not np.isfinite(datr[pos[0]]):
            continue
        f = pos[0]
        move = c[f] - o[f]
        if abs(move) < float(v["d"]) * datr[f]:
            continue
        sd = 1 if move > 0 else -1
        for i in pos[1:][tod[pos[1:]] < 720]:
            ok = (l[i] <= e9[i] < c[i] and c[i] > o[i]) if sd > 0 else (h[i] >= e9[i] > c[i] and c[i] < o[i])
            if ok:
                out.append({"i": int(i), "side": sd, "stop": l[i] if sd > 0 else h[i], "exit_close_at": int(end[i]),
                            "targets": r_targets(v["exit"])})
                break
    return out


def _late_day(df, v, at_tod, test):
    o, h, l, c = arr(df, "Open", "High", "Low", "Close")
    tod = df["tod"].to_numpy()
    a = df["atr_bar"].to_numpy(float)
    end = H.session_exit(df, EOD)
    out = []
    for day, pos in days(df).items():
        hit = pos[tod[pos] == at_tod]
        if not len(hit):
            continue
        i = int(hit[0])
        upto = pos[pos <= i]
        sd = test(df, i, h[upto].max(), l[upto].min())
        if sd and np.isfinite(a[i]):
            out.append({"i": i, "side": sd, "stop_dist": float(v["s"]) * a[i], "exit_close_at": int(end[i])})
    return out


def L09(df, v, sym):
    c, dop, datr = df["Close"].to_numpy(float), df["day_open"].to_numpy(float), df["datr"].to_numpy(float)

    def test(_, i, hi, lo):
        mv = c[i] - dop[i]
        if not np.isfinite(datr[i]) or abs(mv) < float(v["m"]) * datr[i] or hi <= lo:
            return 0
        if mv > 0 and hi - c[i] <= 0.2 * (hi - lo):
            return 1
        if mv < 0 and c[i] - lo <= 0.2 * (hi - lo):
            return -1
        return 0
    return _late_day(df, v, 885, test)


def L98(df, v, sym):
    c, dop = df["Close"].to_numpy(float), df["day_open"].to_numpy(float)

    def test(_, i, hi, lo):
        r = c[i] / dop[i] - 1
        return int(np.sign(r)) if abs(r) >= float(v["t"]) / 100 else 0
    return _late_day(df, v, 885, test)


def L32(df, v, sym):
    from research.lab.fomc import load
    dec = set(load())
    tod = df["tod"].to_numpy()
    datr = df["datr"].to_numpy(float)
    dd = days(df)
    keys = list(dd)
    out = []
    for k in range(len(keys) - 1):
        nxt = keys[k + 1].date()
        if nxt not in dec:
            continue
        pos, pos2 = dd[keys[k]], dd[keys[k + 1]]
        sig = pos[tod[pos] == 825]  # 13:45 bar closes 14:00 -> entry at the 14:00 open
        ex = pos2[tod[pos2] == 810]  # 13:30 bar closes 13:45 on decision day
        if len(sig) and len(ex) and np.isfinite(datr[sig[0]]):
            out.append({"i": int(sig[0]), "side": 1, "stop_dist": float(v["s"]) * datr[sig[0]], "exit_close_at": int(ex[0])})
    return out


def L58(df, v, sym):
    o, h, l, c = arr(df, "Open", "High", "Low", "Close")
    tod = df["tod"].to_numpy()
    out = []
    for day, pos in days(df).items():
        if day.dayofweek != 2:  # reading: Wednesdays; holiday-shifted reports are not handled (PREREG)
            continue
        b, x = pos[tod[pos] == 630], pos[tod[pos] == 705]
        if not len(b) or not len(x) or c[b[0]] == o[b[0]]:
            continue
        i = int(b[0])
        sd = 1 if c[i] > o[i] else -1
        out.append({"i": i, "side": sd, "stop": l[i] if sd > 0 else h[i], "exit_close_at": int(x[0]), "targets": r_targets(v["exit"])})
    return out


def L109(df, v, sym):
    o, h, l, c = arr(df, "Open", "High", "Low", "Close")
    tod = df["tod"].to_numpy()
    pc, datr = df["prev_close"].to_numpy(float), df["datr"].to_numpy(float)
    end = H.session_exit(df, EOD)
    out = []
    for day, pos in days(df).items():
        f = pos[0]
        if tod[f] != 570 or not (np.isfinite(pc[f]) and np.isfinite(datr[f])):
            continue
        gap = o[f] - pc[f]
        if abs(gap) < float(v["g"]) * datr[f] or (c[f] - o[f]) * np.sign(gap) >= 0:
            continue
        sd = -int(np.sign(gap))
        od = {"i": int(f), "side": sd, "stop": h[f] if sd < 0 else l[f], "exit_close_at": int(end[f])}
        if v["exit"] == "fill":
            od["target_px"] = float(pc[f])
        elif v["exit"] == "1045":
            x = pos[tod[pos] == 645]
            if not len(x):
                continue
            od["exit_close_at"] = int(x[0])
        else:
            od["targets"] = r_targets(v["exit"])
        out.append(od)
    return out


def L47(df, v, sym):
    c, vw, a = df["Close"].to_numpy(float), df["vwap"].to_numpy(float), df["atr_bar"].to_numpy(float)
    tod = df["tod"].to_numpy()
    e9, e21 = ema(c, 9), ema(c, 21)
    up = (e9 > e21) & (np.r_[True, e9[:-1] <= e21[:-1]])
    dn = (e9 < e21) & (np.r_[True, e9[:-1] >= e21[:-1]])
    end = H.session_exit(df, EOD)
    out = []
    for i in np.flatnonzero((up | dn) & (tod >= 600) & (tod < 900)):
        sd = 1 if up[i] else -1
        if not np.isfinite(a[i]) or sd * (c[i] - vw[i]) <= 0:
            continue
        od = {"i": int(i), "side": sd, "stop_dist": a[i], "exit_close_at": int(end[i]), "targets": r_targets(v["exit"])}
        if v["exit"] == "cross":
            x = exit_after(dn if sd > 0 else up, i, int(end[i]) - i - 1)
            if x is not None and x <= end[i]:
                od["exit_open_at"] = x
        out.append(od)
    return out


def _supertrend_orders(df, v, sym, intraday_eod):
    h, l, c = arr(df, "High", "Low", "Close")
    tod = df["tod"].to_numpy()
    tr, line = supertrend(h, l, c, 10, float(v["m"]))
    dir_ = np.sign(df["dprev_close"].to_numpy(float) - prev_daily_col(df, sym, "ema50"))
    flip = np.r_[False, tr[1:] != tr[:-1]] & (tr != 0)
    end = H.session_exit(df, EOD)
    out = []
    for i in np.flatnonzero(flip):
        sd = int(tr[i])
        if sd != dir_[i] or not np.isfinite(line[i]):
            continue
        if intraday_eod and not (600 <= tod[i] < 900):
            continue
        od = {"i": int(i), "side": sd, "stop": float(line[i]), "targets": r_targets(v["exit"])}
        if intraday_eod:
            od["exit_close_at"] = int(end[i])
        else:
            od["max_bars"] = 35
        if v["exit"] == "flip":
            x = exit_after(flip, i, 34 if not intraday_eod else int(end[i]) - i - 1)
            if x is not None:
                od["exit_open_at"] = x
        out.append(od)
    return out


def L46m(df, v, sym):
    return _supertrend_orders(df, v, sym, True)


def L46h(df, v, sym):
    return _supertrend_orders(df, v, sym, False)


def _engulf(df, v, sym, hourly):
    o, h, l, c = arr(df, "Open", "High", "Low", "Close")
    tod = df["tod"].to_numpy()
    lv = touches(l, h, key_levels(df, sym))
    po, pc = np.r_[np.nan, o[:-1]], np.r_[np.nan, c[:-1]]
    bull = (c > o) & (pc < po) & (o <= pc) & (c >= po)
    bear = (c < o) & (pc > po) & (o >= pc) & (c <= po)
    same = np.r_[False, df["date"].to_numpy()[1:] == df["date"].to_numpy()[:-1]]
    end = H.session_exit(df, EOD)
    out = []
    for i in np.flatnonzero((bull | bear) & lv & same & (tod < 900)):
        sd = 1 if bull[i] else -1
        od = {"i": int(i), "side": sd, "stop": l[i] if sd > 0 else h[i], "exit_close_at": int(end[i]), "targets": r_targets(v["exit"])}
        out.append(od)
    return out


def _pin(df, v, sym, hourly):
    o, h, l, c = arr(df, "Open", "High", "Low", "Close")
    tod = df["tod"].to_numpy()
    body = np.abs(c - o)
    lw, uw = np.minimum(o, c) - l, h - np.maximum(o, c)
    w = float(v["w"])
    lev = key_levels(df, sym)
    lo_touch = touches(l, np.minimum(o, c), lev)  # the lower wick's range holds a level
    hi_touch = touches(np.maximum(o, c), h, lev)
    bull = (lw >= w * body) & (h > l) & lo_touch & (lw > uw)
    bear = (uw >= w * body) & (h > l) & hi_touch & (uw > lw)
    end = H.session_exit(df, EOD)
    out = []
    for i in np.flatnonzero((bull | bear) & (tod < 900)):
        sd = 1 if bull[i] else -1
        out.append({"i": int(i), "side": sd, "stop": l[i] if sd > 0 else h[i], "exit_close_at": int(end[i]), "targets": r_targets(v["exit"])})
    return out


def L49m(df, v, sym):
    return _engulf(df, v, sym, False)


def L49h(df, v, sym):
    return _engulf(df, v, sym, True)


def L50m(df, v, sym):
    return _pin(df, v, sym, False)


def L50h(df, v, sym):
    return _pin(df, v, sym, True)


def value_area(tp, vol, share=0.70):
    """(VAL, VAH) from bars' typical prices and volumes: start at the POC bar, add the neighbouring price with more volume."""
    o = np.argsort(tp)
    p, w = tp[o], vol[o]
    if w.sum() <= 0:
        return None
    k = int(np.argmax(w))
    lo = hi = k
    tot = w[k]
    while tot < share * w.sum():
        dn = w[lo - 1] if lo > 0 else -1
        up = w[hi + 1] if hi < len(w) - 1 else -1
        if up < 0 and dn < 0:
            break
        if up >= dn:
            hi += 1
            tot += w[hi]
        else:
            lo -= 1
            tot += w[lo]
    return p[lo], p[hi]


def L64(df, v, sym):
    o, h, l, c, vol = arr(df, "Open", "High", "Low", "Close", "Volume")
    a = df["atr_bar"].to_numpy(float)
    tod = df["tod"].to_numpy()
    tp = (h + l + c) / 3
    end = H.session_exit(df, EOD)
    dd = days(df)
    keys = list(dd)
    out = []
    k_in = int(v["k"])
    for n in range(1, len(keys)):
        prev, pos = dd[keys[n - 1]], dd[keys[n]]
        if len(prev) < 20:
            continue
        va = value_area(tp[prev], vol[prev])
        if va is None:
            continue
        val, vah = va
        op = o[pos[0]]
        if val <= op <= vah:
            continue
        sd = -1 if op > vah else 1
        run = 0
        for i in pos[tod[pos] < 900]:
            run = run + 1 if val <= c[i] <= vah else 0
            if run >= k_in:
                upto = pos[pos <= i]
                if v["stop"] == "extreme":
                    stop = h[upto].max() if sd < 0 else l[upto].min()
                else:
                    stop = c[i] - sd * a[i]
                out.append({"i": int(i), "side": sd, "stop": float(stop), "target_px": float(val if sd < 0 else vah),
                            "exit_close_at": int(end[i])})
                break
    return out


def L65(df, v, sym):
    o, h, l, c, vol = arr(df, "Open", "High", "Low", "Close", "Volume")
    a = df["atr_bar"].to_numpy(float)
    tod = df["tod"].to_numpy()
    d = with_daily_extras(sym)
    dh, dl = d["High"].to_numpy(float), d["Low"].to_numpy(float)
    didx = d.index.tz_localize(None) if d.index.tz is not None else d.index
    # 3-day fractal swings, usable from the session after the 3rd day to the right has closed
    sw_lo = np.zeros(len(d), bool)
    sw_hi = np.zeros(len(d), bool)
    for k in range(3, len(d) - 3):
        sw_lo[k] = dl[k] < dl[k - 3:k].min() and dl[k] < dl[k + 1:k + 4].min()
        sw_hi[k] = dh[k] > dh[k - 3:k].max() and dh[k] > dh[k + 1:k + 4].max()
    lo_from = pd.Series(np.where(sw_lo, np.arange(len(d)), np.nan)).ffill().shift(4).to_numpy()  # known 4 sessions later
    hi_from = pd.Series(np.where(sw_hi, np.arange(len(d)), np.nan)).ffill().shift(4).to_numpy()
    above = (d["Close"] > d["sma50"]).shift(1).to_numpy()
    below = (d["Close"] < d["sma50"]).shift(1).to_numpy()
    first_pos = df.groupby("date").indices
    tpv = np.cumsum(np.nan_to_num((h + l + c) / 3 * vol))
    cv = np.cumsum(np.nan_to_num(vol))
    end = H.session_exit(df, EOD)
    dmap = {dt: k for k, dt in enumerate(didx)}
    out = []
    for day, pos in first_pos.items():
        k = dmap.get(day)
        if k is None:
            continue
        for sd, src, ok in ((1, lo_from, above), (-1, hi_from, below)):
            if not ok[k] or not np.isfinite(src[k]):
                continue
            anchor_day = didx[int(src[k])]
            ap = first_pos.get(anchor_day)
            if ap is None:
                continue
            s0 = ap[0]
            base_pv = tpv[s0 - 1] if s0 > 0 else 0.0
            base_v = cv[s0 - 1] if s0 > 0 else 0.0
            for i in pos[(tod[pos] >= 600) & (tod[pos] < 900)]:
                if cv[i] - base_v <= 0 or not np.isfinite(a[i]):
                    continue
                av = (tpv[i] - base_pv) / (cv[i] - base_v)
                if (sd > 0 and l[i] <= av < c[i]) or (sd < 0 and h[i] >= av > c[i]):
                    out.append({"i": int(i), "side": sd, "stop": av - sd * a[i], "exit_close_at": int(end[i]), "targets": r_targets(v["exit"])})
                    break
    return out


# ---------------- intraday, 5m ----------------

def L110(df, v, sym):
    o, h, l, c = arr(df, "Open", "High", "Low", "Close")
    tod = df["tod"].to_numpy()
    rv = df["rvol"].to_numpy(float)
    same = np.r_[False, df["date"].to_numpy()[1:] == df["date"].to_numpy()[:-1]]
    r = np.where(same, c / np.r_[np.nan, c[:-1]] - 1, np.nan)
    piv = pd.DataFrame({"date": df["date"].to_numpy(), "tod": tod, "r": r}).pivot_table(index="date", columns="tod", values="r")
    sd20 = piv.rolling(20, min_periods=10).std().shift(1).stack()
    sdv = pd.Series(list(zip(df["date"], tod))).map(sd20.to_dict()).to_numpy(float)
    z = r / sdv
    end = H.session_exit(df, EOD5)
    out = []
    for i in np.flatnonzero(np.isfinite(z) & (np.abs(z) >= float(v["z"])) & (rv < 1.5) & (tod >= 585) & (tod <= 930)):
        sd = -int(np.sign(z[i]))
        rng = h[i] - l[i]
        stop = h[i] + rng if sd < 0 else l[i] - rng
        out.append({"i": int(i), "side": sd, "stop": float(stop), "exit_close_at": int(min(i + int(v["n"]), end[i]))})
    return out


# ---------------- hourly ----------------

def L27(df, v, sym):
    h, l, c = arr(df, "High", "Low", "Close")
    a = df["atr_bar"].to_numpy(float)
    n = int(v["n"])
    hh = pd.Series(h).rolling(n).max().shift(1).to_numpy()
    ll = pd.Series(l).rolling(n).min().shift(1).to_numpy()
    h10 = pd.Series(h).rolling(10).max().shift(1).to_numpy()
    l10 = pd.Series(l).rolling(10).min().shift(1).to_numpy()
    dir_ = np.sign(df["dprev_close"].to_numpy(float) - prev_daily_col(df, sym, "ema20"))
    out = []
    for i in np.flatnonzero(np.isfinite(hh) & np.isfinite(a)):
        sd = 1 if c[i] > hh[i] else -1 if c[i] < ll[i] else 0
        if not sd or sd != dir_[i]:
            continue
        od = {"i": int(i), "side": sd, "stop_dist": 2 * a[i], "max_bars": 35, "targets": r_targets(v["exit"])}
        if v["exit"] == "chan10":
            x = exit_after((c < l10) if sd > 0 else (c > h10), i, 34)
            if x is not None:
                od["exit_open_at"] = x
        out.append(od)
    return out


def _inside(df, v, sym, valid, cap):
    h, l = arr(df, "High", "Low")
    a = df["atr_bar"].to_numpy(float) if "atr_bar" in df else df["atr"].to_numpy(float)
    out = []
    for m in np.flatnonzero(np.isfinite(a[:-1]) & ((h - l)[:-1] >= a[:-1])):
        i = m + 1
        if not (h[i] <= h[m] and l[i] >= l[m]):
            continue
        od = {"i": int(i), "type": "oco", "entry_long": h[m], "entry_short": l[m], "stop_long": l[m], "stop_short": h[m],
              "valid_until": int(i + valid), "max_bars": cap if v["exit"] != "time" else 5, "targets": r_targets(v["exit"])}
        out.append(od)
    return out


def L28h(df, v, sym):
    return _inside(df, v, sym, 3, 35)  # reading: R exits capped at 35 bars (about 5 sessions), like the other 1h rules


def L28d(df, v, sym):
    return _inside(df, v, sym, 3, 5)


def L48(df, v, sym):
    c = df["Close"].to_numpy(float)
    a = df["atr_bar"].to_numpy(float)
    macd = ema(c, 12) - ema(c, 26)
    e200 = ema(c, 200)
    up = (macd > 0) & np.r_[False, macd[:-1] <= 0]
    dn = (macd < 0) & np.r_[False, macd[:-1] >= 0]
    out = []
    for i in np.flatnonzero((up | dn) & np.isfinite(a)):
        if i < 200:
            continue
        sd = 1 if up[i] else -1
        if sd * (c[i] - e200[i]) <= 0:
            continue
        od = {"i": int(i), "side": sd, "stop_dist": 2 * a[i], "max_bars": 35, "targets": r_targets(v["exit"])}
        if v["exit"] == "back":
            x = exit_after((macd < 0) if sd > 0 else (macd > 0), i, 34)
            if x is not None:
                od["exit_open_at"] = x
        out.append(od)
    return out


def _climax(df, v, sym, rv, hold):
    o, h, l, c = arr(df, "Open", "High", "Low", "Close")
    a = df["atr_bar"].to_numpy(float) if "atr_bar" in df else df["atr"].to_numpy(float)
    rng = h - l
    pos = np.where(rng > 0, (c - l) / np.where(rng > 0, rng, 1), np.nan)
    pl, ph = np.r_[np.nan, l[:-1]], np.r_[np.nan, h[:-1]]
    big = (rv >= float(v["v"])) & (rng >= 2 * a)
    # reading: "closes in the opposite third": a bar that broke the previous low and closed in its top third -> long; mirror short
    bull = big & (l < pl) & (pos >= 2 / 3)
    bear = big & (h > ph) & (pos <= 1 / 3)
    out = []
    for i in np.flatnonzero(bull | bear):
        sd = 1 if bull[i] else -1
        out.append({"i": int(i), "side": sd, "stop": l[i] if sd > 0 else h[i], "max_bars": hold, "targets": r_targets(v["exit"])})
    return out


def L66h(df, v, sym):
    return _climax(df, v, sym, df["rvol"].to_numpy(float), 21)


def L66d(df, v, sym):
    rv = (df["Volume"] / df["Volume"].rolling(20, min_periods=20).mean().shift(1)).to_numpy(float)
    return _climax(df, v, sym, rv, 3)


def _obv(df, v, sym, hold):
    c, vol = arr(df, "Close", "Volume")
    a = df["atr_bar"].to_numpy(float) if "atr_bar" in df else df["atr"].to_numpy(float)
    obv = np.cumsum(np.sign(np.diff(c, prepend=c[0])) * np.nan_to_num(vol))
    lo20 = pd.Series(c).rolling(20).min().to_numpy()
    hi20 = pd.Series(c).rolling(20).max().to_numpy()
    is_lo, is_hi = c <= lo20, c >= hi20
    out = []
    last_lo = last_hi = -10 ** 9
    for i in range(20, len(c)):
        if is_lo[i]:
            if i - 20 <= last_lo < i and obv[i] > obv[last_lo] and np.isfinite(a[i]):
                out.append({"i": i, "side": 1, "stop_dist": 1.5 * a[i], "max_bars": hold, "targets": r_targets(v["exit"])})
            last_lo = i
        if is_hi[i]:
            if i - 20 <= last_hi < i and obv[i] < obv[last_hi] and np.isfinite(a[i]):
                out.append({"i": i, "side": -1, "stop_dist": 1.5 * a[i], "max_bars": hold, "targets": r_targets(v["exit"])})
            last_hi = i
    return out


def L67h(df, v, sym):
    return _obv(df, v, sym, 35)


def L67d(df, v, sym):
    return _obv(df, v, sym, 5)


# ---------------- daily ----------------

def _mr_daily(df, v, entry_long, exit_long, entry_short=None, exit_short=None):
    a = df["atr"].to_numpy(float)
    out = []
    sides = [(1, entry_long, exit_long)]
    if v.get("side") == "both" and entry_short is not None:
        sides.append((-1, entry_short, exit_short))
    for sd, ent, ex in sides:
        for i in np.flatnonzero(ent & np.isfinite(a)):
            od = {"i": int(i), "side": sd, "stop_dist": float(v["stop"]) * a[i], "exit_close_at": int(i + 5)}
            x = exit_after(ex, i, 4)  # a close beyond the exit level on days 1-4 of the trade -> out at the next open
            if x is not None:
                od["exit_open_at"] = x
            out.append(od)
    return out


def L10(df, v, sym):
    c, s200, s5, r2 = arr(df, "Close", "sma200", "sma5", "rsi2")
    t = float(v["t"])
    return _mr_daily(df, v, (c > s200) & (r2 < t), c > s5, (c < s200) & (r2 > 100 - t), c < s5)


def L11(df, v, sym):
    c, s200, r2 = arr(df, "Close", "sma200", "rsi2")
    cum = r2 + np.r_[np.nan, r2[:-1]]
    return _mr_daily(df, v, (c > s200) & (cum < float(v["t"])), r2 > 65)


def L15(df, v, sym):
    c, s200 = arr(df, "Close", "sma200")
    m = df["Close"].rolling(20).mean().to_numpy()
    sd = df["Close"].rolling(20).std(ddof=0).to_numpy()
    pb = (c - (m - 2 * sd)) / np.where(sd > 0, 4 * sd, np.nan)
    return _mr_daily(df, v, (c > s200) & (pb < 0), c > m)


def L21(df, v, sym):
    h, l, c, s200 = arr(df, "High", "Low", "Close", "sma200")
    hh = pd.Series(h).rolling(2).max().to_numpy()
    ll = pd.Series(l).rolling(2).min().to_numpy()
    wr = np.where(hh > ll, (hh - c) / np.where(hh > ll, hh - ll, 1) * -100, np.nan)
    return _mr_daily(df, v, (c > s200) & (wr < float(v["t"])), wr > -30)


def L60(df, v, sym):
    c, s100, s5, r2 = arr(df, "Close", "sma100", "sma5", "rsi2")
    return _mr_daily(df, v, (c > s100) & (r2 < 10), c > s5)


def L26(df, v, sym):
    o, h, l = arr(df, "Open", "High", "Low")
    k = float(v["k"])
    out = []
    for i in range(1, len(o) - 1):
        rng = h[i - 1] - l[i - 1]
        if rng <= 0:
            continue
        j = i  # the order is placed at day i's open, from day i-1's completed range (signal bar = i-1)
        el = o[j] + k * rng
        es = o[j] - k * rng if v["side"] == "both" else -BIG
        od = {"i": int(j - 1), "type": "oco", "entry_long": el, "entry_short": es, "stop_long": o[j], "stop_short": o[j],
              "valid_until": int(j)}
        if v["exit"] == "close":
            od["exit_close_at"] = int(j)
        else:
            od["exit_open_at"] = int(j + 1)
        out.append(od)
    return out


def L96(df, v, sym):
    c = df["Close"].to_numpy(float)
    a = df["atr"].to_numpy(float)
    sc = np.mean([np.sign(df["Close"].pct_change(n).to_numpy()) for n in (20, 60, 120, 250)], axis=0)
    ok = np.isfinite(sc) & np.r_[False, np.isfinite(sc[:-1])]
    prev = np.r_[np.nan, sc[:-1]]
    up = ok & (prev <= 0) & (sc > 0)
    dn = ok & (prev >= 0) & (sc < 0)
    out = []
    for i in np.flatnonzero((up | dn) & np.isfinite(a)):
        out.append({"i": int(i), "side": 1 if up[i] else -1, "stop_dist": 2 * a[i], "exit_close_at": int(i + int(v["hold"]))})
    return out


def L97(df, v, sym):
    lr = np.diff(np.log(df["Close"].to_numpy(float)), prepend=np.nan)
    s = pd.Series(lr)
    ratio = (s.rolling(20).std() / s.rolling(60).std()).to_numpy()
    a = df["atr"].to_numpy(float)
    prev = np.r_[np.nan, ratio[:-1]]
    out = []
    if v["kind"] == "reversal":  # after a cross above 1.3 within the last 60 sessions, the first cross back below 1.0 -> long 5 days
        spike = (ratio > 1.3) & (prev <= 1.3)
        last = -10 ** 9
        armed = False
        for i in range(1, len(ratio)):
            if spike[i]:
                last, armed = i, True
            if armed and i - last <= 60 and ratio[i] < 1.0 <= prev[i] and np.isfinite(a[i]):
                out.append({"i": i, "side": 1, "stop_dist": 2 * a[i], "exit_close_at": i + 5})
                armed = False
        return out
    x = float(v["x"])
    for i in np.flatnonzero((ratio > x) & (prev <= x) & np.isfinite(a)):
        out.append({"i": int(i), "side": -1, "stop_dist": 2 * a[i], "exit_close_at": int(i + int(v["hold"]))})
    return out


def L100(df, v, sym):
    first, left = H.month_positions(df.index)
    mon = df.index.month.to_numpy()
    a = df["atr"].to_numpy(float)
    out = []
    n = len(df)
    for i in range(n - 1):
        j = i + 1
        if v["window"] == "end" and mon[j] in (3, 6, 9, 12) and left[j] == 3:
            ex = j + 2
        elif v["window"] == "start" and mon[j] in (1, 4, 7, 10) and first[j] == 1:
            ex = j + 2
        else:
            continue
        if ex < n and np.isfinite(a[i]):
            out.append({"i": i, "side": 1, "stop_dist": 2 * a[i], "exit_close_at": ex})
    return out


SEASON = {"crude": ((2, 15), (4, 30)), "natgas": ((9, 1), (11, 30)), "gold": ((1, 1), (1, 31))}
SEASON_SYMS = {"crude": ["USO", "CL=F"], "natgas": ["UNG"], "gold": ["GLD", "GC=F"]}


def L106(df, v, sym):
    (m1, d1), (m2, d2) = SEASON[v["window"]]
    md = df.index.month * 100 + df.index.day
    inside = (md >= m1 * 100 + d1) & (md <= m2 * 100 + d2)
    a = df["atr"].to_numpy(float)
    return [{"i": int(j - 1), "side": 1, "stop_dist": a[j - 1], "exit_close_at": int(j)} for j in np.flatnonzero(inside)
            if j >= 1 and np.isfinite(a[j - 1])]


def L107(df, v, sym):
    g = D.daily("GLD")["Close"]
    x1, x2 = D.daily("DX-Y.NYB")["Close"], D.daily("TIP")["Close"]
    r = pd.concat([g, x1, x2], axis=1, keys=["g", "d", "t"]).dropna().pct_change().dropna()
    resid = pd.Series(np.nan, index=r.index)
    Y, X = r["g"].to_numpy(), np.column_stack([np.ones(len(r)), r["d"].to_numpy(), r["t"].to_numpy()])
    for k in range(120, len(r)):
        b, *_ = np.linalg.lstsq(X[k - 120:k], Y[k - 120:k], rcond=None)  # fitted on the 120 sessions BEFORE k
        resid.iloc[k] = Y[k] - X[k] @ b
    s20 = resid.rolling(20).sum()
    zden = s20.rolling(250, min_periods=120).std().shift(1)
    z = (s20 / zden).reindex(df.index)
    last = resid.reindex(df.index)
    s20d = s20.reindex(df.index).to_numpy()
    a = df["atr"].to_numpy(float)
    zt = float(v["z"])
    out = []
    zz, ll = z.to_numpy(), last.to_numpy()
    for i in np.flatnonzero(np.isfinite(zz) & (np.abs(zz) >= zt) & np.isfinite(a)):
        if np.sign(ll[i]) == np.sign(zz[i]) or ll[i] == 0:
            continue
        sd = -int(np.sign(zz[i]))
        od = {"i": int(i), "side": sd, "stop_dist": 2 * a[i], "exit_close_at": int(i + 5)}
        x = exit_after(np.sign(s20d) != np.sign(zz[i]), i, 4)
        if x is not None:
            od["exit_open_at"] = x
        out.append(od)
    return out


def L108(df, v, sym):
    spy, rsp = D.daily("SPY")["Close"], D.daily("RSP")["Close"]
    d = (spy.pct_change(5) - rsp.pct_change(5)).dropna()
    z = ((d - d.rolling(252, min_periods=200).mean().shift(1)) / d.rolling(252, min_periods=200).std().shift(1)).reindex(df.index).to_numpy()
    a = df["atr"].to_numpy(float)
    out = []
    for i in np.flatnonzero(np.isfinite(z) & (np.abs(z) >= 2) & np.isfinite(a)):
        out.append({"i": int(i), "side": -int(np.sign(z[i])), "stop_dist": 2 * a[i], "exit_close_at": int(i + int(v["hold"]))})
    return out


# ---------------- stocks, cross-sectional ----------------

def L23(frames, v):
    from research.strategies._daily import last_of_week
    closes = pd.DataFrame({s: f["Close"] for s, f in frames.items()})
    above = pd.DataFrame({s: f["Close"] > f["sma200"] for s, f in frames.items()}).reindex(closes.index).fillna(False)
    r5 = closes.pct_change(5)
    fri = last_of_week(closes)
    out = {s: [] for s in frames}
    pos = {s: {t: k for k, t in enumerate(f.index)} for s, f in frames.items()}
    for t in closes.index[fri]:
        cand = r5.loc[t][above.loc[t]].dropna().sort_values()
        for s in cand.index[: int(v["n"])]:
            f, k = frames[s], pos[s].get(t)
            if k is None or k + 1 >= len(f):
                continue
            wk = f.index.to_period("W-FRI")
            nxt = np.flatnonzero(wk == wk[k + 1])
            a = f["atr"].iloc[k]
            if np.isfinite(a):
                out[s].append({"i": k, "side": 1, "stop_dist": 2 * a, "exit_close_at": int(nxt[-1])})
    return out


def L57(frames, v):
    q = D.daily("QQQ")["Close"]
    closes = pd.DataFrame({s: f["Close"] for s, f in frames.items()})
    rel = closes.pct_change(5).sub(q.reindex(closes.index).pct_change(5), axis=0)
    out = {s: [] for s in frames}
    pos = {s: {t: k for k, t in enumerate(f.index)} for s, f in frames.items()}
    for t in closes.index:
        top = rel.loc[t].dropna().sort_values(ascending=False).index[:5]
        for s in top:
            f, k = frames[s], pos[s].get(t)
            if k is None:
                continue
            c = f["Close"].to_numpy(float)
            for j in range(k + 1, min(k + 6, len(c) - 1)):  # reading: the first down close within the next 5 sessions
                if c[j] < c[j - 1]:
                    a = f["atr"].iloc[j]
                    if np.isfinite(a):
                        out[s].append({"i": j, "side": 1, "stop_dist": 2 * a, "exit_close_at": j + 3,
                                       "targets": r_targets(v["exit"])})
                    break
    for s in out:  # one signal per stock per day
        seen, keep = set(), []
        for od in sorted(out[s], key=lambda x: x["i"]):
            if od["i"] not in seen:
                seen.add(od["i"])
                keep.append(od)
        out[s] = keep
    return out


# ---------------- the registry ----------------

def S(id_, cat, name, tf, syms, params, fn=None, cross=None, oos=None):
    return {"id": id_, "cat": cat, "name": name, "tf": tf, "syms": syms, "params": params, "fn": fn, "cross": cross}


STRATS = [
    S("L06", "6", "Initial Balance breakout", "15m", INTRA8, {"w": [0.5, 0.75, "none"], "exit": ["1R", "2R", "eod"]}, L06),
    S("L07", "7", "Opening-drive pullback", "15m", INTRA8, {"d": [0.3, 0.5], "exit": ["1.5R", "2R", "eod"]}, L07),
    S("L09", "9", "Power hour", "15m", INTRA8, {"m": [0.5, 1.0], "s": [1, 2]}, L09),
    S("L98", "98", "Leveraged-ETF close flow", "15m", US4, {"t": [0.75, 1.0], "s": [1, 2]}, L98),
    S("L32", "32", "Pre-FOMC drift", "15m", US4, {"s": [1, 2]}, L32),
    S("L58", "58", "EIA inventory momentum", "15m", ["USO"], {"exit": ["1R", "2R", "1200"]}, L58),
    S("L109", "109", "First-15-minute reversal after a big gap", "15m", INTRA8, {"g": [0.5, 1.0], "exit": ["fill", "2R", "1045"]}, L109),
    S("L47", "47", "EMA 9/21 cross + VWAP (benchmark)", "15m", INTRA8, {"exit": ["2R", "cross", "eod"]}, L47),
    S("L46m", "46", "Supertrend 15m", "15m", INTRA8, {"m": [2, 3], "exit": ["flip", "2R"]}, L46m),
    S("L49m", "49", "Engulfing at a key level 15m", "15m", INTRA8, {"exit": ["1R", "2R", "eod"]}, L49m),
    S("L50m", "50", "Pin bar at a key level 15m", "15m", INTRA8, {"w": [2, 3], "exit": ["1R", "2R", "eod"]}, L50m),
    S("L64", "64", "Value-area 80% rule", "15m", INTRA8, {"k": [2, 4], "stop": ["extreme", "atr"]}, L64),
    S("L65", "65", "Anchored VWAP retest", "15m", INTRA8, {"exit": ["2R", "eod"]}, L65),
    S("L110", "110", "Liquidity-provider fade", "5m", US4, {"z": [3, 4], "n": [3, 6]}, L110),
    S("L27", "27", "Donchian 1h with the daily trend", "1h", INTRA8, {"n": [20, 40], "exit": ["chan10", "2R", "3R"]}, L27),
    S("L28h", "28", "Inside-bar breakout 1h", "1h", INTRA8, {"exit": ["1R", "2R", "time"]}, L28h),
    S("L46h", "46", "Supertrend 1h", "1h", INTRA8, {"m": [2, 3], "exit": ["flip", "2R"]}, L46h),
    S("L48", "48", "MACD zero cross 1h", "1h", INTRA8, {"exit": ["2R", "3R", "back"]}, L48),
    S("L49h", "49", "Engulfing at a key level 1h", "1h", INTRA8, {"exit": ["1R", "2R", "eod"]}, L49h),
    S("L50h", "50", "Pin bar at a key level 1h", "1h", INTRA8, {"w": [2, 3], "exit": ["1R", "2R", "eod"]}, L50h),
    S("L66h", "66", "Volume climax reversal 1h", "1h", INTRA8, {"v": [3, 4], "exit": ["2R", "time"]}, L66h),
    S("L67h", "67", "OBV divergence 1h", "1h", INTRA8, {"exit": ["2R", "time"]}, L67h),
    S("L10", "10", "RSI(2)", "1d", DAILY6, {"t": [5, 10], "side": ["long", "both"], "stop": [1.5, 2]}, L10),
    S("L11", "11", "Cumulative RSI(2)", "1d", DAILY6, {"t": [35, 45], "stop": [1.5, 2]}, L11),
    S("L15", "15", "Bollinger %b", "1d", DAILY6, {"stop": [1.5, 2]}, L15),
    S("L21", "21", "Williams %R(2)", "1d", DAILY6, {"t": [-95, -90], "stop": [1.5, 2]}, L21),
    S("L26", "26", "Williams volatility breakout", "1d", DAILY6, {"k": [0.4, 0.6, 0.8], "side": ["long", "both"], "exit": ["close", "open"]}, L26),
    S("L28d", "28", "Inside-bar breakout daily", "1d", DAILY6, {"exit": ["1R", "2R", "time"]}, L28d),
    S("L66d", "66", "Volume climax reversal daily", "1d", ETF8, {"v": [3, 4], "exit": ["2R", "time"]}, L66d),
    S("L67d", "67", "OBV divergence daily", "1d", ETF8, {"exit": ["2R", "time"]}, L67d),
    S("L96", "96", "CTA trigger flips", "1d", DAILY6, {"hold": [1, 3]}, L96),
    S("L97", "97", "Vol-control deleveraging", "1d", DAILY6, {"kind": ["short", "reversal"], "x": [1.3, 1.5], "hold": [1, 5]}, L97),
    S("L100", "100", "Quarter-end and turn-of-quarter", "1d", DAILY6, {"window": ["end", "start"]}, L100),
    S("L60", "60", "Crude RSI(2)", "1d", ["USO", "CL=F"], {"stop": [1.5, 2]}, L60),
    S("L106c", "106", "Crude seasonality day trades", "1d", SEASON_SYMS["crude"], {"window": ["crude"]}, L106),
    S("L106n", "106", "Natural gas seasonality day trades", "1d", SEASON_SYMS["natgas"], {"window": ["natgas"]}, L106),
    S("L106g", "106", "Gold seasonality day trades", "1d", SEASON_SYMS["gold"], {"window": ["gold"]}, L106),
    S("L107", "107", "Gold vs the dollar and real yields", "1d", ["GLD"], {"z": [2, 2.5]}, L107),
    S("L108", "108", "Index dispersion (SPY vs RSP)", "1d", ["SPY", "QQQ"], {"hold": [1, 3]}, L108),
    S("L23", "23", "One-week losers (stocks)", "1d", "stocks", {"n": [3, 5]}, cross=L23),
    S("L57", "57", "Sector-leader pullback (stocks)", "1d", "stocks", {"exit": ["time", "2R"]}, cross=L57),
]


def variants(st) -> list:
    """Every grid combination. L97's reversal variant takes no x / hold (one variant), per PREREG."""
    keys = list(st["params"])
    out = []
    for vals in product(*[st["params"][k] for k in keys]):
        v = dict(zip(keys, vals))
        if st["id"] == "L97" and v["kind"] == "reversal":
            if (v["x"], v["hold"]) != (1.3, 5):
                continue
        out.append(v)
    return out


def vid(v) -> str:
    return "|".join(f"{k}={v[k]}" for k in v)


def neighbours(st, v) -> list:
    """Variants one grid step away on exactly one parameter."""
    out = []
    allv = {vid(x) for x in variants(st)}
    for k, vals in st["params"].items():
        p = vals.index(v[k])
        for q in (p - 1, p + 1):
            if 0 <= q < len(vals):
                w = dict(v)
                w[k] = vals[q]
                if vid(w) in allv:
                    out.append(w)
    return out

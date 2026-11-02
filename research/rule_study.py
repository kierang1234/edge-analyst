"""Simulated trades for the day-trade direction rules and alternatives.
Entry next bar open; stop = STOP_ATR x ATR(exec); TP = RR x risk; exit at window end if neither.
A bar touching both stop and target counts as a stop. Results in R."""
import sys, warnings
warnings.filterwarnings("ignore")
sys.path.insert(0, ".")
sys.path.insert(0, sys.argv[0].rsplit("/", 1)[0])
import numpy as np, pandas as pd
from numpy.lib.stride_tricks import sliding_window_view

from bias_study import scores, atr
from quantscreen.providers import YahooProvider
from quantscreen.bias import _resample

FUT = ["NQ=F", "ES=F", "YM=F", "RTY=F", "GC=F", "CL=F", "EURUSD=X", "GBPUSD=X", "BTC-USD", "ETH-USD", "SI=F", "^GDAXI"]

def sim(df, sig, side, stop_atr, rr, win):
    o, h, l, c = (df[k].to_numpy(float) for k in ("Open", "High", "Low", "Close"))
    a = atr(df).to_numpy()
    idx = np.nonzero(sig.to_numpy()[: len(c) - win - 1] & (a[: len(c) - win - 1] > 0))[0]
    if len(idx) < 20: return None
    e, r = o[idx + 1], stop_atr * a[idx]
    H, L = sliding_window_view(h[1:], win)[idx], sliding_window_view(l[1:], win)[idx]
    fav, adv = (H, L) if side > 0 else (-L, -H)
    ee, rr_ = (side * e)[:, None], r[:, None]
    first = lambda m: np.where(m.any(1), m.argmax(1), win)
    ts, tt = first(adv <= ee - rr_), first(fav >= ee + rr * rr_)
    res = np.where(tt < ts, rr, np.where(ts < win, -1.0, np.clip(side * (c[idx + win] - e) / r, -1, rr)))
    return res

def frame(feed, base):
    if base == "15m":
        df = YahooProvider(feed).prices("60d", "15m")
    else:
        df = YahooProvider(feed).prices("730d", "1h")
    df = df[["Open","High","Low","Close","Volume"]].dropna()
    df = df[~df.index.duplicated()]
    df.index = df.index.tz_convert("America/New_York")
    naive = df.tz_localize(None)
    s_exec = scores(df)
    h1 = _resample(naive, "1h"); h4 = _resample(naive, "4h")
    s1 = scores(h1).shift(1).reindex(naive.index, method="ffill")  # last COMPLETED bar only
    s4 = scores(h4).shift(1).reindex(naive.index, method="ffill")
    d = YahooProvider(feed).prices("max"); d = d[["Open","High","Low","Close","Volume"]].dropna(); d.index = d.index.tz_localize(None) if d.index.tz is not None else d.index
    sd = scores(d).shift(1).reindex(naive.index.normalize(), method="ffill"); sd.index = naive.index
    w = _resample(d, "W-FRI"); sw = scores(w).shift(1)
    sw = sw.reindex(naive.index.normalize(), method="ffill"); sw.index = naive.index
    # session VWAP (futures day from 18:00 ET)
    day = (df.index + pd.Timedelta(hours=6)).date
    tp = (df["High"] + df["Low"] + df["Close"]) / 3
    v = df["Volume"].replace(0, np.nan)
    if v.notna().sum() < len(v) * 0.5: v = pd.Series(1.0, index=df.index)
    vw = (tp * v).groupby(day).cumsum() / v.groupby(day).cumsum()
    out = pd.DataFrame({"ex": s_exec.values, "h1": s1.values, "h4": s4.values, "d": sd.values, "w": sw.values,
                        "c": df["Close"].values, "vwap": vw.values}, index=df.index)
    return df, out

base = sys.argv[1] if len(sys.argv) > 1 else "15m"
STOP, RR, WIN = (1.5, 2, 16) if base == "15m" else (1.2, 2, 8)
rows = {}
for f in FUT:
    try:
        df, x = frame(f, base)
    except Exception as e:
        print(f, "ERR", e); continue
    htf = 0.35 * x.h1 + 0.35 * x.h4 + 0.30 * x.d
    ltf = x.ex
    above = x.c >= x.vwap
    sw = 0.5 * x.w + 0.5 * x.d
    V = {
        "all bars long (baseline)": (pd.Series(True, index=x.index), 1),
        "all bars short (baseline)": (pd.Series(True, index=x.index), -1),
        "CURRENT long: htf>=2, ltf>=0, >VWAP": ((htf >= 2) & (ltf >= 0) & above, 1),
        "CURRENT short: htf<=-2, ltf<=0, <VWAP": ((htf <= -2) & (ltf <= 0) & ~above, -1),
        "weekly+daily up, long": (sw >= 2, 1),
        "weekly+daily down, short": (sw <= -2, -1),
        "weekly+daily up, buy intraday dip (ltf<=-2)": ((sw >= 2) & (ltf <= -2), 1),
        "weekly+daily up, dip + below VWAP": ((sw >= 2) & (ltf <= -2) & ~above, 1),
        "weekly+daily down, sell intraday rally (ltf>=2)": ((sw <= -2) & (ltf >= 2), -1),
        "htf>=2 & weekly up & ltf>=0 & >VWAP": ((htf >= 2) & (x.w >= 2) & (ltf >= 0) & above, 1),
        "htf<=-2 & weekly down & ltf<=0 & <VWAP": ((htf <= -2) & (x.w <= -2) & (ltf <= 0) & ~above, -1),
        "CURRENT long + weekly not bearish (w>-2)": ((htf >= 2) & (ltf >= 0) & above & (x.w > -2), 1),
        "CURRENT short + weekly not bullish (w<2)": ((htf <= -2) & (ltf <= 0) & ~above & (x.w < 2), -1),
        "CURRENT long but weekly bearish": ((htf >= 2) & (ltf >= 0) & above & (x.w <= -2), 1),
        "CURRENT short but weekly bullish": ((htf <= -2) & (ltf <= 0) & ~above & (x.w >= 2), -1),
        "1H oversold fade: h1<=-4, long": ((x.h1 <= -4), 1),
        "1H overbought fade: h1>=4, short": ((x.h1 >= 4), -1),
        "weekly up + 1H<=-4, long": ((x.w >= 2) & (x.h1 <= -4), 1),
    }
    for name, (sig, side) in V.items():
        r = sim(df, sig.fillna(False), side, STOP, RR, WIN)
        if r is not None: rows.setdefault(name, []).append(r)
print(f"{base} exec bars, stop {STOP} ATR, TP {RR}R, window {WIN} bars, {len(FUT)} markets")
out = []
for name, rs in rows.items():
    r = np.concatenate(rs)
    out.append((name, len(r), (r > 0).mean() * 100, (r >= RR - 1e-9).mean() * 100, r.mean(), r.std() / np.sqrt(len(r))))
print(pd.DataFrame(out, columns=["rule", "n", "profit%", "TP%", "avgR", "se"]).round(3).to_string(index=False))

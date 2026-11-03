"""Trade-plan rules tested on history: entry signals, a trade simulator that charges the spread,
and the vectorised trend score used to filter by the weekly trend.

Results are in R (multiples of the risk taken). Trades don't overlap: a new one only starts
after the previous one has closed, the way one trader would actually take them.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from numpy.lib.stride_tricks import sliding_window_view

from .bias import _resample

# Typical round-trip cost (spread + slippage) in price units for a retail CFD / stock account
COST = {"US100": 2.0, "US500": 0.6, "US30": 3.0, "US2000": 0.5, "DE40": 1.6, "UK100": 1.2, "JP225": 10.0,
        "GOLD": 0.4, "SILVER": 0.035, "OIL": 0.04, "EURUSD": 0.0001, "GBPUSD": 0.00015, "USDJPY": 0.015,
        "BTCUSD": 45.0, "ETHUSD": 3.0, "QQQ": 0.03, "SPY": 0.03}
STOCK_COST_PCT = 0.0006  # stocks without an entry above: 0.06% of price round trip

ENTRY_TEXT = {
    "trend": "trend continuation: close and 8-EMA on the trend side of a sloping 21-EMA",
    "pullback": "pullback: price dips to the 21-EMA in a trend and closes back on the trend side",
    "breakout": "breakout: close beyond the last 20 bars' high / low with the 21-EMA sloping that way",
}


def cost_for(symbol: str, price: float) -> float:
    return COST.get(symbol.upper(), STOCK_COST_PCT * price)


def atr_series(df: pd.DataFrame, n: int = 14) -> pd.Series:
    c = df["Close"]
    tr = pd.concat([df["High"] - df["Low"], (df["High"] - c.shift()).abs(), (df["Low"] - c.shift()).abs()], axis=1).max(axis=1)
    return tr.rolling(n).mean()


def _rsi(c: pd.Series, n: int = 14) -> pd.Series:
    d = c.diff()
    up = d.clip(lower=0).ewm(alpha=1 / n, adjust=False).mean()
    dn = (-d.clip(upper=0)).ewm(alpha=1 / n, adjust=False).mean()
    return 100 - 100 / (1 + up / dn.replace(0, np.nan))


def trend_scores(df: pd.DataFrame, k: int = 3) -> pd.Series:
    """bias.score_frame on every bar (-7..+7): EMAs, slope, MACD, RSI and swing structure,
    with each swing point counted only once it's confirmed k bars later."""
    c, h, l = df["Close"], df["High"], df["Low"]
    e8, e21, e50 = (c.ewm(span=s, adjust=False).mean() for s in (8, 21, 50))
    macd = c.ewm(span=12, adjust=False).mean() - c.ewm(span=26, adjust=False).mean()
    hist = macd - macd.ewm(span=9, adjust=False).mean()
    r, slope = _rsi(c), e21 / e21.shift(5) - 1
    sgn = lambda up, dn: up.astype(int) - dn.astype(int)
    pts = [sgn(c > e21, c < e21), sgn(e8 > e21, e8 < e21), sgn(e21 > e50, e21 < e50), sgn(slope > .002, slope < -.002),
           sgn(hist > 0, hist < 0), sgn(r > 55, r < 45)]
    pos = np.arange(len(df))

    def confirmed(mask, px):
        v = pd.Series(np.where(mask, px.to_numpy(), np.nan))
        v = v.shift(k)  # known k bars later
        last = v.ffill()
        prev = v.where(v.notna()).dropna().shift(1).reindex(pos).ffill()
        return last.to_numpy(), prev.to_numpy()

    hi = (h == h.rolling(2 * k + 1, center=True).max()).to_numpy()
    lo = (l == l.rolling(2 * k + 1, center=True).min()).to_numpy()
    lh, ph = confirmed(hi, h)
    ll, pl = confirmed(lo, l)
    with np.errstate(invalid="ignore"):
        hh, hl = lh > ph, ll > pl
        known = ~np.isnan(lh) & ~np.isnan(ph) & ~np.isnan(ll) & ~np.isnan(pl)
    pts.append(pd.Series((hh & hl).astype(int) - ((~hh) & (~hl) & known).astype(int), index=df.index))
    return sum(pts) / len(pts) * 7


def weekly_score(df: pd.DataFrame, daily: pd.DataFrame) -> pd.Series:
    """Each bar of df gets the trend score of the last COMPLETED week (no look-ahead)."""
    d = daily.copy()
    d.index = d.index.tz_localize(None) if d.index.tz is not None else d.index
    w = trend_scores(_resample(d, "W-FRI"))
    days = pd.DatetimeIndex(pd.to_datetime(pd.Index(df.index).map(lambda t: t.date()))) - pd.Timedelta(days=1)
    pos = w.index.searchsorted(days, side="right") - 1
    vals = np.where(pos >= 0, w.to_numpy()[np.clip(pos, 0, None)], np.nan)
    return pd.Series(vals, index=df.index)


def signals(df: pd.DataFrame, entry: str, side: int, wk: pd.Series | None = None) -> np.ndarray:
    c, h, l = df["Close"], df["High"], df["Low"]
    e8, e21 = c.ewm(span=8, adjust=False).mean(), c.ewm(span=21, adjust=False).mean()
    a = atr_series(df)
    up = side * (e21 - e21.shift(5)) > 0
    if entry == "trend":
        s = (side * (c - e21) > 0) & (side * (e8 - e21) > 0) & up
    elif entry == "pullback":
        touch = (l <= e21 + 0.1 * a) if side > 0 else (h >= e21 - 0.1 * a)
        s = (side * (e8 - e21) > 0) & up & touch & (side * (c - e21) > 0)
    else:  # breakout
        edge = h.shift(1).rolling(20).max() if side > 0 else l.shift(1).rolling(20).min()
        s = (side * (c - edge) > 0) & up
    if wk is not None:
        s &= (wk * side > -2).fillna(False)
    s &= a > 0
    out = s.fillna(False).to_numpy()
    out[:60] = False
    return out


def simulate(df: pd.DataFrame, sig: np.ndarray, side: int, stop_atr: float, rr: float, win: int,
             cost: float = 0.0, detail: bool = False) -> tuple:
    """Non-overlapping trades: enter at the next bar's open, stop stop_atr x ATR away, target rr x
    risk, else close after win bars. A bar touching both counts as stopped; a gap through the
    stop fills at the open. Returns (R per trade after cost, signal timestamps)."""
    o, h, l, c = (df[k].to_numpy(float) for k in ("Open", "High", "Low", "Close"))
    a = atr_series(df).to_numpy()
    n = len(c)
    idx = np.nonzero(sig[: n - win - 1])[0]
    if not len(idx):
        return (np.array([]), df.index[:0]) + ((np.array([]),) if detail else ())
    e, r = o[idx + 1], stop_atr * a[idx]
    H, L, O = (sliding_window_view(x[1:], win)[idx] for x in (h, l, o))
    fav, adv, op = (H, L, O) if side > 0 else (-L, -H, -O)
    ee, rr_ = (side * e)[:, None], r[:, None]
    first = lambda m: np.where(m.any(1), m.argmax(1), win)
    ts, tt = first(adv <= ee - rr_), first(fav >= ee + rr * rr_)
    j = np.minimum(ts, win - 1)
    stop_r = np.minimum(-1.0, (op[np.arange(len(idx)), j] - ee[:, 0]) / r)
    end_r = np.clip(side * (c[idx + win] - e) / r, -1, rr)
    res = np.where(tt < ts, rr, np.where(ts < win, stop_r, end_r)) - cost / r
    exit_bar = idx + 1 + np.minimum(np.minimum(ts, tt), win - 1)
    keep, last = [], -1
    for k in range(len(idx)):  # one trade at a time
        if idx[k] > last:
            keep.append(k)
            last = exit_bar[k]
    keep = np.array(keep)
    kind = np.where(tt < ts, 1, np.where(ts < win, -1, 0))
    return (res[keep], df.index[idx[keep]]) + ((kind[keep],) if detail else ())


# ---------------------------------------------------------------- tested templates
# One plan per holding time, chosen across all 16 scan markets on the first 60% of history and
# checked on the last 40% (research/plan_study.py, Nov 2026). (n, avg R after spreads) for
# in-sample and out-of-sample, longs (+1) and shorts (-1). Only the 1-week long held up.
TEMPLATES = {
    "15m": {"entry": "breakout", "stop": 2.0, "rr": 3.0, "tested": {1: ((3044, -.181), (1351, -.187)), -1: ((702, -.169), (1272, -.217))}},
    "1h": {"entry": "trend", "stop": 2.0, "rr": 3.0, "tested": {1: ((3094, -.122), (1376, -.115)), -1: ((731, -.091), (1261, -.095))}},
    "hours": {"entry": "breakout", "stop": 2.0, "rr": 3.0, "tested": {1: ((3555, -.002), (2026, -.023)), -1: ((922, -.028), (889, -.059))}},
    "day": {"entry": "breakout", "stop": 2.0, "rr": 3.0, "tested": {1: ((2602, .031), (1511, -.058)), -1: ((716, -.063), (686, -.045))}},
    "week": {"entry": "breakout", "stop": 1.0, "rr": 3.0, "tested": {1: ((861, .123), (604, .098)), -1: ((296, .081), (161, -.083))}},
}
SHRINK_N = 40  # a market's own record counts as much as the all-markets result once it has 40 trades


def pooled(tpl: dict, side: int) -> dict:
    (ni, ri), (no, ro) = tpl["tested"][side]
    return {"n": ni + no, "exp_r": round((ni * ri + no * ro) / (ni + no), 3), "is": ri, "os": ro,
            "holds_up": ri > 0 and ro > 0}


def market_edge(hist: pd.DataFrame, daily: pd.DataFrame, side: int, tpl: dict, bars: int, cost: float,
                split: float = 0.6) -> dict:
    """This market's own record with the template (spread charged), and an estimate that leans on
    the all-markets result while the market's sample is small."""
    wk = weekly_score(hist, daily)
    sig = signals(hist, tpl["entry"], side, wk)
    res, t, kind = simulate(hist, sig, side, tpl["stop"], tpl["rr"], bars, cost, detail=True)
    pool = pooled(tpl, side)
    out = {"n": int(len(res)), "pooled": pool}
    if len(res):
        cut = hist.index[int(len(hist) * split)]
        ins = np.asarray(t < cut)
        out.update({
            "p_profit": round(float((res > 0).mean()) * 100, 1),
            "p_tp1": round(float((kind == 1).mean()) * 100, 1),
            "p_stop": round(float((kind == -1).mean()) * 100, 1),
            "own_r": round(float(res.mean()), 3),
            "own_is": round(float(res[ins].mean()), 3) if ins.any() else None,
            "own_os": round(float(res[~ins].mean()), 3) if (~ins).any() else None,
        })
    own = out.get("own_r", 0.0)
    out["exp_r"] = round((len(res) * own + SHRINK_N * pool["exp_r"]) / (len(res) + SHRINK_N), 3)
    return out

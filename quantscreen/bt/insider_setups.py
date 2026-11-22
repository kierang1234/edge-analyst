"""The user's high-win-rate short-term setups with insider confluence (strategy book S35-S39, 22 Nov 2026), plus the A+ checklist.

All on completed daily bars (S37 on 15m bars), filings by their public filing date (a filing counts from the day AFTER its
filing date, so an after-hours filing is never used on its own day). Each order carries `flags` for the A+ checklist items that
can be checked on history; the walk-forward menu compares the plain setup with "A+ only" (every checkable item passes).

Checklist items checked: 1 SPY and QQQ above a rising 20-day EMA (longs; below a falling one for shorts); 2 average volume of
1M+ shares over 20 days; 4-6 insider rules of the setup; 7 the setup itself; 8 close above a rising 200-day SMA (longs; below a
falling one for shorts); 9-10 the setup's trigger and stop; 11 no 20-day high / 50-day / 200-day average between entry and
+1.5R (longs; mirrored for shorts). Not checkable on history (so not in the backtest, applied on live cards): 3 earnings and
macro events (dates stored only from 2021 / 2025, earnings for 30 stocks); 10b5-1 plan footnotes on sales; 12 the daily -2R cap
and position size (the Risk dialog enforces them)."""
from __future__ import annotations

import numpy as np
import pandas as pd

from .rules import _hm, atr, day_info, session_vwap

CSUITE = r"CEO|Chief Executive|CFO|Chief Financial|President|COO|Chief Operating"


def _rsi2(c: pd.Series) -> np.ndarray:
    d = c.diff()
    up = d.clip(lower=0).ewm(alpha=1 / 2, adjust=False).mean()
    dn = (-d.clip(upper=0)).ewm(alpha=1 / 2, adjust=False).mean()
    return (100 - 100 / (1 + up / dn.replace(0, np.nan))).to_numpy()


def _days(idx: pd.DatetimeIndex) -> np.ndarray:
    return pd.DatetimeIndex(idx.tz_convert(None) if idx.tz is not None else idx).normalize().to_numpy()


class Insiders:
    """One stock's open-market filings, usable from the day after the filing date."""

    def __init__(self, rows: pd.DataFrame | None):
        if rows is None or rows.empty:
            self.t = pd.DataFrame(columns=["day", "owner", "code", "value", "title", "rel"])
            return
        r = rows.copy()
        r["day"] = pd.to_datetime(r["filing_date"], errors="coerce").dt.normalize() + pd.Timedelta(days=1)
        r["value"] = pd.to_numeric(r["value"], errors="coerce").fillna(0)
        self.t = pd.DataFrame({"day": r["day"], "owner": r["owner_cik"].fillna(r["owner"]), "code": r["code"], "value": r["value"],
                               "title": r["title"].fillna(""), "rel": r["relationship"].fillna("")}).dropna(subset=["day"]).sort_values("day")

    def window(self, day, n_days: int, code: str) -> pd.DataFrame:
        t = self.t
        return t[(t["code"] == code) & (t["day"] <= day) & (t["day"] > day - np.timedelta64(n_days, "D"))]

    def buyers(self, day, n_days):
        return self.window(day, n_days, "P")

    def sellers(self, day, n_days):
        return self.window(day, n_days, "S")


def _market(ctx: dict, days: np.ndarray, side: int) -> np.ndarray:
    """Checklist 1: SPY and QQQ above a rising 20-day EMA (longs) or below a falling one (shorts), on the signal day's close."""
    ok = np.ones(len(days), bool)
    for s in ("SPY", "QQQ"):
        e = ctx[s]
        pos = e.index.searchsorted(days, side="right") - 1
        good = pos >= 1
        c, em, em_prev = (np.full(len(days), np.nan) for _ in range(3))
        c[good], em[good], em_prev[good] = e["c"].to_numpy()[pos[good]], e["ema"].to_numpy()[pos[good]], e["ema"].to_numpy()[pos[good] - 1]
        ok &= (c > em) & (em > em_prev) if side > 0 else (c < em) & (em < em_prev)
    return ok


def market_context(store) -> dict:
    out = {}
    for s in ("SPY", "QQQ"):
        d = store.load(s, "1d")
        out[s] = pd.DataFrame({"c": d["Close"].to_numpy(), "ema": d["Close"].ewm(span=20, adjust=False).mean().to_numpy()},
                              index=_days(d.index))
    return out


def _checks(df, i, side, entry, stop, mkt_ok, sma200, sma200_prev, sma50, hi20, lo20, adv) -> dict:
    risk = abs(entry - stop)
    tgt = entry + side * 1.5 * risk
    blockers = [hi20[i], sma50[i], sma200[i]] if side > 0 else [lo20[i], sma50[i], sma200[i]]
    clear = all(not (side * (b - entry) > 0 and side * (tgt - b) > 0) for b in blockers if not np.isnan(b))
    c = df["Close"].to_numpy()[i]
    htf = (c > sma200[i] and sma200[i] > sma200_prev[i]) if side > 0 else (c < sma200[i] and sma200[i] < sma200_prev[i])
    return {"market": bool(mkt_ok), "liquid": bool(adv[i] >= 1e6), "htf": bool(htf), "clear_path": bool(clear)}


def orders(df: pd.DataFrame, cfg: dict, symbol: str, ins: Insiders, ctx: dict) -> list:
    rule = cfg["entry"]["rule"]
    if rule == "vwap_reclaim_filing":
        return _vwap_reclaim(df, cfg, symbol, ins, ctx)
    if len(df) < 260:
        return []
    o, h, l, c, v = (df[x].to_numpy(float) for x in ("Open", "High", "Low", "Close", "Volume"))
    cs = df["Close"]
    a = atr(df)
    days = _days(df.index)
    sma200 = cs.rolling(200).mean().to_numpy()
    sma200_prev = np.r_[np.nan * np.ones(10), sma200[:-10]]  # rising = above its value 10 days ago
    sma50, sma100 = cs.rolling(50).mean().to_numpy(), cs.rolling(100).mean().to_numpy()
    hi20, lo20 = df["High"].shift(1).rolling(20).max().to_numpy(), df["Low"].shift(1).rolling(20).min().to_numpy()
    adv = df["Volume"].rolling(20).mean().to_numpy()
    side = -1 if rule == "bull_trap_short" else 1
    mkt = _market(ctx, days, side)
    rsi2 = _rsi2(cs)
    ema5 = cs.ewm(span=5, adjust=False).mean().to_numpy()
    ema10 = cs.ewm(span=10, adjust=False).mean().to_numpy()
    out = []
    for i in range(201, len(df) - 1):
        if np.isnan(a[i]):
            continue
        day = days[i]
        od = None
        if rule == "spring":  # 1: undercut of the 20-day support, close back above, insider buys of $100k+ in 14 days
            sup = lo20[i]
            if not (l[i] < sup < c[i]):
                continue
            b = ins.buyers(day, 14)
            if b["value"].sum() < 1e5:
                continue
            stop = l[i] - 0.05 * a[i]
            od = {"i": i, "side": 1, "type": "market", "stop": stop, "valid_until": i + 1, "max_bars": 7}
            insider_ok = True
        elif rule == "rsi2_snapback":  # 2: 3+ red closes, RSI(2) < 10 or 2 ATR under the 10-day EMA, insider buy in 30 days, no cluster selling
            if not (c[i] < c[i - 1] < c[i - 2] < c[i - 3]) or not (rsi2[i] < 10 or c[i] < ema10[i] - 2 * a[i]):
                continue
            if ins.buyers(day, 30).empty:
                continue
            stop = c[i] - 1.5 * a[i]
            exit_k = None  # exit at the first close back above the 5-day EMA (at most 5 days)
            for k in range(i + 1, min(i + 6, len(df))):
                if c[k] > ema5[k]:
                    exit_k = k
                    break
            od = {"i": i, "side": 1, "type": "market", "stop_dist": 1.5 * a[i], "valid_until": i + 1,
                  "max_bars": (exit_k - i) if exit_k else 5}
            insider_ok = ins.sellers(day, 30)["owner"].nunique() < 3
        elif rule == "gap_down_demand":  # 4: gap below yesterday's low into a rising 100/200-day average, close in the top third, 2+ insiders buying in 10 trading days
            if not (o[i] < l[i - 1]) or h[i] == l[i] or (c[i] - l[i]) / (h[i] - l[i]) < 2 / 3:
                continue
            near = [m for m in (sma100[i], sma200[i]) if not np.isnan(m) and abs(l[i] - m) <= 0.5 * a[i]]
            if not near:
                continue
            if ins.buyers(day, 14)["owner"].nunique() < 2:
                continue
            stop = l[i] - 0.05 * a[i]
            od = {"i": i, "side": 1, "type": "market", "stop": stop, "valid_until": i + 1, "max_bars": 10}
            insider_ok = True
        elif rule == "bull_trap_short":  # 5: a push above the 20-day high that closes back below on 1.5x volume, 3+ insiders selling in 7 days
            res = hi20[i]
            if not (h[i] > res > c[i]) or v[i] < 1.5 * np.nanmean(v[max(0, i - 50):i]):
                continue
            if ins.sellers(day, 7)["owner"].nunique() < 3:
                continue
            od = {"i": i, "side": -1, "type": "stop", "entry": l[i], "stop": h[i] + 0.05 * a[i], "valid_until": i + 2, "max_bars": 6}
            insider_ok = True
        if od is None:
            continue
        entry = od.get("entry", c[i])
        stop = od.get("stop", entry - od["side"] * od.get("stop_dist", 0))
        flags = _checks(df, i, od["side"], entry, stop, mkt[i], sma200, sma200_prev, sma50, hi20, lo20, adv)
        flags["insider"] = bool(insider_ok)
        flags["a_plus"] = all(flags.values())
        od.update(flags=flags, exit_by=None, atr=float(a[i]))
        out.append(od)
    return out


def _vwap_reclaim(df, cfg, symbol, ins, ctx) -> list:
    """3: the first session after a CEO / CFO open-market purchase of $250k+ was filed: let the open wash out (a new low after
    09:30), then buy the first 15m close back above session VWAP after 10:00 on higher volume than the bar before (a higher low
    than the washout). Stop under the washout low; half at 1.5R, half at 2R; hold up to 3 sessions."""
    if len(df) < 300:
        return []
    d = day_info(df)
    vw = session_vwap(df, d)
    o, h, l, c, v = (df[x].to_numpy(float) for x in ("Open", "High", "Low", "Close", "Volume"))
    a = atr(df)
    t = ins.t
    big = t[(t["code"] == "P") & (t["value"] >= 2.5e5) & t["title"].str.contains(CSUITE, case=False, regex=True)]
    trade_days = set(pd.DatetimeIndex(big["day"]).normalize())  # first day the filing is usable
    out = []
    sess_days = pd.DatetimeIndex(pd.to_datetime(d["date"][d["starts"]]))
    for s, e, sd in zip(d["starts"], d["ends"], sess_days):
        if sd.normalize() not in trade_days or e - s < 8:
            continue
        wash = s
        for i in range(s + 1, e):
            if l[i] < l[wash]:
                wash = i
            if d["mins"][i] < _hm("10:00") or i <= wash:
                continue
            if c[i] > vw[i] and c[i - 1] <= vw[i - 1] and v[i] > v[i - 1] and l[i] > l[wash] and not np.isnan(a[i]):
                last = min(e + 2 * 26, len(df) - 1)
                mk = bool(_market(ctx, np.array([sd.normalize().to_datetime64()]) - np.timedelta64(1, "D"), 1)[0])  # yesterday's close
                out.append({"i": i, "side": 1, "type": "market", "stop": l[wash] - 0.05 * a[i], "valid_until": i + 1, "exit_by": int(last),
                            "max_bars": None, "atr": float(a[i]),
                            # on 15m bars only the market check is scored; liquidity, 200-day and path checks need daily bars
                            "flags": {"insider": True, "market": mk, "a_plus": mk}})
                break
    return out

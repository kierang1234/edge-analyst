"""The four strategy archetypes the user supplied on 22 Nov 2026 (strategy book S30-S34), as fixed rules on completed bars.

Every rule signals on a closed bar and fills on a later one; shorts are the mirror image of longs (prices negated).
- trend_trail (S30, daily): uptrend (close above the 200-day average, 50-day rising over 10 days, a higher 20-day low than the
  20 before it), a controlled pullback that touches the 21-day EMA and closes above it; stop below the 10-day low (at most 3 ATR);
  no fixed target: a 3-ATR trailing stop from the best close-to-date high, out after 60 bars.
- squeeze_breakout (S31, daily): Bollinger(20, 2) width in the lowest 20% of the last 120 days on the bar before, then a close
  beyond the prior 20-day high on 1.5x the 50-day volume; stop below the trigger bar (at most 2.5 ATR); half at 2R, the rest
  trailed 2 ATR, out after 30 bars.
- momentum_pullback (S32, 15m, same day): an opening drive (09:30-10:00 New York moves 1.5x the 15m ATR from the open on 1.5x the
  usual volume), then the first pullback bar (a lower close) that holds above session VWAP; buy stop above it (valid 3 bars, until
  12:00); stop below the pullback bar; target 2R; out by the close.
- meanrev_daily (S33, daily): a range regime (ADX(14) under 20), a close below the lower Bollinger band with RSI(2) under 10; market
  entry next open; stop 1.5 ATR; half at 1R, half at 1.5R; out after 5 days.
- meanrev_intraday (S34, 15m, same day): ADX(14) under 20 on 15m, a close below the lower Bollinger band with RSI(2) under 10,
  10:00-15:00 New York; market entry next bar; stop 1 ATR; half at 1R, half at 1.5R; out by the close."""
from __future__ import annotations

import numpy as np
import pandas as pd

from .rules import _hm, atr, day_info, session_vwap


def _rsi(c: pd.Series, n: int) -> np.ndarray:
    d = c.diff()
    up = d.clip(lower=0).ewm(alpha=1 / n, adjust=False).mean()
    dn = (-d.clip(upper=0)).ewm(alpha=1 / n, adjust=False).mean()
    return (100 - 100 / (1 + up / dn.replace(0, np.nan))).to_numpy()


def _adx(h, l, c, n=14) -> np.ndarray:
    h, l, c = pd.Series(h), pd.Series(l), pd.Series(c)
    up, dn = h.diff(), -l.diff()
    pdm = np.where((up > dn) & (up > 0), up, 0.0)
    ndm = np.where((dn > up) & (dn > 0), dn, 0.0)
    tr = pd.concat([h - l, (h - c.shift()).abs(), (l - c.shift()).abs()], axis=1).max(axis=1)
    atr_ = tr.ewm(alpha=1 / n, adjust=False).mean()
    pdi = 100 * pd.Series(pdm).ewm(alpha=1 / n, adjust=False).mean() / atr_
    ndi = 100 * pd.Series(ndm).ewm(alpha=1 / n, adjust=False).mean() / atr_
    dx = 100 * (pdi - ndi).abs() / (pdi + ndi).replace(0, np.nan)
    return dx.ewm(alpha=1 / n, adjust=False).mean().to_numpy()


def _mirror(df: pd.DataFrame, sgn: int) -> pd.DataFrame:
    if sgn > 0:
        return df
    m = df.copy()
    m["Open"], m["Close"] = -df["Open"], -df["Close"]
    m["High"], m["Low"] = -df["Low"], -df["High"]
    return m


def _both(df, cfg, fn) -> list:
    out = []
    sides = {"long": (1,), "short": (-1,)}.get(cfg.get("direction"), (1, -1))
    for sgn in sides:
        for od in fn(_mirror(df, sgn), cfg):
            if sgn < 0:
                od["side"] = -1
                for k in ("stop", "entry"):
                    if od.get(k) is not None:
                        od[k] = -od[k]
            out.append(od)
    return sorted(out, key=lambda x: x["i"])


def _trend_trail(df, cfg):
    c, l = df["Close"], df["Low"]
    a = atr(df)
    sl, sm, ema = c.rolling(200).mean(), c.rolling(50).mean(), c.ewm(span=21, adjust=False).mean()
    hl = l.rolling(20).min() > l.shift(20).rolling(20).min()
    sig = (c > sl) & (sm > sm.shift(10)) & hl & (l <= ema) & (c > ema)
    low10 = l.rolling(10).min().to_numpy()
    out = []
    for i in np.nonzero(sig.to_numpy()[:-1])[0]:
        if np.isnan(a[i]):
            continue
        out.append({"i": int(i), "side": 1, "type": "market", "stop": float(low10[i]) - 0.1 * a[i], "max_dist": 3 * a[i],
                    "valid_until": int(i) + 1, "exit_by": None, "max_bars": 60, "trail": 3 * float(a[i])})
    return out


def _squeeze(df, cfg):
    c, h, l, v = df["Close"], df["High"], df["Low"], df["Volume"]
    a = atr(df)
    mid, sd = c.rolling(20).mean(), c.rolling(20).std()
    width = (4 * sd / mid)
    pct = width.rolling(120).rank(pct=True)
    hi20 = h.shift(1).rolling(20).max()
    sig = (pct.shift(1) <= 0.2) & (c > hi20) & (v >= 1.5 * v.shift(1).rolling(50).mean())
    out = []
    for i in np.nonzero(sig.to_numpy()[:-1])[0]:
        if np.isnan(a[i]):
            continue
        out.append({"i": int(i), "side": 1, "type": "market", "stop": float(l.iloc[i]), "max_dist": 2.5 * a[i],
                    "valid_until": int(i) + 1, "exit_by": None, "max_bars": 30, "trail": 2 * float(a[i])})
    return out


def _momentum_pullback(df, cfg):
    d = day_info(df)
    vw = session_vwap(df, d)
    o, h, l, c, v = (df[x].to_numpy(float) for x in ("Open", "High", "Low", "Close", "Volume"))
    a = atr(df)
    from ..book.filters import rvol
    rv = rvol(df, intraday=True)
    out = []
    t10, t12 = _hm("10:00"), _hm("12:00")
    for s, e in zip(d["starts"], d["ends"]):
        drive_end = [i for i in range(s, e + 1) if d["mins"][i] < t10]
        if len(drive_end) < 2 or np.isnan(a[s]):
            continue
        k = drive_end[-1]
        if c[k] - o[s] < 1.5 * a[s] or np.nan_to_num(np.nanmax(rv[s:k + 1]), nan=0) < 1.5:
            continue
        for i in range(k + 1, e):
            if d["mins"][i] > t12:
                break
            if c[i] < c[i - 1] and l[i] > vw[i]:
                out.append({"i": i, "side": 1, "type": "stop", "entry": float(h[i]), "stop": float(l[i]) - 0.05 * a[i],
                            "valid_until": int(min(i + 3, e)), "exit_by": int(e), "max_bars": None})
                break
    return out


def _meanrev(df, cfg, intraday: bool):
    c, h, l = df["Close"], df["High"], df["Low"]
    a = atr(df)
    mid, sd = c.rolling(20).mean(), c.rolling(20).std()
    adx = _adx(h.to_numpy(), l.to_numpy(), c.to_numpy())
    rsi2 = _rsi(c, 2)
    sig = (adx < 20) & (c.to_numpy() < (mid - 2 * sd).to_numpy()) & (rsi2 < 10)
    out = []
    if intraday:
        d = day_info(df)
        ok = (d["mins"] >= _hm("10:00")) & (d["mins"] <= _hm("15:00")) & (np.arange(len(df)) < d["last"])
        sig = sig & ok
    for i in np.nonzero(sig[:-1])[0]:
        if np.isnan(a[i]):
            continue
        out.append({"i": int(i), "side": 1, "type": "market", "stop_dist": (1.0 if intraday else 1.5) * a[i], "valid_until": int(i) + 1,
                    "exit_by": int(d["last"][i]) if intraday else None, "max_bars": None if intraday else 5})
    return out


RULES = {"trend_trail": _trend_trail, "squeeze_breakout": _squeeze, "momentum_pullback": _momentum_pullback,
         "meanrev_daily": lambda df, cfg: _meanrev(df, cfg, False), "meanrev_intraday": lambda df, cfg: _meanrev(df, cfg, True)}


def orders(df: pd.DataFrame, cfg: dict) -> list:
    return _both(df, cfg, RULES[cfg["entry"]["rule"]])

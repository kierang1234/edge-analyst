"""Entry rules. Each takes one symbol's bars (UTC index; intraday = regular-session bars only) and
its setup config, and returns orders built from COMPLETED bars only: an order signalled at bar i can
first fill at bar i+1.

Order fields (positions are integer bar indexes):
  i            signal bar
  side         +1 long / -1 short
  type         "market" (next bar's open), "stop" (first bar trading through `entry`) or "oco"
               (stop orders both ways: `entry_long` / `entry_short`, whichever trades first)
  entry        trigger price for stop orders
  stop         stop price; or stop_dist (points from the fill) for market orders
  max_dist     optional cap on the stop distance from the fill
  valid_until  last bar the order may fill on
  exit_by      bar to be flat by (its close), e.g. the session's last bar
  max_bars     bars to hold after the fill (including the fill bar)
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from ..data.rvol import rvol_time_of_day

ET = "America/New_York"
TF_MIN = {"5m": 5, "15m": 15, "1h": 60, "4h": 240}


# ---------------------------------------------------------------- helpers
def atr(df: pd.DataFrame, n: int = 14) -> np.ndarray:
    c = df["Close"]
    tr = pd.concat([df["High"] - df["Low"], (df["High"] - c.shift()).abs(), (df["Low"] - c.shift()).abs()], axis=1).max(axis=1)
    return tr.rolling(n).mean().to_numpy()


def day_info(df: pd.DataFrame) -> dict:
    """ET date, minute of day, and each bar's first / last index in its session."""
    et = df.index.tz_convert(ET)
    date = np.asarray(et.date)
    mins = np.asarray(et.hour * 60 + et.minute)
    n = len(df)
    first, last = np.zeros(n, int), np.zeros(n, int)
    starts = np.r_[0, np.nonzero(date[1:] != date[:-1])[0] + 1]
    ends = np.r_[starts[1:] - 1, n - 1]
    for s, e in zip(starts, ends):
        first[s:e + 1], last[s:e + 1] = s, e
    return {"date": date, "mins": mins, "first": first, "last": last, "starts": starts, "ends": ends}


def session_vwap(df: pd.DataFrame, d: dict) -> np.ndarray:
    tp = ((df["High"] + df["Low"] + df["Close"]) / 3).to_numpy()
    v = df["Volume"].to_numpy(float)
    out = np.full(len(df), np.nan)
    for s, e in zip(d["starts"], d["ends"]):
        cv = np.cumsum(v[s:e + 1])
        with np.errstate(invalid="ignore", divide="ignore"):
            out[s:e + 1] = np.where(cv > 0, np.cumsum(tp[s:e + 1] * v[s:e + 1]) / cv, np.cumsum(tp[s:e + 1]) / np.arange(1, e - s + 2))
    return out


def _hm(s: str) -> int:
    h, m = s.split(":")
    return int(h) * 60 + int(m)


def _sides(cfg):
    return {"both": (1, -1), "long": (1,), "short": (-1,)}[cfg.get("direction", "both")]


def _intraday_exit(cfg, d, i):
    return int(d["last"][i]) if cfg["exit"].get("session_close") else None


# ---------------------------------------------------------------- intraday rules
def orb(df, cfg):
    d, e = day_info(df), cfg["entry"]
    k = max(1, e["range_minutes"] // TF_MIN[cfg["timeframe"]])
    until = _hm(e["valid_until"])
    h, l, c = (df[x].to_numpy(float) for x in ("High", "Low", "Close"))
    out = []
    for s, end in zip(d["starts"], d["ends"]):
        if d["mins"][s] != 570 or end - s + 1 < k + 1:  # needs a full opening range from 09:30
            continue
        i = s + k - 1  # last opening-range bar (completed)
        hi, lo = h[s:i + 1].max(), l[s:i + 1].min()
        if (hi - lo) / c[i] * 100 < e["min_range_pct"]:
            continue
        valid = [j for j in range(i + 1, end + 1) if d["mins"][j] < until]
        if not valid:
            continue
        out.append({"i": i, "type": "oco", "entry_long": hi, "entry_short": lo, "stop_long": lo, "stop_short": hi,
                    "valid_until": valid[-1], "exit_by": _intraday_exit(cfg, d, i), "max_bars": cfg["exit"].get("max_bars")})
    return out


def vwap_pullback(df, cfg):
    d, e = day_info(df), cfg["entry"]
    vw, a = session_vwap(df, d), atr(df)
    o, h, l, c = (df[x].to_numpy(float) for x in ("Open", "High", "Low", "Close"))
    w0, w1 = (_hm(x) for x in e["window"])
    n, tb = len(df), e["trend_bars"]
    out = []
    for i in range(n - 1):
        if not (w0 <= d["mins"][i] <= w1) or i - tb < d["first"][i] or i + 1 > d["last"][i] or np.isnan(a[i]):
            continue
        for sgn in _sides(cfg):
            prior = range(i - tb, i)
            trend = all(sgn * (c[j] - vw[j]) > 0 for j in prior) and sgn * (vw[i] - vw[i - tb]) > 0
            touch = (l[i] <= vw[i] < c[i]) if sgn > 0 else (h[i] >= vw[i] > c[i])
            if trend and touch:
                stop = (l[i] - e_buf(cfg) * a[i]) if sgn > 0 else (h[i] + e_buf(cfg) * a[i])
                out.append({"i": i, "side": sgn, "type": "market", "stop": stop, "valid_until": i + 1,
                            "exit_by": _intraday_exit(cfg, d, i), "max_bars": cfg["exit"].get("max_bars")})
    return out


def e_buf(cfg):
    return cfg["stop"].get("atr_buffer", 0.0)


def failed_breakout(df, cfg):
    d, e = day_info(df), cfg["entry"]
    a = atr(df)
    h, l, c = (df[x].to_numpy(float) for x in ("High", "Low", "Close"))
    w0, w1 = (_hm(x) for x in e["window"])
    out = []
    starts, ends = d["starts"], d["ends"]
    for k in range(1, len(starts)):
        pdh, pdl = h[starts[k - 1]:ends[k - 1] + 1].max(), l[starts[k - 1]:ends[k - 1] + 1].min()
        s, end = starts[k], ends[k]
        done = set()
        for i in range(s, end):  # the signal bar must leave a next bar in the session
            if not (w0 <= d["mins"][i] <= w1) or np.isnan(a[i]):
                continue
            for sgn in _sides(cfg):  # sgn is the TRADE side: short after a failed break up
                if sgn in done:
                    continue
                if sgn < 0:
                    breaks = [j for j in range(max(s, i - e["within_bars"]), i + 1) if h[j] > pdh]
                    ok = breaks and c[i] < pdh
                    ext = h[breaks[0]:i + 1].max() + e_buf(cfg) * a[i] if ok else None
                else:
                    breaks = [j for j in range(max(s, i - e["within_bars"]), i + 1) if l[j] < pdl]
                    ok = breaks and c[i] > pdl
                    ext = l[breaks[0]:i + 1].min() - e_buf(cfg) * a[i] if ok else None
                if ok:
                    done.add(sgn)
                    out.append({"i": i, "side": sgn, "type": "market", "stop": ext, "valid_until": i + 1,
                                "exit_by": _intraday_exit(cfg, d, i), "max_bars": cfg["exit"].get("max_bars")})
    return out


def stoch_rsi_k(close: pd.Series, rsi_n=14, stoch_n=14, k=3) -> np.ndarray:
    dlt = close.diff()
    up = dlt.clip(lower=0).ewm(alpha=1 / rsi_n, adjust=False).mean()
    dn = (-dlt.clip(upper=0)).ewm(alpha=1 / rsi_n, adjust=False).mean()
    rsi = 100 - 100 / (1 + up / dn.replace(0, np.nan))
    lo, hi = rsi.rolling(stoch_n).min(), rsi.rolling(stoch_n).max()
    st = (rsi - lo) / (hi - lo).replace(0, np.nan) * 100
    return st.rolling(k).mean().to_numpy()


def stochrsi_vol(df, cfg):
    d, e = day_info(df), cfg["entry"]
    K = stoch_rsi_k(df["Close"], e["rsi"], e["stoch"], e["k"])
    ema = df["Close"].ewm(span=e["ema"], adjust=False).mean().to_numpy()
    a = atr(df)
    rv = rvol_time_of_day(df.assign(Session="regular"), cfg["timeframe"])["slot_rvol"].reindex(df.index).to_numpy()
    c = df["Close"].to_numpy(float)
    out = []
    for i in range(1, len(df) - 1):
        if i + 1 > d["last"][i] or np.isnan(a[i]) or np.isnan(K[i - 1]) or not (rv[i] >= e["min_slot_rvol"]):
            continue
        for sgn in _sides(cfg):
            cross = (K[i - 1] < e["low"] <= K[i]) if sgn > 0 else (K[i - 1] > e["high"] >= K[i])
            if cross and sgn * (c[i] - ema[i]) > 0:
                out.append({"i": i, "side": sgn, "type": "market", "stop_dist": cfg["stop"]["atr_mult"] * a[i],
                            "valid_until": i + 1, "exit_by": _intraday_exit(cfg, d, i), "max_bars": cfg["exit"].get("max_bars")})
    return out


# ---------------------------------------------------------------- daily rules
def daily_pullback(df, cfg):
    e = cfg["entry"]
    c, l = df["Close"], df["Low"]
    sl, sm = c.rolling(e["sma_long"]).mean(), c.rolling(e["sma_mid"]).mean()
    ema = c.ewm(span=e["ema"], adjust=False).mean()
    a = atr(df)
    sig = (c > sl) & (sm > sm.shift(e["slope_days"])) & (l <= ema) & (c > ema)
    return [{"i": int(i), "side": 1, "type": "market", "stop_dist": cfg["stop"]["atr_mult"] * a[i], "valid_until": int(i) + 1,
             "exit_by": None, "max_bars": cfg["exit"]["max_bars"]}
            for i in np.nonzero(sig.to_numpy()[:-1])[0] if not np.isnan(a[i])]


def tight_base(df, cfg):
    e = cfg["entry"]
    h, l, c, v = df["High"], df["Low"], df["Close"], df["Volume"]
    n = e["base_days"]
    bh, bl = h.shift(1).rolling(n).max(), l.shift(1).rolling(n).min()
    tight = (bh - bl) / c.shift(1) * 100 <= e["max_range_pct"]
    vol_ok = v >= e["vol_mult"] * v.shift(1).rolling(50).mean()
    sig = tight & (c > bh) & vol_ok & (c > c.rolling(e["sma"]).mean())
    a = atr(df)
    return [{"i": int(i), "side": 1, "type": "market", "stop": float(bl.iloc[i]), "max_dist": cfg["stop"]["max_atr"] * a[i],
             "valid_until": int(i) + 1, "exit_by": None, "max_bars": cfg["exit"]["max_bars"]}
            for i in np.nonzero(sig.to_numpy()[:-1])[0] if not np.isnan(a[i])]


RULES = {"orb": orb, "vwap_pullback": vwap_pullback, "failed_breakout": failed_breakout, "stochrsi_vol": stochrsi_vol,
         "daily_pullback": daily_pullback, "tight_base": tight_base}


def orders_for(df: pd.DataFrame, cfg: dict) -> list:
    rule = cfg["entry"]["rule"]
    if rule == "bos_liquidity":  # strategy search round 5: the user's break-of-structure + volume -> liquidity rule
        from .bos_liq import orders
        return orders(df, cfg)
    if rule == "level_retest":  # strategy search round 15: the user's key-level break and retest (quantscreen/bt/retest.py)
        from .retest import orders
        return orders(df, cfg)
    if rule == "eq_reentry":  # strategy search round 31: the user's missed-move re-entry (quantscreen/bt/eq_reentry.py)
        from .eq_reentry import orders
        return orders(df, cfg)
    if rule == "bigmove":  # strategy search round 17: big moves of the day (quantscreen/bt/bigmove.py)
        from .bigmove import orders
        return orders(df, cfg)
    if rule == "ict":  # strategy book S24-S29 (quantscreen/bt/ict.py)
        from .ict import orders
        return orders(df, cfg)
    if rule in ("orb_trend", "pdh_break", "gap_go", "gap_fade", "vwap_trend", "tsmom_200", "high52", "tom_day", "preholiday_day", "down_day_reversal", "monthly_trend", "dip_buy_e20", "rotation_b3", "lowvol_rotation", "donchian_swing", "dollar_week", "nfp_day", "rebal_monthend", "seasonal_rotation", "xs_reversal_week", "us_lead_month", "cot_pressure", "pead_hold", "fomc_cycle", "oil_month", "bond_lead_month", "earn_premium", "lt_reversal", "hv_premium", "dip_hold", "lunar_cycle", "us_lead_day", "near_high_hold", "halloween"):  # strategy search (bt/wide.py)
        from .wide import orders
        return orders(df, cfg)
    if rule in ("trend_trail", "squeeze_breakout", "momentum_pullback", "meanrev_daily", "meanrev_intraday"):  # S30-S34
        from .archetypes import orders
        return orders(df, cfg)
    return RULES[rule](df, cfg)


def eligible_bars(df: pd.DataFrame, cfg: dict) -> np.ndarray:
    """Bars a random entry may be signalled on: the rule's time window (intraday), a next bar in the
    same session, and enough history for the ATR. Used by the random-entry baseline."""
    a = atr(df)
    ok = ~np.isnan(a)
    ok[-1] = False
    if cfg["timeframe"] in TF_MIN:
        d = day_info(df)
        ok &= np.arange(len(df)) < d["last"]
        w = cfg["entry"].get("window")
        if w:
            ok &= (d["mins"] >= _hm(w[0])) & (d["mins"] <= _hm(w[1]))
        elif cfg["entry"]["rule"] == "orb":
            ok &= (d["mins"] >= 570 + cfg["entry"]["range_minutes"] - TF_MIN[cfg["timeframe"]]) & (d["mins"] < _hm(cfg["entry"]["valid_until"]))
    return ok

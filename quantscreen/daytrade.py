"""Day-trading engine: 7-timeframe bias, intraday levels, and a mechanical
long/short plan (entry zone, stop, two take-profits) sized in ATR.

These rules are standard intraday structure (VWAP, prior-day and overnight
levels, pivots, 15-minute swing stops). They have NOT been backtested the way
the swing signals were.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from .bias import _alignment, _label, _resample, score_frame
from .instruments import resolve
from .providers import YahooProvider
from .data.fresh import closed_daily, closed_intraday, closed_period, freshness
from .data.sessions import clock, market_open

ET = "America/New_York"
TF_WEIGHTS_HTF = {"4H": 0.35, "1H": 0.35, "Daily": 0.30}


def _prices(sym: str, period: str, interval: str) -> pd.DataFrame:
    df = YahooProvider(sym).prices(period, interval)
    if df is None or df.empty:
        return pd.DataFrame()
    df = df[["Open", "High", "Low", "Close", "Volume"]].copy()
    df.index = df.index.tz_convert(ET) if df.index.tz is not None else df.index.tz_localize(ET)
    return _clean(df.dropna(subset=["Close"]))


def _clean(df: pd.DataFrame) -> pd.DataFrame:
    """Futures feeds sometimes print a bad tick (an open or wick far from the market). Cap anything
    more than 8x the typical bar range away from the previous close / the bar's body."""
    if len(df) < 20:
        return df
    lim = 8 * float((df["High"] - df["Low"]).median() or 0)
    if lim <= 0:
        return df
    df = df.copy()
    prev = df["Close"].shift().fillna(df["Open"])
    df["Open"] = df["Open"].where((df["Open"] - prev).abs() <= lim, prev)
    hi, lo = df[["Open", "Close"]].max(axis=1), df[["Open", "Close"]].min(axis=1)
    df["High"] = np.minimum(df["High"], hi + lim)
    df["Low"] = np.maximum(df["Low"], lo - lim)
    return df


def _basis(cash5: pd.DataFrame, fut5: pd.DataFrame) -> float:
    """Median cash-minus-futures gap over overlapping 5-minute bars (recent sessions)."""
    j = cash5[["Close"]].join(fut5[["Close"]], how="inner", lsuffix="_c", rsuffix="_f").iloc[-240:]
    return float((j["Close_c"] - j["Close_f"]).median()) if len(j) >= 10 else 0.0


def _shift(df: pd.DataFrame, b: float) -> pd.DataFrame:
    out = df.copy()
    for c in ("Open", "High", "Low", "Close"):
        out[c] = out[c] + b
    return out


def _atr(df: pd.DataFrame, n: int = 14) -> float:
    c = df["Close"]
    tr = pd.concat([df["High"] - df["Low"], (df["High"] - c.shift()).abs(), (df["Low"] - c.shift()).abs()], axis=1).max(axis=1)
    return float(tr.iloc[-n:].mean())


def _trading_day(idx: pd.DatetimeIndex, session: str) -> pd.Index:
    """Label each bar with its trading day. Futures/FX days start the prior evening (ET)."""
    if session == "us_fut":
        return (idx + pd.Timedelta(hours=6)).date  # 18:00 ET rolls to the next day
    if session == "fx":
        return (idx + pd.Timedelta(hours=7)).date  # 17:00 ET roll
    if session == "crypto":
        return idx.tz_convert("UTC").date
    return idx.date


def _vwap(df: pd.DataFrame) -> float:
    v = df["Volume"].replace(0, np.nan)
    if v.notna().sum() < 3:  # indices/FX often report no volume: fall back to a typical-price average
        return float(((df["High"] + df["Low"] + df["Close"]) / 3).mean())
    tp = (df["High"] + df["Low"] + df["Close"]) / 3
    return float((tp * v).sum() / v.sum())


def _today(closed: pd.DataFrame, full: pd.DataFrame, session: str, key) -> pd.DataFrame:
    """Today's closed bars; until the first one closes, today's bars as they are."""
    for df in (closed, full):
        d = df[pd.Series(_trading_day(df.index, session), index=df.index) == key] if len(df) else df
        if len(d):
            return d
    return full.iloc[-1:]


def _series(df: pd.DataFrame, n: int, closed: pd.DataFrame | None = None) -> list:
    """Chart bars. closed: the same frame with forming bars removed; bars not in it are flagged 'forming' (drawn, never
    used in a call)."""
    df = df.iloc[-n:]
    done = set(closed.index) if closed is not None else None
    c = df["Close"]
    e8, e21, e50 = (c.ewm(span=s, adjust=False).mean() for s in (8, 21, 50))
    return [{"t": int(t.timestamp()), "o": round(float(r.Open), 5), "h": round(float(r.High), 5),
             "l": round(float(r.Low), 5), "c": round(float(r.Close), 5), "v": int(r.Volume or 0),
             "e8": round(float(a), 5), "e21": round(float(b), 5), "e50": round(float(d), 5),
             **({"forming": True} if done is not None and t not in done else {})}
            for t, r, a, b, d in zip(df.index, df.itertuples(), e8, e21, e50)]


def _round(x: float, px: float) -> float:
    d = 5 if px < 5 else 4 if px < 50 else 2
    return round(float(x), d)


def build_plan(price: float, side: str, levels: list, atr15: float, swing_lo: float, swing_hi: float,
               zone: tuple, mode: str) -> dict:
    """mode 'pullback': enter in zone with the trend; 'breakout': enter on a break of a level."""
    lo, hi = sorted(zone)
    if mode == "breakout":
        # Trigger just through the level; the stop goes back on the other side of it (~1 ATR)
        entry = hi if side == "long" else lo
        risk = 1.1 * atr15
        stop = entry - risk if side == "long" else entry + risk
        pool = [l["price"] for l in levels]
        above = sorted(x for x in pool if x > entry + 0.25 * risk) if side == "long" else \
            sorted((x for x in pool if x < entry - 0.25 * risk), reverse=True)
    elif side == "long":
        entry = min(price, hi)
        stop = min(swing_lo, lo - 0.5 * atr15) - 0.1 * atr15
        risk = entry - stop
        risk = min(max(risk, 0.75 * atr15), 3.0 * atr15)
        stop = entry - risk
        above = sorted(l["price"] for l in levels if l["price"] > entry + 0.25 * risk)
    else:
        entry = max(price, lo)
        stop = max(swing_hi, hi + 0.5 * atr15) + 0.1 * atr15
        risk = stop - entry
        risk = min(max(risk, 0.75 * atr15), 3.0 * atr15)
        stop = entry + risk
        above = sorted((l["price"] for l in levels if l["price"] < entry - 0.25 * risk), reverse=True)
    sgn = 1 if side == "long" else -1
    # TP1: first level 1.5R-3R away (realistic for one session), else 2R; TP2: next level >= 2.5R, else 3R+
    tp1 = next((x for x in above if 1.5 * risk <= abs(x - entry) <= 3 * risk), entry + sgn * 2 * risk)
    tp2 = next((x for x in above if abs(x - entry) >= max(2.5 * risk, abs(tp1 - entry) + 0.5 * risk)),
               entry + sgn * max(3 * risk, abs(tp1 - entry) + risk))  # always beyond TP1
    return {"side": side, "style": mode, "entry_zone": [_round(lo, price), _round(hi, price)],
            "entry": _round(entry, price), "stop": _round(stop, price), "tp1": _round(tp1, price),
            "tp2": _round(tp2, price), "risk_points": _round(risk, price),
            # R:R from the rounded prices the user actually sees
            "rr_tp1": round(abs(_round(tp1, price) - _round(entry, price)) / max(abs(_round(entry, price) - _round(stop, price)), 1e-12), 2),
            "rr_tp2": round(abs(_round(tp2, price) - _round(entry, price)) / max(abs(_round(entry, price) - _round(stop, price)), 1e-12), 2)}


def trade_pack(query: str, broker_price: float | None = None, offset: float | None = None) -> dict:
    """broker_price pins the current price to the user's broker; offset (from an earlier
    broker_price) keeps that alignment on later refreshes as the feed moves."""
    spec = resolve(query)
    session = spec["session"]
    cash, fut = spec["cash"], spec.get("fut")

    c5, c15, c1h = _prices(cash, "5d", "5m"), _prices(cash, "60d", "15m"), _prices(cash, "730d", "1h")
    daily = _prices(cash, "max", "1d")
    if daily.empty or c15.empty:
        raise ValueError(f"No intraday data for {spec['symbol']} ({cash})")
    basis = 0.0
    feed_note = f"{cash}"
    if fut:
        f5, f15, f1h = _prices(fut, "5d", "5m"), _prices(fut, "60d", "15m"), _prices(fut, "730d", "1h")
        if not f15.empty:
            basis = _basis(c5, f5)
            i5, i15, i1h = _shift(f5, basis), _shift(f15, basis), _shift(f1h, basis)
            feed_note = f"{fut} futures shifted {basis:+.2f} to {cash} cash level (24h bars)"
            day_session = "us_fut"
        else:
            i5, i15, i1h, day_session = c5, c15, c1h, "local"
    else:
        i5, i15, i1h = c5, c15, c1h
        day_session = {"fx": "fx", "crypto": "crypto"}.get(session, "local")

    now = pd.Timestamp.now(tz=ET)
    now_utc = now.tz_convert("UTC")
    # Signals use closed candles only (Phase 1): forming bars stay on the charts and in the live price
    i5c, i15c = closed_intraday(i5, "5m", now_utc), closed_intraday(i15, "15m", now_utc)
    # Freshest price: cash bar if it's recent (cash session open), else the 24h feed
    cash_age = (now - c5.index[-1]).total_seconds() / 60 if len(c5) else 1e9
    feed_age = (now - i5.index[-1]).total_seconds() / 60 if len(i5) else 1e9
    if cash_age <= feed_age + 2:
        price, age, src = float(c5["Close"].iloc[-1]), cash_age, cash
    else:
        price, age, src = float(i5["Close"].iloc[-1]), feed_age, (fut or cash)
    last_open = (c5 if src == cash else i5).index[-1] if len((c5 if src == cash else i5)) else None
    fresh = freshness(last_open, src, "15m", now_utc, market_open(now_utc, session, spec["kind"]),
                      last_closed_end=i15c.index[-1] + pd.Timedelta(minutes=15) if len(i15c) else None)

    # ---- trading-day structure ----
    days = pd.Series(_trading_day(i15.index, day_session), index=i15.index)
    today_key = days.iloc[-1]
    today = i15[days == today_key]
    prior_keys = [k for k in pd.unique(days) if k != today_key]
    if session == "us" and spec["kind"] == "index":
        d = daily[daily.index.date < now.date()] if daily.index[-1].date() == now.date() else daily
        pd_bar = d.iloc[-1]  # prior regular-session day from the cash index
        pdh, pdl, pdc = float(pd_bar["High"]), float(pd_bar["Low"]), float(pd_bar["Close"])
    else:
        prev = i15[days == prior_keys[-1]] if prior_keys else today
        pdh, pdl, pdc = float(prev["High"].max()), float(prev["Low"].min()), float(prev["Close"].iloc[-1])

    levels = [{"name": "Prior day high (PDH)", "price": pdh}, {"name": "Prior day low (PDL)", "price": pdl},
              {"name": "Prior day close (PDC)", "price": pdc},
              {"name": "Today high", "price": max(float(today["High"].max()), price)},  # live price may lead the bars
              {"name": "Today low", "price": min(float(today["Low"].min()), price)},
              {"name": "Today open", "price": float(today["Open"].iloc[0])}]

    rth_open = now.normalize() + pd.Timedelta(hours=9, minutes=30)
    in_rth = session == "us" and now.weekday() < 5 and rth_open <= now < now.normalize() + pd.Timedelta(hours=16)
    vwap_anchor = "session"
    if session == "us" and fut and now >= rth_open and now.weekday() < 5:
        on = i5c[(i5c.index >= rth_open - pd.Timedelta(hours=15, minutes=30)) & (i5c.index < rth_open)]
        if len(on):
            levels += [{"name": "Overnight high (ONH)", "price": float(on["High"].max())},
                       {"name": "Overnight low (ONL)", "price": float(on["Low"].min())}]
        rth = i5c[i5c.index >= rth_open]
        if len(rth) >= 3:
            orb = rth.iloc[:3]  # first 15 minutes
            levels += [{"name": "Opening range high (15m)", "price": float(orb["High"].max())},
                       {"name": "Opening range low (15m)", "price": float(orb["Low"].min())}]
            vwap = _vwap(rth)
            vwap_anchor = "09:30 ET"
        else:
            vwap = _vwap(_today(i5c, i5, day_session, today_key))
    else:
        vwap = _vwap(_today(i5c, i5, day_session, today_key))
    levels.append({"name": f"VWAP ({vwap_anchor})", "price": vwap})

    pp = (pdh + pdl + pdc) / 3
    levels += [{"name": "Pivot (P)", "price": pp}, {"name": "R1", "price": 2 * pp - pdl}, {"name": "S1", "price": 2 * pp - pdh},
               {"name": "R2", "price": pp + (pdh - pdl)}, {"name": "S2", "price": pp - (pdh - pdl)}]
    wk = _resample(daily.tz_localize(None) if daily.index.tz is not None else daily, "W-FRI")
    if len(wk) >= 2:
        pw = wk.iloc[-2] if wk.index[-1].date() >= now.date() else wk.iloc[-1]
        levels += [{"name": "Prior week high", "price": float(pw["High"])}, {"name": "Prior week low", "price": float(pw["Low"])}]

    # ---- volatility ----
    atr15 = _atr(i15c if len(i15c) > 20 else i15)
    atr_d = _atr(closed_daily(daily, now_utc))
    day_range = max(float(today["High"].max()), price) - min(float(today["Low"].min()), price)

    # ---- broker alignment: shift everything to the user's live price ----
    if offset and not (broker_price and broker_price > 0):
        broker_price = price + offset
    offset = 0.0
    if broker_price and broker_price > 0:
        offset = broker_price - price
        price = broker_price
        for l in levels:
            l["price"] += offset
        vwap += offset
        i5, i15, i1h = _shift(i5, offset), _shift(i15, offset), _shift(i1h, offset)
        daily = _shift(daily, offset)

    for l in levels:
        l["price"] = _round(l["price"], price)
        l["side"] = "resistance" if l["price"] > price else "support"
        l["dist_atr15"] = round((l["price"] - price) / atr15, 2) if atr15 else None
        l["dist_pct"] = round((l["price"] / price - 1) * 100, 3)
    levels.sort(key=lambda x: -x["price"])

    # ---- charts for the bias and the plan ----
    # Futures on Yahoo run ~10-15 min late. CFDs trade nearly 24 hours, so the trend keeps the 24-hour
    # futures structure, but while the cash session is live and fresher, its newest 5m/15m bars are
    # appended after the last futures bar so the charts and short-term trend match the live price.
    use_cash = bool(fut) and in_rth and cash_age < feed_age - 2 and len(c5) > 10

    def splice(f, c):
        c = _shift(c, offset).assign(Volume=0)  # index "volume" isn't comparable with futures contracts
        return pd.concat([f, c[c.index > f.index[-1]]]) if len(f) else c
    b5, b15, b1h = (splice(i5, c5), splice(i15, c15), i1h) if use_cash else (i5, i15, i1h)

    # ---- 7-timeframe bias ----
    d_naive = daily.tz_localize(None) if daily.index.tz is not None else daily
    h4 = i1h.resample("4h", offset="2h").agg({"Open": "first", "High": "max", "Low": "min", "Close": "last", "Volume": "sum"}).dropna()
    # closed candles only: the forming 5m / 15m / 1H / 4H bar, today's daily bar until the close, this week and this month
    b5c, b15c, b1hc, h4c = (closed_intraday(b5, "5m", now_utc), closed_intraday(b15, "15m", now_utc),
                            closed_intraday(b1h, "1h", now_utc), closed_intraday(h4, "4h", now_utc))
    dc = closed_daily(daily, now_utc)
    dc_naive = dc.tz_localize(None) if dc.index.tz is not None else dc
    frames = {"5m": b5c.iloc[-400:], "15m": b15c.iloc[-400:], "1H": b1hc.iloc[-500:], "4H": h4c.iloc[-300:],
              "Daily": dc_naive.iloc[-500:], "Weekly": closed_period(_resample(dc_naive, "W-FRI"), now_utc).iloc[-300:],
              "Monthly": closed_period(_resample(dc_naive, "ME"), now_utc).iloc[-240:]}
    tfs = [score_frame(df, name) for name, df in frames.items()]
    sc = {f["timeframe"]: f["score"] for f in tfs if "score" in f}
    htf = sum(sc.get(k, 0) * w for k, w in TF_WEIGHTS_HTF.items())
    ltf = (sc.get("15m", 0) + sc.get("5m", 0)) / 2

    # ---- plan ----
    e21_15 = float(b15c["Close"].ewm(span=21, adjust=False).mean().iloc[-1])
    swing_lo = float(b15c["Low"].iloc[-12:].min())
    swing_hi = float(b15c["High"].iloc[-12:].max())
    px = float(b5c["Close"].iloc[-1]) if len(b5c) else price  # the signal price: last closed 5-minute bar
    lv_prices = [{"price": l["price"]} for l in levels]
    res = min((l["price"] for l in levels if l["price"] > price + 0.2 * atr15), default=price + atr15)
    sup = max((l["price"] for l in levels if l["price"] < price - 0.2 * atr15), default=price - atr15)
    vw_lo, vw_hi = min(vwap, e21_15), max(vwap, e21_15)
    long_bo = lambda lvl: build_plan(price, "long", lv_prices, atr15, sup, res, (lvl, lvl + 0.1 * atr15), "breakout")
    short_bo = lambda lvl: build_plan(price, "short", lv_prices, atr15, sup, res, (lvl - 0.1 * atr15, lvl), "breakout")
    # The weekly trend is the filter that held up in testing (2y of 1H bars and 60d of 15m bars, 12
    # markets): setups against it lost on average, so they are never the primary call.
    wk = sc.get("Weekly", 0)
    if htf >= 2 and ltf >= 0 and px >= vwap and wk > -2:
        direction, lean = "LONG", "bullish"
        zone = (vw_lo, vw_hi) if vw_hi < price else (price - 0.5 * atr15, price)
        primary, alt = build_plan(price, "long", lv_prices, atr15, swing_lo, swing_hi, zone, "pullback"), None
        why = "Higher timeframes bullish, weekly trend not against it, short-term not fighting it, price above VWAP: buy pullbacks toward VWAP / 21-EMA."
    elif htf <= -2 and ltf <= 0 and px <= vwap and wk < 2:
        direction, lean = "SHORT", "bearish"
        zone = (vw_lo, vw_hi) if vw_lo > price else (price, price + 0.5 * atr15)
        primary, alt = build_plan(price, "short", lv_prices, atr15, swing_lo, swing_hi, zone, "pullback"), None
        why = "Higher timeframes bearish, weekly trend not against it, short-term not fighting it, price below VWAP: sell rallies toward VWAP / 21-EMA."
    elif htf >= 2 and wk <= -2:
        direction, lean = "WAIT", "neutral"
        primary, alt = long_bo(max(vwap, res) if px < vwap else res), short_bo(sup)
        why = ("Intraday trend is up but the weekly trend is down. Longs against the weekly trend lost on average in "
               "testing: stand aside, or take only the break above the trigger with small size.")
    elif htf <= -2 and wk >= 2:
        direction, lean = "WAIT", "neutral"
        primary, alt = short_bo(min(vwap, sup) if px > vwap else sup), long_bo(res)
        why = ("Intraday trend is down but the weekly trend is up: this is a pullback in an uptrend. Shorts against the "
               "weekly trend lost on average in testing. Wait for the dip to finish and look for a long, or stand aside.")
    elif htf <= -2:
        direction, lean = "WAIT", "bearish"
        primary, alt = short_bo(min(vwap, sup) if px > vwap else sup), long_bo(res)
        why = ("Higher timeframes bearish, but intraday price is holding above VWAP / bouncing. Wait: short only on a "
               "break back below the trigger; the long is counter-trend (smaller size).")
    elif htf >= 2:
        direction, lean = "WAIT", "bullish"
        primary, alt = long_bo(max(vwap, res) if px < vwap else res), short_bo(sup)
        why = ("Higher timeframes bullish, but intraday price is below VWAP / pulling back. Wait: buy only on a "
               "reclaim above the trigger; the short is counter-trend (smaller size).")
    else:
        direction, lean = "WAIT", "neutral"
        primary, alt = long_bo(res), short_bo(sup)
        why = "No higher-timeframe trend: trade the break of the nearest level either way, or stand aside."

    if fresh["stale"]:
        if direction in ("LONG", "SHORT"):
            why = f"{fresh['badge']}: calls are paused until fresh data arrives. The read on the last data was: {why}"
            direction = "WAIT"
        else:
            why = f"{fresh['badge']}. {why}"
    stretch = (price - vwap) / atr15 if atr15 else 0
    notes = []
    if day_range > 0.9 * atr_d:
        notes.append(f"Today's range is {day_range / atr_d:.0%} of the average daily range: much of the day's move may be done. Favour mean-reversion over chasing.")
    if abs(stretch) > 2:
        notes.append(f"Price is {abs(stretch):.1f} ATR(15m) {'above' if stretch > 0 else 'below'} VWAP: stretched. Wait for a pullback before entering.")
    if age > 20:
        notes.append(f"Latest bar is {age:.0f} minutes old (market closed or delayed feed). Enter your live Trading 212 price to align levels.")
    if fresh["expected_delay_min"]:
        notes.append(f"{src} on Yahoo runs about {fresh['expected_delay_min']} minutes behind the exchange.")
    if spec.get("note"):
        notes.append(spec["note"])

    return {
        "mode": "trade", "symbol": spec["symbol"], "name": spec["name"], "kind": spec["kind"],
        "tv_symbol": spec["tv"], "feed": feed_note, "price": _round(price, price), "price_source": src,
        "basis": round(basis, 6) if src == fut else 0.0,
        "data_age_min": round(age, 1), "in_cash_session": in_rth, "broker_offset": _round(offset, price),
        "atr_15m": _round(atr15, price), "atr_daily": _round(atr_d, price),
        "day_range_vs_atr": round(day_range / atr_d, 2) if atr_d else None,
        "vwap": _round(vwap, price), "ema21_15m": _round(e21_15, price),
        "bias": {"timeframes": tfs, "htf_score": round(htf, 1), "htf_bias": _label(htf),
                 "ltf_score": round(ltf, 1), "ltf_bias": _label(ltf), "alignment": _alignment(sc)},
        "data": fresh, "clock": clock(now_utc), "signal_price": _round(px, price),
        "closed_through_utc": (b15c.index[-1] + pd.Timedelta(minutes=15)).tz_convert("UTC").isoformat(timespec="minutes") if len(b15c) else None,
        "direction": direction, "lean": lean, "why": why, "plan": primary, "alt_plan": alt, "levels": levels, "notes": notes,
        "chart_feed": f"{fut} futures + latest {cash} cash bars" if use_cash else (f"{fut} futures" if fut else cash),
        "series": {"5m": _series(b5, 400, b5c), "15m": _series(b15, 400, b15c), "1H": _series(b1h, 400, b1hc),
                   "4H": _series(h4, 300, h4c), "1D": _series(daily, 300, dc)},
        "built_at": now.isoformat(timespec="seconds"),
    }

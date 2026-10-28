"""Phase 3: volume, momentum, and order-flow analytics.

"Order flow" here is estimated from OHLCV bars (close-location and tick-rule
volume splitting). True aggressor-side flow (tape / Level 2) needs a paid
feed such as Polygon or Databento; the functions below are the best free
approximation and say so in their output.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from .providers import YahooProvider


# ------------------------------------------------------------------ daily
def daily_indicators(px: pd.DataFrame) -> pd.DataFrame:
    df = px[["Open", "High", "Low", "Close", "Volume"]].copy()
    c, v = df["Close"], df["Volume"]
    df["ema8"] = c.ewm(span=8, adjust=False).mean()
    df["ema20"] = c.ewm(span=20, adjust=False).mean()
    df["ema50"] = c.ewm(span=50, adjust=False).mean()
    df["sma200"] = c.rolling(200).mean()
    # Baselines exclude the current bar so a surge doesn't dilute its own RVOL
    df["avg_vol20"] = v.shift(1).rolling(20).mean()
    df["avg_vol50"] = v.shift(1).rolling(50).mean()
    df["rvol"] = v / df["avg_vol50"]
    df["rvol20"] = v / df["avg_vol20"]
    tr = pd.concat([df["High"] - df["Low"], (df["High"] - c.shift()).abs(),
                    (df["Low"] - c.shift()).abs()], axis=1).max(axis=1)
    df["atr14"] = tr.rolling(14).mean()
    df["swing_low10"] = df["Low"].rolling(10).min()
    df["high52w"] = df["High"].rolling(252, min_periods=50).max()
    rng = (df["High"] - df["Low"]).replace(0, np.nan)
    mfm = ((c - df["Low"]) - (df["High"] - c)) / rng
    df["cmf20"] = (mfm.fillna(0) * v).rolling(20).sum() / v.rolling(20).sum()
    direction = np.sign(c.diff()).fillna(0)
    df["obv"] = (direction * v).cumsum()
    up_v = v.where(direction > 0, 0).rolling(20).sum()
    dn_v = v.where(direction < 0, 0).rolling(20).sum()
    df["updown_vol20"] = up_v / dn_v.replace(0, np.nan)
    return df


def daily_snapshot(df: pd.DataFrame) -> dict:
    r = df.iloc[-1]
    obv_slope = (df["obv"].iloc[-1] - df["obv"].iloc[-21]) / df["Volume"].iloc[-21:].sum()
    return {
        "date": str(df.index[-1].date()),
        "close": r["Close"], "ema8": r["ema8"], "ema20": r["ema20"], "ema50": r["ema50"],
        "sma200": r["sma200"],
        "above_ema8": r["Close"] > r["ema8"], "above_ema20": r["Close"] > r["ema20"],
        "ema8_over_ema20": r["ema8"] > r["ema20"],
        "rvol50": r["rvol"], "rvol20": r["rvol20"],
        "max_rvol_last10": float(df["rvol"].iloc[-10:].max()),
        "atr14": r["atr14"], "swing_low10": r["swing_low10"],
        "pct_from_52w_high": (r["Close"] / r["high52w"] - 1) * 100,
        "cmf20": r["cmf20"], "updown_vol20": r["updown_vol20"],
        "obv_20d_net_pct_of_volume": obv_slope * 100,
        "steep_downtrend": r["Close"] < r["ema20"] < r["ema50"] and df["ema20"].iloc[-1] < df["ema20"].iloc[-6],
    }


# --------------------------------------------------------------- intraday
def _signed_volume(bars: pd.DataFrame) -> pd.Series:
    """Fraction of each bar's volume attributed to buyers: close-location in the
    bar's range, falling back to the tick rule for zero-range bars."""
    rng = bars["High"] - bars["Low"]
    clv = (bars["Close"] - bars["Low"]) / rng.replace(0, np.nan)
    tick = np.sign(bars["Close"].diff()).map({1.0: 1.0, -1.0: 0.0, 0.0: 0.5})
    frac = clv.fillna(tick).fillna(0.5)
    return bars["Volume"] * (2 * frac - 1)  # +buy / -sell


def intraday_flow(y: YahooProvider, avg_daily_vol: float) -> dict:
    out = {"method": "Estimated from 1-min OHLCV bars (close-location / tick rule), not tape data."}
    b1 = y.prices(period="5d", interval="1m")
    if b1.empty:
        out["error"] = "no intraday data"
        return out
    b1 = b1[b1["Volume"] > 0]
    b1["delta"] = _signed_volume(b1)
    days = []
    for d, g in b1.groupby(b1.index.date):
        tp = (g["High"] + g["Low"] + g["Close"]) / 3
        vwap = (tp * g["Volume"]).sum() / g["Volume"].sum()
        big = g[g["Volume"] > 5 * g["Volume"].median()]
        last60 = g.iloc[-60:]
        days.append({
            "date": str(d), "volume": int(g["Volume"].sum()),
            "net_delta_pct": g["delta"].sum() / g["Volume"].sum() * 100,
            "last_hour_delta_pct": last60["delta"].sum() / last60["Volume"].sum() * 100,
            "close": g["Close"].iloc[-1], "vwap": vwap,
            "close_vs_vwap_pct": (g["Close"].iloc[-1] / vwap - 1) * 100,
            "large_prints": len(big),
            "large_print_delta_pct": big["delta"].sum() / big["Volume"].sum() * 100 if len(big) else 0.0,
        })
    out["days"] = days

    # Time-of-day volume projection for an in-progress session (60d of 5-min bars)
    b5 = y.prices(period="60d", interval="5m")
    if not b5.empty:
        b5 = b5.copy()
        b5["date"] = b5.index.date
        b5["slot"] = b5.index.strftime("%H:%M")
        daily_tot = b5.groupby("date")["Volume"].transform("sum")
        b5["cum_frac"] = b5.groupby("date")["Volume"].cumsum() / daily_tot
        today = b5["date"].iloc[-1]
        hist = b5[b5["date"] != today]
        profile = hist.groupby("slot")["cum_frac"].median()
        t = b5[b5["date"] == today]
        last_slot = t["slot"].iloc[-1]
        frac = profile.get(last_slot, np.nan)
        session_done = last_slot >= "15:55"
        cum = t["Volume"].sum()
        projected = cum if session_done else (cum / frac if frac and frac > 0.02 else np.nan)
        out["session"] = {
            "as_of_slot": last_slot, "complete": session_done,
            "volume_so_far": int(cum), "expected_fraction_done": float(frac) if not np.isnan(frac) else None,
            "projected_full_day_volume": projected,
            "projected_rvol": projected / avg_daily_vol if avg_daily_vol else np.nan,
        }
    return out


# ------------------------------------------------- forward / projected flow
def options_positioning(y: YahooProvider, spot: float) -> dict:
    chains = y.option_chains(max_days=45)
    if not chains:
        return {"error": "no listed options"}
    calls = pd.concat([c.assign(exp=e) for e, c, _ in chains])
    puts = pd.concat([p.assign(exp=e) for e, _, p in chains])
    for d in (calls, puts):
        d["volume"] = d["volume"].fillna(0)
        d["openInterest"] = d["openInterest"].fillna(0)
        d["premium"] = d["volume"] * d["lastPrice"] * 100
    unusual = []
    for side, d in (("CALL", calls), ("PUT", puts)):
        u = d[(d["volume"] >= 1000) & (d["volume"] > d["openInterest"])]
        for _, r in u.nlargest(5, "premium").iterrows():
            dte = (pd.Timestamp(r["exp"]) - pd.Timestamp.today().normalize()).days
            itm = (r["strike"] < spot) if side == "CALL" else (r["strike"] > spot)
            unusual.append({"side": side, "exp": r["exp"], "dte": dte, "strike": r["strike"],
                            "moneyness": "ITM" if itm else "OTM",
                            "volume": int(r["volume"]), "oi": int(r["openInterest"]),
                            "premium_usd": round(r["premium"])})
    cv, pv = calls["volume"].sum(), puts["volume"].sum()
    coi, poi = calls["openInterest"].sum(), puts["openInterest"].sum()
    return {
        "expirations": [e for e, _, _ in chains],
        "put_call_volume": pv / cv if cv else np.nan,
        "put_call_oi": poi / coi if coi else np.nan,
        "call_premium_share": calls["premium"].sum() / (calls["premium"].sum() + puts["premium"].sum() or np.nan),
        "max_call_oi_strike": float(calls.groupby("strike")["openInterest"].sum().idxmax()),
        "max_put_oi_strike": float(puts.groupby("strike")["openInterest"].sum().idxmax()),
        "unusual_activity": sorted(unusual, key=lambda x: -x["premium_usd"])[:8],
        "spot": spot,
    }


def reaction_day(ts: pd.Timestamp, trading_days: pd.DatetimeIndex) -> pd.Timestamp | None:
    """First session that can react to an earnings release at `ts`."""
    ts = pd.Timestamp(ts)
    d = ts.tz_localize(None).normalize() if ts.tzinfo else ts.normalize()
    after_close = ts.hour >= 12
    idx = trading_days.searchsorted(d, side="right" if after_close else "left")
    return trading_days[idx] if idx < len(trading_days) else None


def earnings_volume_projection(y: YahooProvider, daily: pd.DataFrame) -> dict:
    eh = y.earnings_history()
    if eh.empty:
        return {}
    days = daily.index.tz_localize(None) if daily.index.tz is not None else daily.index
    rv = pd.Series(daily["rvol"].values, index=days)
    ret = pd.Series(daily["Close"].pct_change().values, index=days)
    past = eh[eh["eps_actual"].notna()]
    reactions = []
    for ts, row in past.iterrows():
        d = reaction_day(ts, days)
        if d is not None and d in rv.index and not np.isnan(rv[d]):
            reactions.append({"date": d, "rvol": rv[d], "ret": ret[d], "surprise": row["surprise_pct"]})
    r = pd.DataFrame(reactions)
    now = pd.Timestamp.now(tz=eh.index.tz) if eh.index.tz is not None else pd.Timestamp.now()
    upcoming = eh[(eh["eps_actual"].isna()) & (eh.index >= now)]
    out = {"next_earnings": str(upcoming.index.min()) if len(upcoming) else None}
    if len(r):
        out.update(
            reactions_sampled=len(r),
            median_reaction_rvol=float(r["rvol"].median()),
            p75_reaction_rvol=float(r["rvol"].quantile(0.75)),
            median_abs_move_pct=float(r["ret"].abs().median() * 100),
            beat_rate_pct=float((r["surprise"] > 0).mean() * 100),
            projected_reaction_volume=float(daily["avg_vol50"].iloc[-1] * r["rvol"].median()),
        )
    return out


def revision_score(actions: pd.DataFrame, asof: pd.Timestamp, window_days: int = 30) -> float:
    """Net analyst revision score over the trailing window, using only actions
    dated on/before `asof`: +1 upgrade/PT raise, -1 downgrade/PT cut."""
    if actions is None or actions.empty:
        return np.nan
    idx = actions.index.tz_localize(None) if actions.index.tz is not None else actions.index
    m = (idx <= asof) & (idx > asof - pd.Timedelta(days=window_days))
    w = actions[m]
    score = (w["Action"] == "up").sum() - (w["Action"] == "down").sum()
    if "priceTargetAction" in w:
        score += (w["priceTargetAction"] == "Raises").sum() - (w["priceTargetAction"] == "Lowers").sum()
    return float(score)


def estimate_momentum(y: YahooProvider) -> dict:
    tr = y.estimate_trends()
    out = {}
    et = tr.get("eps_trend")
    if et is not None and not et.empty:
        for p in et.index:
            cur = et.loc[p, "current"]
            for col in ("30daysAgo", "90daysAgo"):
                prev = et.loc[p, col]
                if prev and not np.isnan(prev):
                    out[f"eps_{p}_vs_{col}_pct"] = (cur / prev - 1) * 100
    er = tr.get("eps_revisions")
    if er is not None and not er.empty:
        out["revisions_up_30d"] = int(er["upLast30days"].fillna(0).sum())
        out["revisions_down_30d"] = int(er["downLast30days"].fillna(0).sum())
    acts = y.analyst_actions()
    today = pd.Timestamp.now().normalize() + pd.Timedelta(days=1)
    out["analyst_score_30d"] = revision_score(acts, today, 30)
    out["analyst_score_90d"] = revision_score(acts, today, 90)
    return out


def _try(fn, *a):
    """Run one data section; a blocked or failing source returns an error note instead of sinking the rest."""
    try:
        return fn(*a)
    except Exception as e:
        return {"error": f"{type(e).__name__}: {e}"}


def phase3(symbol: str) -> dict:
    y = YahooProvider(symbol)
    daily = daily_indicators(y.prices("2y"))
    snap = daily_snapshot(daily)
    flow = _try(intraday_flow, y, daily["avg_vol50"].iloc[-1])
    sess = flow.get("session", {})
    snap["rvol_basis"] = "full session"
    if sess and not sess.get("complete") and sess.get("projected_rvol") == sess.get("projected_rvol"):
        # Mid-session the raw daily bar is partial; use the time-of-day projection
        snap["rvol50_raw_partial"] = snap["rvol50"]
        snap["rvol50"] = sess["projected_rvol"]
        snap["rvol_basis"] = f"projected from {sess['as_of_slot']} ET"
    return {
        "daily": snap,
        "intraday_flow": flow,
        "options_positioning": _try(options_positioning, y, snap["close"]),
        "earnings_volume": _try(earnings_volume_projection, y, daily),
        "estimate_momentum": _try(estimate_momentum, y),
        "_frame": daily,
    }

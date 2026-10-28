"""Event study: RVOL >= threshold alongside positive earnings revisions, held
30-60 trading days. Point-in-time only: the signal uses data available at the
signal day's close, entry is the NEXT session's open.

"Positive revisions" has two historical proxies, both point-in-time:
  analyst  - net upgrades + price-target raises minus downgrades + cuts over the
             trailing 30 days (Yahoo's dated analyst-action history, ~2012+).
  surprise - the most recent earnings report (within 63 sessions) beat consensus.
Yahoo does not keep a history of consensus EPS *estimates*, so a literal
"estimate went up" series is unavailable for free; FMP/Zacks paid tiers have it.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from .flow import daily_indicators, reaction_day
from .providers import YahooProvider

DEFAULT_UNIVERSE = [
    # mega/large tech & semis
    "AAPL", "MSFT", "NVDA", "AVGO", "AMD", "GOOGL", "META", "AMZN", "ORCL", "CRM", "NOW", "ADBE",
    "MU", "INTC", "QCOM", "AMAT", "LRCX", "KLAC", "ANET", "PANW", "CRWD", "SNOW", "PLTR", "NFLX",
    # industrials / energy / materials
    "CAT", "DE", "GE", "HON", "ETN", "URI", "XOM", "CVX", "FCX", "NUE", "LMT", "BA",
    # consumer / healthcare / financials
    "COST", "WMT", "HD", "NKE", "SBUX", "LULU", "CMG", "UNH", "LLY", "ABBV", "ISRG", "VRTX",
    "JPM", "GS", "V", "MA", "AXP", "SCHW",
    # higher-beta mid caps
    "SOFI", "BE", "DKNG", "UBER", "SHOP", "TTD", "ROKU", "AFRM", "ENPH", "CELH", "DECK", "ELF",
]

VARIANTS = {
    "V1 RVOL>=T": ["rvol_hit"],
    "V2 RVOL>=T + up day": ["rvol_hit", "up_day"],
    "V3 V2 + analyst revisions>0": ["rvol_hit", "up_day", "rev_analyst"],
    "V4 V2 + earnings beat": ["rvol_hit", "up_day", "rev_surprise"],
    "V5 V3 + above 8&20 EMA": ["rvol_hit", "up_day", "rev_analyst", "ema_aligned"],
    "V6 V2 + new 50d closing high": ["rvol_hit", "up_day", "breakout50"],
    "V7 V6 + analyst revisions>0": ["rvol_hit", "up_day", "breakout50", "rev_analyst"],
    "V8 V6 + earnings beat": ["rvol_hit", "up_day", "breakout50", "rev_surprise"],
}


def _naive(idx: pd.DatetimeIndex) -> pd.DatetimeIndex:
    return idx.tz_localize(None) if idx.tz is not None else idx


def signal_frame(symbol: str, rvol_threshold: float = 3.0) -> pd.DataFrame:
    y = YahooProvider(symbol)
    px = y.prices("max")
    if px.empty:
        return pd.DataFrame()
    df = daily_indicators(px)
    df.index = _naive(df.index).normalize()
    df["rvol_hit"] = df["rvol"] >= rvol_threshold
    df["up_day"] = df["Close"] > df["Close"].shift(1)
    df["ema_aligned"] = (df["Close"] > df["ema8"]) & (df["Close"] > df["ema20"])
    df["breakout50"] = df["Close"] >= df["Close"].rolling(50).max()
    df["sma50"] = df["Close"].rolling(50).mean()

    # Analyst revision score, rolling 30 calendar days, known as of each close
    acts = y.analyst_actions()
    if acts is not None and not acts.empty:
        a = acts.copy()
        a.index = _naive(a.index).normalize()
        pts = ((a["Action"] == "up").astype(int) - (a["Action"] == "down").astype(int)
               + (a["priceTargetAction"] == "Raises").astype(int)
               - (a["priceTargetAction"] == "Lowers").astype(int))
        cal = pts.groupby(level=0).sum()
        cal = cal.reindex(pd.date_range(min(cal.index.min(), df.index.min()), df.index.max()), fill_value=0)
        score = cal.rolling("30D").sum()
        df["analyst_score"] = score.reindex(df.index).values
        df["analyst_covered"] = df.index >= a.index.min()
    else:
        df["analyst_score"], df["analyst_covered"] = np.nan, False
    df["rev_analyst"] = df["analyst_score"] > 0

    # Most recent earnings surprise, effective from its reaction day for 63 sessions
    df["last_surprise"] = np.nan
    eh = y.earnings_history()
    for ts, row in eh[eh["eps_actual"].notna()].iterrows():
        d = reaction_day(ts, df.index)
        if d is None:
            continue
        i = df.index.get_loc(d)
        df.iloc[i:i + 63, df.columns.get_loc("last_surprise")] = row["surprise_pct"]
    df["rev_surprise"] = df["last_surprise"] > 0
    return df


# Fixed stops use levels known at the signal-day close. Trailing stops ratchet
# using only data through the prior session.
#   trail_ema20: exit next open after the first CLOSE below the 20-EMA, with the
#                original ema20 rule as an intraday disaster floor.
#   chand3:      chandelier, highest high since the signal day minus 3x ATR(14),
#                only ever moves up; triggers intraday.
STOP_RULES = ("none", "ema20", "sma50", "atr2", "atr3", "trail_ema20", "chand3")


def _stop_level(df: pd.DataFrame, i: int, entry: float, rule: str) -> float:
    if rule in ("ema20", "trail_ema20"):  # below 20-EMA or 10-day swing low, max 12% risk
        return max(min(df["ema20"].iloc[i], df["swing_low10"].iloc[i]), entry * 0.88)
    if rule == "sma50":
        return df["sma50"].iloc[i]
    if rule in ("atr2", "atr3"):
        return entry - int(rule[-1]) * df["atr14"].iloc[i]
    return np.nan


def _simulate(df: pd.DataFrame, i: int, hold: int, stop_rule: str, spy: pd.Series):
    entry_i = i + 1
    exit_i = entry_i + hold - 1
    if exit_i >= len(df):
        return None
    entry = df["Open"].iloc[entry_i]
    exit_px, exit_d, stopped = df["Close"].iloc[exit_i], df.index[exit_i], False
    o, h, l, c = (df[k].values for k in ("Open", "High", "Low", "Close"))
    ema20, atr = df["ema20"].values, df["atr14"].values
    if stop_rule == "chand3":
        stop, hh = -np.inf, h[i]
        for j in range(entry_i, exit_i + 1):
            stop = max(stop, hh - 3 * atr[j - 1])  # ratchet using prior-day data
            if l[j] <= stop:
                exit_px, exit_d, stopped = min(o[j], stop), df.index[j], True
                break
            hh = max(hh, h[j])
    elif stop_rule == "trail_ema20":
        floor = _stop_level(df, i, entry, stop_rule)
        for j in range(entry_i, exit_i + 1):
            if floor < entry and l[j] <= floor:
                exit_px, exit_d, stopped = min(o[j], floor), df.index[j], True
                break
            if c[j] < ema20[j] and j < exit_i:
                exit_px, exit_d, stopped = o[j + 1], df.index[j + 1], True
                break
    else:
        stop = _stop_level(df, i, entry, stop_rule)
        if not np.isnan(stop) and stop < entry:
            lows = df["Low"].iloc[entry_i:exit_i + 1]
            hit = lows[lows <= stop]
            if len(hit):
                j = df.index.get_loc(hit.index[0])
                exit_px = min(df["Open"].iloc[j], stop)
                exit_d, stopped = df.index[j], True
    ret = exit_px / entry - 1
    e_d = df.index[entry_i]
    spy_ret = np.nan
    if e_d in spy.index and exit_d in spy.index:
        spy_ret = spy[exit_d] / spy[e_d] - 1  # SPY close-to-close as benchmark
    return ret, spy_ret, stopped, exit_d


def run(tickers=None, rvol_threshold=3.0, holds=(30, 45, 60), start="2015-01-01",
        cooldown=20, progress=print, variants=None, stop_rules=("none", "ema20")):
    tickers = tickers or DEFAULT_UNIVERSE
    spy_px = YahooProvider("SPY").prices("max")
    spy = pd.Series(spy_px["Close"].values, index=_naive(spy_px.index).normalize())
    trades = []
    baseline = []
    for n, sym in enumerate(tickers, 1):
        try:
            df = signal_frame(sym, rvol_threshold)
        except Exception as e:
            progress(f"  {sym}: skipped ({e})")
            continue
        if df.empty:
            continue
        df = df[df.index >= pd.Timestamp(start)]
        progress(f"  [{n}/{len(tickers)}] {sym}: {int(df['rvol_hit'].sum())} RVOL>={rvol_threshold} days")
        for vname, conds in VARIANTS.items():
            if variants and not any(vname.startswith(v + " ") for v in variants):
                continue
            mask = df[conds].all(axis=1)
            if "rev_analyst" in conds:
                mask &= df["analyst_covered"]
            last = -10**9
            for i in np.flatnonzero(mask.values):
                if i - last < cooldown:
                    continue
                last = i
                for hold in holds:
                    for rule in stop_rules:
                        r = _simulate(df, i, hold, rule, spy)
                        if r is None:
                            continue
                        trades.append({"variant": vname, "ticker": sym, "signal_date": df.index[i],
                                       "hold": hold, "stop_rule": rule, "ret": r[0],
                                       "spy_ret": r[1], "stopped": r[2], "exit_date": r[3],
                                       "rvol": df["rvol"].iloc[i],
                                       "analyst_score": df["analyst_score"].iloc[i],
                                       "last_surprise": df["last_surprise"].iloc[i]})
        # Unconditional baseline: enter every 5th session, same holds, no stop
        for i in range(60, len(df) - max(holds) - 1, 5):
            for hold in holds:
                r = _simulate(df, i, hold, "none", spy)
                if r:
                    baseline.append({"ticker": sym, "hold": hold, "ret": r[0], "spy_ret": r[1]})
    return pd.DataFrame(trades), pd.DataFrame(baseline)


def summarize(trades: pd.DataFrame, baseline: pd.DataFrame) -> pd.DataFrame:
    def stats(g):
        r, ex = g["ret"], g["ret"] - g["spy_ret"]
        wins, losses = r[r > 0], r[r <= 0]
        return pd.Series({
            "n": len(r),
            "win_rate": (r > 0).mean() * 100,
            "mean_ret": r.mean() * 100,
            "median_ret": r.median() * 100,
            "avg_win": wins.mean() * 100 if len(wins) else np.nan,
            "avg_loss": losses.mean() * 100 if len(losses) else np.nan,
            "profit_factor": wins.sum() / -losses.sum() if losses.sum() < 0 else np.nan,
            "beat_spy": (ex > 0).mean() * 100,
            "mean_excess": ex.mean() * 100,
            "worst": r.min() * 100,
            "t_stat_excess": ex.mean() / (ex.std(ddof=1) / np.sqrt(ex.count())) if ex.count() > 2 else np.nan,
            "stopped_pct": g["stopped"].mean() * 100 if "stopped" in g else np.nan,
        })
    rows = trades.groupby(["variant", "stop_rule", "hold"]).apply(stats).reset_index()
    base = baseline.assign(stopped=False, stop_rule="none", variant="V0 baseline (any day)")
    rows = pd.concat([base.groupby(["variant", "stop_rule", "hold"]).apply(stats).reset_index(), rows])
    return rows.round(2)

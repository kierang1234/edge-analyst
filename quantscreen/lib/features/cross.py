"""Cross-market features: rolling correlation, sympathy catch-up rate (training years only), session-extreme SMT,
seasonality from training years only. ICT building blocks are re-exported from quantscreen.engine.smc.blocks."""
from __future__ import annotations

import numpy as np
import pandas as pd

from ...engine.smc.blocks import bos_events, fvgs, ifvgs, order_block, sweep_after  # noqa: F401  (ICT blocks, one place)
from .price import atr, regular


def rolling_corr(a: pd.Series, b: pd.Series, n: int = 60) -> pd.Series:
    ra, rb = a.pct_change(), b.reindex(a.index).ffill().pct_change()
    return ra.rolling(n).corr(rb)


def catch_up_rate(leader: pd.DataFrame, laggard: pd.DataFrame, train_end, lead_atr: float = 2.0, lag_atr: float = 0.5) -> dict:
    """Daily bars, training data only (bars before train_end): days the leader moved >= lead_atr ATR and the laggard
    <= lag_atr ATR; % of those days the laggard's NEXT day moved the leader's way."""
    end = pd.Timestamp(train_end, tz="UTC") if pd.Timestamp(train_end).tz is None else pd.Timestamp(train_end)
    L, G = leader[leader.index < end], laggard[laggard.index < end]
    j = L.index.intersection(G.index)
    L, G = L.loc[j], G.loc[j]
    lm = L["Close"].diff() / atr(L).shift(1)
    gm = G["Close"].diff() / atr(G).shift(1)
    nxt = G["Close"].shift(-1) - G["Close"]
    ev = (lm.abs() >= lead_atr) & (gm.abs() <= lag_atr) & nxt.notna()
    hits = (np.sign(nxt[ev]) == np.sign(lm[ev]))
    return {"events": int(ev.sum()), "rate": float(hits.mean() * 100) if ev.any() else float("nan")}


def session_smt(a: pd.DataFrame, b: pd.DataFrame, within: int = 3) -> pd.Series:
    """-1 (bearish) at bar i if one market made a new regular-session high in the last `within` bars (through i) and the other
    did not; +1 (bullish) for lows. Both on the same bar times; regular session only."""
    j = a.index.intersection(b.index)
    a, b = a.loc[j], b.loc[j]
    day = pd.Index(a.index.tz_convert("America/New_York").date)
    reg = regular(a)

    def new(df, col, fn):
        prev = df[col].where(reg).groupby(day).transform(lambda s: getattr(s, fn)().shift(1))
        return (df[col] > prev) if fn == "cummax" else (df[col] < prev)

    ah, bh, al, bl = new(a, "High", "cummax"), new(b, "High", "cummax"), new(a, "Low", "cummin"), new(b, "Low", "cummin")
    w = lambda s: s.astype(float).groupby(day).transform(lambda x: x.rolling(within, min_periods=1).max()) > 0  # noqa: E731
    bear = w(ah) ^ w(bh)
    bull = w(al) ^ w(bl)
    out = pd.Series(0, index=j)
    out[bear & ~bull] = -1
    out[bull & ~bear] = 1
    return out.where(reg, 0)


def seasonality(close: pd.Series, start_mmdd: str, days: int, train_years: list[int]) -> dict:
    """Average return of the calendar window (first close on/after start_mmdd through `days` sessions later) over the
    training years only, and the % of those years with the same sign as the average."""
    rets = []
    for y in train_years:
        s = close[close.index >= pd.Timestamp(f"{y}-{start_mmdd}", tz=close.index.tz)]
        if len(s) > days:
            rets.append(s.iloc[days] / s.iloc[0] - 1)
    if not rets:
        return {"years": 0, "avg": float("nan"), "same_sign_pct": float("nan")}
    r = np.array(rets)
    avg = r.mean()
    return {"years": len(r), "avg": float(avg), "same_sign_pct": float((np.sign(r) == np.sign(avg)).mean() * 100)}

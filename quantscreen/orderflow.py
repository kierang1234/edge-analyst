"""Order flow visualiser data: estimated buy vs sell volume per bar, cumulative delta,
a volume profile (POC and value area) and large prints, for one stock or market.

Yahoo has OHLCV bars, not the tape, so each bar's volume is split into buyers and
sellers by where it closed in its range (tick rule for flat bars). That is an
estimate of aggressor flow, not exchange order-book data.

Markets quoted without volume use a proxy:
  - FX pairs: the matching CME currency future (EURUSD -> 6E). USD-first pairs are
    inverted (USDJPY -> 1/6J, with buyers and sellers swapped).
  - Indices with no volume on the feed (DAX, FTSE): price activity (each bar's range)
    stands in for volume, which shows direction and intensity but not size.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from .flow import _signed_volume
from .instruments import resolve
from .providers import YahooProvider

ET = "America/New_York"
FX_FUTURES = {"EURUSD": ("6E=F", False), "GBPUSD": ("6B=F", False), "AUDUSD": ("6A=F", False),
              "NZDUSD": ("6N=F", False), "USDJPY": ("6J=F", True), "USDCAD": ("6C=F", True),
              "USDCHF": ("6S=F", True), "JP225": ("NKD=F", False)}
RANGES = {"today": ("5d", "1m"), "5d": ("5d", "5m")}
MAX_BARS = 400


def _feed(symbol: str, mode: str) -> tuple:
    """(yahoo symbol, invert, label) for the volume feed."""
    if mode == "invest":
        return symbol, False, symbol
    spec = resolve(symbol)
    key = spec["symbol"]
    if key in FX_FUTURES:
        f, inv = FX_FUTURES[key]
        return f, inv, f"{f} futures{' (inverted)' if inv else ''}"
    feed = spec.get("fut") or spec["cash"]
    return feed, False, feed


def _bars(feed: str, rng: str, invert: bool) -> pd.DataFrame:
    period, interval = RANGES[rng]
    df = YahooProvider(feed).prices(period, interval)
    if df is None or df.empty:
        raise ValueError(f"No intraday data for {feed}")
    df = df[["Open", "High", "Low", "Close", "Volume"]].dropna(subset=["Close"]).copy()
    df.index = df.index.tz_convert(ET) if df.index.tz is not None else df.index.tz_localize(ET)
    if invert:  # USD-first pair from a USD-second future: flip price and the side of every trade
        o, h, l, c = 1 / df["Open"], 1 / df["Low"], 1 / df["High"], 1 / df["Close"]
        df["Open"], df["High"], df["Low"], df["Close"] = o, h, l, c
    return df


def _session(df: pd.DataFrame, rng: str, feed: str) -> pd.DataFrame:
    """'today': the latest trading day. Futures days start at 18:00 ET the evening before;
    crypto days are UTC calendar days; stocks and cash indices use the exchange date."""
    if rng != "today":
        return df
    if feed.endswith("=F"):
        day = (df.index + pd.Timedelta(hours=6)).date
    elif feed.endswith("-USD"):
        day = df.index.tz_convert("UTC").date
    else:
        day = df.index.date
    return df[day == day[-1]]


def _aggregate(df: pd.DataFrame, n: int) -> pd.DataFrame:
    """Merge every n bars (keeps the chart under MAX_BARS points)."""
    if n <= 1:
        return df.set_index("t")
    g = np.arange(len(df)) // n
    out = df.groupby(g).agg(Open=("Open", "first"), High=("High", "max"), Low=("Low", "min"), Close=("Close", "last"),
                            Volume=("Volume", "sum"), buy=("buy", "sum"), sell=("sell", "sum"), t=("t", "first"))
    return out.set_index("t")


def _profile(df: pd.DataFrame, bins: int = 40) -> dict:
    lo, hi = float(df["Low"].min()), float(df["High"].max())
    if not hi > lo:
        return {}
    edges = np.linspace(lo, hi, bins + 1)
    buy, sell = np.zeros(bins), np.zeros(bins)
    for l, h, b, s in zip(df["Low"].to_numpy(), df["High"].to_numpy(), df["buy"].to_numpy(), df["sell"].to_numpy()):
        i0 = min(int((l - lo) / (hi - lo) * bins), bins - 1)
        i1 = min(int((h - lo) / (hi - lo) * bins), bins - 1)
        k = i1 - i0 + 1  # spread the bar's volume evenly over the price levels it traded
        buy[i0:i1 + 1] += b / k
        sell[i0:i1 + 1] += s / k
    tot = buy + sell
    poc = int(tot.argmax())
    # Value area: grow out from the POC, adding the busier neighbour, until 70% of volume
    a, b, inside = poc, poc, tot[poc]
    while inside < 0.7 * tot.sum() and (a > 0 or b < bins - 1):
        up = tot[b + 1] if b < bins - 1 else -1
        dn = tot[a - 1] if a > 0 else -1
        if up >= dn:
            b += 1
            inside += up
        else:
            a -= 1
            inside += dn
    mid = (edges[:-1] + edges[1:]) / 2
    return {"levels": [{"price": float(p), "buy": float(x), "sell": float(y)} for p, x, y in zip(mid, buy, sell)],
            "poc": float(mid[poc]), "vah": float(edges[b + 1]), "val": float(edges[a]), "step": float(edges[1] - edges[0])}


def order_flow(symbol: str, mode: str = "invest", rng: str = "today", align_to: float | None = None) -> dict:
    """align_to: the price the dashboard shows (cash index / broker-aligned), so the futures
    feed's levels are shifted onto it."""
    rng = rng if rng in RANGES else "today"
    feed, invert, label = _feed(symbol, mode)
    raw = _bars(feed, rng, invert)
    df = _session(raw, rng, feed)
    proxy = df["Volume"].sum() <= 0
    if proxy:  # no volume on this feed: let each bar's range stand in for activity
        tr = pd.concat([df["High"] - df["Low"], (df["Close"] - df["Close"].shift()).abs()], axis=1).max(axis=1)
        df = df.assign(Volume=tr.fillna(0) / max(float(tr.median() or 0), 1e-12) * 1000)
        label += " (no volume: price-activity proxy)"
    df = df[df["Volume"] > 0].copy()
    # Bad ticks: a wick far beyond the bar's body (futures feeds occasionally print one) would
    # stretch the chart and the profile, so cap wicks at 8x the typical bar range
    lim = 8 * float((df["High"] - df["Low"]).median() or 0)
    if lim > 0:
        prev = df["Close"].shift().fillna(df["Open"])
        df["Open"] = df["Open"].where((df["Open"] - prev).abs() <= lim, prev)  # bad opening tick
        body_hi, body_lo = df[["Open", "Close"]].max(axis=1), df[["Open", "Close"]].min(axis=1)
        df["High"] = np.minimum(df["High"], body_hi + lim)
        df["Low"] = np.maximum(df["Low"], body_lo - lim)
    if len(df) < 5:
        raise ValueError("Not enough intraday bars yet for this session")
    shift = 0.0
    if align_to and align_to > 0:
        shift = float(align_to) - float(df["Close"].iloc[-1])
        for c in ("Open", "High", "Low", "Close"):
            df[c] = df[c] + shift
    delta = _signed_volume(df)
    df = df.assign(delta=delta, buy=(df["Volume"] + delta) / 2, sell=(df["Volume"] - delta) / 2,
                   t=[int(t.timestamp()) for t in df.index])
    prof = _profile(df)
    vol = float(df["Volume"].sum())
    buy_pct = float(df["buy"].sum()) / vol * 100
    med = float(df["Volume"].median())
    big = df[df["Volume"] > 5 * med].nlargest(8, "Volume")
    mins = int(RANGES[rng][1][:-1])
    n_tail = max(5, len(df) // 6)  # the last sixth of the session
    tail = df.iloc[-n_tail:]
    tail_pct = float(tail["delta"].sum() / tail["Volume"].sum() * 100)
    chg = float(df["Close"].iloc[-1] / df["Open"].iloc[0] - 1) * 100
    net = float(delta.sum())
    px = float(df["Close"].iloc[-1])

    reads = []
    if buy_pct >= 55:
        reads.append(("good", f"Buyers dominated: {buy_pct:.0f}% of volume was estimated buying"))
    elif buy_pct <= 45:
        reads.append(("bad", f"Sellers dominated: {100 - buy_pct:.0f}% of volume was estimated selling"))
    else:
        reads.append(("ok", f"Balanced: {buy_pct:.0f}% buying vs {100 - buy_pct:.0f}% selling"))
    if chg > 0.1 and net < 0:
        reads.append(("bad", "Bearish divergence: price is up but cumulative delta is negative (rally on selling, can fade)"))
    elif chg < -0.1 and net > 0:
        reads.append(("good", "Bullish divergence: price is down but cumulative delta is positive (dip being bought / absorbed)"))
    if abs(tail_pct) >= 10:
        reads.append(("good" if tail_pct > 0 else "bad",
                      f"Latest flow leans {'buy' if tail_pct > 0 else 'sell'}: {tail_pct:+.0f}% net over the last {_span(n_tail * mins)}"))
    if prof:
        where = "above the value area (acceptance higher, bullish if it holds)" if px > prof["vah"] else \
            "below the value area (acceptance lower, bearish if it holds)" if px < prof["val"] else "inside the value area (balance: fade the edges)"
        reads.append(("good" if px > prof["vah"] else "bad" if px < prof["val"] else "ok",
                      f"Price is {where}; the most traded price (POC) is {prof['poc']:.{_dp(px)}f}"))
    if len(big):
        bs = big["delta"].sum() / big["Volume"].sum() * 100
        reads.append(("good" if bs > 15 else "bad" if bs < -15 else "ok",
                      f"{len(big)} large prints (5x normal bar volume), net {bs:+.0f}% {'buying' if bs >= 0 else 'selling'}"))

    k = int(np.ceil(len(df) / MAX_BARS))
    agg = _aggregate(df, k)
    cum = agg["buy"].sub(agg["sell"]).cumsum()
    d = _dp(px)
    return {
        "symbol": symbol.upper(), "feed": label, "range": rng, "proxy": proxy, "shift": round(shift, d),
        "interval": f"{k * mins}-minute",
        "from": str(df.index[0])[:16], "to": str(df.index[-1])[:16],
        "price": round(px, d), "change_pct": round(chg, 2), "volume": vol, "buy_pct": round(buy_pct, 1),
        "net_delta": net, "tail_delta_pct": round(tail_pct, 1),
        "bars": [{"t": int(t), "o": round(float(r.Open), d), "h": round(float(r.High), d), "l": round(float(r.Low), d),
                  "c": round(float(r.Close), d), "buy": float(r.buy), "sell": float(r.sell), "cum": float(cv)}
                 for t, r, cv in zip(agg.index, agg.itertuples(), cum)],
        "profile": {**prof, **{k: round(prof[k], d) for k in ("poc", "vah", "val")}} if prof else {},
        "large_prints": [{"t": int(t.timestamp()), "price": round(float(r.Close), d),
                          "volume": float(r.Volume), "buy_pct": round((r.Volume + r.delta) / 2 / r.Volume * 100),
                          "side": "buy" if r.delta > 0.1 * r.Volume else "sell" if r.delta < -0.1 * r.Volume else "mixed"}
                         for t, r in big.iterrows()],
        "reads": [{"level": l, "text": t} for l, t in reads],
        "method": "Estimated from OHLCV bars: each bar's volume is split by where it closed in its range. Not exchange tape or order-book data.",
    }


def _span(m: int) -> str:
    return f"{m} minutes" if m < 120 else f"{m / 60:.0f} hours"


def _dp(px: float) -> int:
    return 5 if px < 5 else 4 if px < 50 else 2

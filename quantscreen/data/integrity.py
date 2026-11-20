"""Data-integrity checks: bad volume prints, missing fields, price jumps.

Found on 20 Nov 2026: Yahoo served the website (Render) 15m QQQ bars with volumes of 75-137 million shares, more than QQQ trades
in a day, while the same request from the Mac returned ~5 million. RVOL read 10.8 instead of ~2. Same yfinance version, so the
bad prints come from Yahoo. `clean_intraday_volume` flags a bar whose volume is far above what the same time of day did in
the previous sessions and replaces it with that slot's median (so RVOL reads ~1 for that bar instead of 30), counting the
repairs in df.attrs["volume_repaired"].

Only earlier sessions set the baseline (no look-ahead). Missing data is UNKNOWN, never a failure.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

ET = "America/New_York"
SPIKE_X = 6.0       # a bar more than 6x its time-of-day median ...
SPIKE_MAX_X = 2.5   # ... and 2.5x the largest same-slot bar of the previous sessions is treated as a bad print
LOOKBACK = 20
MIN_SESSIONS = 5


def clean_intraday_volume(df: pd.DataFrame) -> pd.DataFrame:
    """Repair implausible intraday volume prints (see the module docstring). Returns a copy when anything changed."""
    if df is None or df.empty or "Volume" not in df or len(df) < 50:
        return df
    idx = df.index if df.index.tz is not None else df.index.tz_localize(ET)
    loc = idx.tz_convert(ET)
    slot = loc.hour * 60 + loc.minute
    date = pd.Index(loc.date)
    v = pd.Series(df["Volume"].to_numpy(dtype=float), index=range(len(df)))
    tbl = pd.DataFrame({"d": date, "s": slot, "v": v.to_numpy()})
    wide = tbl.pivot_table(index="d", columns="s", values="v", aggfunc="sum").sort_index()
    prior = wide.shift(1)  # earlier sessions only
    med = prior.rolling(LOOKBACK, min_periods=MIN_SESSIONS).median()
    mx = prior.rolling(LOOKBACK, min_periods=MIN_SESSIONS).max()
    m = np.array([med.at[d, s] if d in med.index and s in med.columns else np.nan for d, s in zip(tbl["d"], tbl["s"])])
    x = np.array([mx.at[d, s] if d in mx.index and s in mx.columns else np.nan for d, s in zip(tbl["d"], tbl["s"])])
    vals = tbl["v"].to_numpy()
    bad = (~np.isnan(m)) & (m > 0) & (vals > SPIKE_X * m) & (vals > SPIKE_MAX_X * x)
    if not bad.any():
        return df
    out = df.copy()
    col = out["Volume"].to_numpy(dtype=float)
    col[bad] = m[bad]
    out["Volume"] = col.astype(df["Volume"].dtype) if np.issubdtype(df["Volume"].dtype, np.integer) else col
    out.attrs["volume_repaired"] = int(bad.sum())
    out.attrs["volume_repaired_at"] = [str(t) for t in df.index[bad][-5:]]
    return out


QUOTE_FIELDS = ("prev_close", "market_cap", "forward_pe", "beta", "fifty_two_week_high", "fifty_two_week_low")


def check_quote(quote: dict, last_close: float | None, kind: str = "stock") -> dict:
    """Null fields and price jumps. Status: ok / warn. Missing fields are listed as UNKNOWN, never as a failure."""
    q = quote or {}
    missing = [k for k in QUOTE_FIELDS if q.get(k) is None or (isinstance(q.get(k), float) and np.isnan(q[k]))]
    issues = []
    px, pc = q.get("price"), q.get("prev_close")
    if px is None:
        issues.append("no current price")
    ref = pc if pc else last_close
    if px and ref:
        jump = px / ref - 1
        limit = 0.15 if kind == "stock" else 0.06
        if abs(jump) > limit:
            issues.append(f"price {px:.2f} is {jump:+.0%} from the previous close {ref:.2f}: check the feed before trusting levels")
    if missing:
        issues.append("unknown (no data from the feed): " + ", ".join(missing))
    return {"status": "warn" if issues else "ok", "missing": missing, "issues": issues}


def measured_reach(daily: pd.DataFrame, horizon: int = 40, pct: float = 90) -> float | None:
    """The `pct` percentile of the best gain (high over the next `horizon` sessions vs the close), from the market's own
    history: a cap on how far a swing target may sit. Descriptive and in-sample; None with under 250 sessions."""
    if daily is None or len(daily) < 250 + horizon:
        return None
    c, h = daily["Close"].to_numpy(float), daily["High"].to_numpy(float)
    fwd = pd.Series(h[::-1]).rolling(horizon, min_periods=horizon).max().to_numpy()[::-1]
    fwd = np.roll(fwd, -1)[: len(c) - horizon]  # highs strictly after each close
    gain = fwd / c[: len(c) - horizon] - 1
    gain = gain[~np.isnan(gain)][-2520:]  # last ~10 years
    return float(np.percentile(gain, pct)) if len(gain) >= 250 else None

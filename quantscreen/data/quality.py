"""Data quality checks and the DATA_QUALITY.md report."""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from .sessions import REGULAR, et_dates, minutes_since_open

TF_SECONDS = {"15m": 900, "1h": 3600, "1d": 86400, "1w": 7 * 86400}
REGULAR_BARS = {"15m": 26, "1h": 7}  # full US session 09:30-16:00
OUTLIER_Z = 8.0
# How much history Prompt 4 (backtests) needs before a timeframe counts as testable
NEEDED_DAYS = {"15m": 2 * 365, "1h": 2 * 365, "1d": 10 * 365, "1w": 10 * 365}


def check_frame(df: pd.DataFrame, tf: str, now: pd.Timestamp | None = None, ref_dates=None) -> dict:
    """Coverage, gaps, OHLC sanity, outliers, zero-volume bars and staleness for one series.
    df: a BarStore.load() frame (UTC index, OHLCV, Session)."""
    now = now or pd.Timestamp.now(tz="UTC")
    if df.empty:
        return {"n": 0}
    out: dict = {"n": len(df), "first": df.index[0], "last": df.index[-1],
                 "days": round((df.index[-1] - df.index[0]).total_seconds() / 86400, 1)}
    # Staleness: time since the last bar closed
    out["stale_min"] = round(max(0.0, (now - df.index[-1]).total_seconds() - TF_SECONDS[tf]) / 60, 1)
    reg = df[df["Session"] == REGULAR] if "Session" in df else df
    # Gaps
    if tf in REGULAR_BARS:
        per_day = pd.Series(et_dates(reg.index)).value_counts()
        if out["stale_min"] < 24 * 60:  # today's session is still in progress: not a gap
            per_day = per_day.drop(max(per_day.index), errors="ignore")
        short = per_day[per_day < REGULAR_BARS[tf]].sort_index()
        out["short_days"] = len(short)  # includes half-days (e.g. day after Thanksgiving)
        out["short_day_list"] = [f"{d} ({n}/{REGULAR_BARS[tf]})" for d, n in short.iloc[-5:].items()]
    elif tf == "1d" and ref_dates is not None:
        have = set(pd.Index(df.index.date))
        miss = sorted(d for d in ref_dates if d >= df.index[0].date() and d not in have)
        out["missing_days"] = len(miss)
        out["missing_day_list"] = [str(d) for d in miss[-5:]]
    # OHLC sanity
    o, h, l, c = (df[k] for k in ("Open", "High", "Low", "Close"))
    bad = (h < l) | (h < np.maximum(o, c) - 1e-9) | (l > np.minimum(o, c) + 1e-9) | (df[["Open", "High", "Low", "Close"]] <= 0).any(axis=1)
    out["bad_ohlc"] = int(bad.sum())
    out["bad_ohlc_list"] = [str(t)[:16] for t in df.index[bad][-5:]]
    # Bars off the normal time grid (e.g. an hourly bar at 13:00 when the session's are at :30)
    if tf in REGULAR_BARS:
        step = TF_SECONDS[tf] // 60
        off = reg.index[minutes_since_open(reg.index) % step != 0]
        out["off_grid"] = len(off)
        out["off_grid_list"] = [str(t)[:16] for t in off[-5:]]
    # Outliers: bar-to-bar log return more than OUTLIER_Z robust standard deviations out. Intraday:
    # within a session only (the opening gap is reported separately as the largest gaps)
    r = np.log(reg["Close"]).diff()
    if tf in REGULAR_BARS:
        d = pd.Series(et_dates(reg.index), index=reg.index)
        first = d != d.shift()
        gaps = r[first].dropna()
        out["largest_open_gaps"] = [f"{str(t)[:10]} ({gaps[t] * 100:+.1f}%)" for t in gaps.abs().sort_values(ascending=False).index[:3]]
        r = r[~first]
    r = r.dropna()
    if len(r) > 30:
        med = r.median()
        mad = 1.4826 * (r - med).abs().median()
        if mad > 0:
            z = (r - med).abs() / mad
            big = z[z > OUTLIER_Z].sort_values(ascending=False)
            out["outliers"] = len(big)
            out["outlier_list"] = [f"{str(t)[:16]} ({r[t] * 100:+.1f}%)" for t in big.index[:5]]
    out["zero_volume_regular"] = int((reg["Volume"] <= 0).sum())
    return out


def _fmt_date(t) -> str:
    return str(t)[:16].replace("T", " ") if isinstance(t, pd.Timestamp) else str(t)


def compare_providers(a: pd.DataFrame, b: pd.DataFrame) -> dict:
    """Overlapping closes from two providers: median and 95th-percentile % difference."""
    j = a[["Close"]].join(b[["Close"]], how="inner", lsuffix="_a", rsuffix="_b")
    if j.empty:
        return {"overlap": 0}
    d = (j["Close_a"] / j["Close_b"] - 1).abs() * 100
    return {"overlap": len(j), "median_diff_pct": round(float(d.median()), 4), "p95_diff_pct": round(float(d.quantile(.95)), 4),
            "over_0_5pct": int((d > 0.5).sum())}


def write_report(store, providers: list, symbols: list, tfs: tuple, universe: dict, path: Path,
                 now: pd.Timestamp | None = None) -> str:
    """Build DATA_QUALITY.md from what's in the store."""
    from .providers import get_provider
    now = now or pd.Timestamp.now(tz="UTC")
    L = [f"# Data quality report", "",
         f"Generated {now.strftime('%Y-%m-%d %H:%M')} UTC from `data/bars.db`. Re-run: `python -m quantscreen.data report`.", "",
         "## Caveats that apply to everything below", "",
         f"- **QQQ is a proxy.** {universe['proxy']['note']}",
         f"- **{universe['survivorship']}**",
         "- Timestamps are UTC bar-open times. Sessions: pre 04:00-09:30, regular 09:30-16:00, post 16:00-20:00 New York time.",
         "- Prices are adjusted for splits and dividends, so old prices won't match an unadjusted chart.",
         "- Outliers are flagged, not removed: most are real (earnings gaps, market shocks). Check any that matter.",
         "- Short sessions include half-days (e.g. 3 Jul, day after Thanksgiving, 24 Dec) as well as real gaps. On half-days the "
         "13:00-16:00 after-hours bars are labelled regular and show up as off-grid bars (there's no holiday calendar yet).",
         "- Only completed bars are stored: the bar still forming when data is pulled is left out.",
         "- Yahoo hourly bars: regular-session bars start at :30 (09:30, 10:30 ... 15:30) but pre/post-market bars "
         "start on the hour, so the 09:00 pre-market bar overlaps the first half hour. Use regular-session bars for tests.", ""]
    for pname in providers:
        lim = get_provider(pname).limits()
        L += [f"## Provider: {pname}", "", f"- Feed: {lim['feed']}", f"- Delay: {lim['delay']}",
              f"- Adjusted: {lim['adjusted']}", f"- Extended hours: {lim['extended_hours']}", f"- Fragility: {lim['fragility']}",
              "- Stated history: " + "; ".join(f"{k} {v}" for k, v in lim["history"].items()), ""]
        ref = store.load("QQQ", "1d", pname)
        ref_dates = set(ref.index.date) if not ref.empty else None
        for tf in tfs:
            rows = []
            for sym in symbols:
                df = store.load(sym, tf, pname)
                q = check_frame(df, tf, now, ref_dates if sym != "QQQ" else None)
                if not q.get("n"):
                    log = store.fetch_log(pname, sym, tf)
                    rows.append((sym, q, log))
                    continue
                rows.append((sym, q, store.fetch_log(pname, sym, tf)))
            have = [q for _, q, _ in rows if q.get("n")]
            if not have:
                L += [f"### {tf}: no data", ""]
                continue
            span = np.median([q["days"] for q in have])
            enough = span >= NEEDED_DAYS[tf]
            L += [f"### {tf}", "",
                  f"Median history: **{span:,.0f} calendar days** across {len(have)} symbols. "
                  + (f"Meets the {NEEDED_DAYS[tf] // 365}-year minimum for back-testing (Prompt 4)." if enough else
                     f"**Not enough for back-testing** (want {NEEDED_DAYS[tf] // 365}+ years): results on this timeframe will be "
                     "a few hundred trades from one market regime at best."), ""]
            gap_col = "Short sessions" if tf in REGULAR_BARS else "Missing days vs QQQ" if tf == "1d" else "Gaps"
            out_col = "Outliers within session (>8 robust sd)" if tf in REGULAR_BARS else "Outliers (>8 robust sd)"
            L += [f"| Symbol | Bars | From | To | Stale (min) | {gap_col} | Off-grid bars | Bad OHLC | {out_col} | Zero-vol regular bars | Dropped at fetch |",
                  "|---|---|---|---|---|---|---|---|---|---|---|"]
            notes = []
            for sym, q, log in rows:
                if not q.get("n"):
                    L.append(f"| {sym} | 0 | | | | | | | | | {log.get('error') or 'not fetched'} |")
                    continue
                gaps = q.get("short_days", q.get("missing_days", ""))
                dropped = (log.get("dropped_duplicates") or 0) + (log.get("dropped_missing_close") or 0)
                L.append(f"| {sym} | {q['n']:,} | {_fmt_date(q['first'])} | {_fmt_date(q['last'])} | {q['stale_min']:,.0f} | {gaps} | "
                         f"{q.get('off_grid', '')} | {q['bad_ohlc']} | {q.get('outliers', 0)} | {q['zero_volume_regular']} | {dropped} |")
                for k in ("short_day_list", "missing_day_list", "off_grid_list", "bad_ohlc_list", "outlier_list", "largest_open_gaps"):
                    if q.get(k) and sym in ("QQQ",) + tuple(symbols[1:4]):
                        notes.append(f"- {sym} {k.replace('_list', '').replace('_', ' ')}: {', '.join(q[k])}")
            L += [""] + (["Examples (latest few):", ""] + notes + [""] if notes else [])
    if len(providers) > 1:
        L += ["## Provider comparison", "", "| Symbol | TF | Overlapping bars | Median close diff % | 95th pct diff % | Bars > 0.5% apart |",
              "|---|---|---|---|---|---|"]
        for sym in symbols[:5]:
            for tf in tfs:
                c = compare_providers(store.load(sym, tf, providers[0]), store.load(sym, tf, providers[1]))
                if c.get("overlap"):
                    L.append(f"| {sym} | {tf} | {c['overlap']:,} | {c['median_diff_pct']} | {c['p95_diff_pct']} | {c['over_0_5pct']} |")
        L.append("")
    else:
        L += ["## Provider comparison", "", "Only one provider has data. Add Alpaca paper keys to `.env` (see CLAUDE.md) and run "
              "`python -m quantscreen.data update --provider alpaca` to compare feeds and measure Alpaca's real history depth.", ""]
    text = "\n".join(L)
    path.write_text(text)
    return text

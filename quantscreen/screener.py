"""Watchlist screener. Built from the user's original screen_stocks() (8/20 EMA,
RVOL >= 2, forward P/E, market cap) and extended with:
  - RVOL that is not understated mid-session (time-of-day projection)
  - the 20-EMA leg of the trend rule and a steep-downtrend veto
  - O'Glove earnings-quality verdict and PEG/FCF-yield safety net (Phase 1 gate)
  - Greenblatt magic-formula ranks across the list
  - point-in-time analyst revision score
  - mechanical stop / target levels
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from .flow import daily_indicators, intraday_flow, revision_score
from .providers import YahooProvider
from .quality import FIN_REASON, FINANCIAL_SECTORS, magic_formula, not_applicable, oglove, safety_net

EXCLUDE_SECTORS = {"Financial Services", "Utilities"}  # Greenblatt excludes these from ranking


def trade_levels(df: pd.DataFrame) -> dict:
    r = df.iloc[-1]
    entry = r["Close"]
    stop = min(r["ema20"], r["swing_low10"]) - 0.25 * r["atr14"]
    stop = max(stop, entry * 0.88)
    risk = entry - stop
    if risk <= 0:
        return {"entry": entry, "stop": np.nan, "t1": np.nan, "t2": np.nan, "risk_pct": np.nan}
    t2 = max(entry + 3.5 * risk, r["high52w"]) if r["high52w"] > entry * 1.05 else entry + 3.5 * risk
    return {"entry": round(entry, 2), "stop": round(stop, 2), "t1": round(entry + 2 * risk, 2),
            "t2": round(t2, 2), "risk_pct": round(risk / entry * 100, 1)}


def market_open_now() -> bool:
    now = pd.Timestamp.now(tz="America/New_York")
    return now.weekday() < 5 and pd.Timestamp("09:30").time() <= now.time() < pd.Timestamp("16:00").time()


def screen_one(symbol: str, live: bool) -> dict:
    y = YahooProvider(symbol)
    px = y.prices("2y")
    if len(px) < 60:
        raise ValueError("insufficient price history")
    df = daily_indicators(px)
    info = y.info()
    rvol = df["rvol20"].iloc[-1]
    rvol_basis = "close"
    if not live and market_open_now():
        # Today's bar is still forming; report the last completed session instead
        rvol, rvol_basis = df["rvol20"].iloc[-2], "prior close"
    if live:
        sess = intraday_flow(y, df["avg_vol20"].iloc[-1]).get("session", {})
        if sess and not sess.get("complete") and sess.get("projected_rvol") == sess.get("projected_rvol"):
            rvol, rvol_basis = sess["projected_rvol"], f"projected@{sess['as_of_slot']}"
    row = {
        "Ticker": symbol,
        "Sector": info.get("sector"),
        "Price": round(df["Close"].iloc[-1], 2),
        "RVOL": round(rvol, 2),
        "RVOL basis": rvol_basis,
        "Max RVOL 10d": round(df["rvol20"].iloc[-10:].max(), 2),
        "Above 8-EMA": bool(df["Close"].iloc[-1] > df["ema8"].iloc[-1]),
        "Above 20-EMA": bool(df["Close"].iloc[-1] > df["ema20"].iloc[-1]),
        "% off 52w high": round((df["Close"].iloc[-1] / df["high52w"].iloc[-1] - 1) * 100, 1),
        "Forward P/E": info.get("forwardPE", np.nan),
        "Market Cap ($B)": round(info["marketCap"] / 1e9, 2) if info.get("marketCap") else np.nan,
        "Analyst rev 30d": revision_score(y.analyst_actions(), pd.Timestamp.now().normalize() + pd.Timedelta(days=1)),
    }
    try:
        annual, quarterly = y.statements("annual"), y.statements("quarterly")
        og = not_applicable(FIN_REASON) if info.get("sector") in FINANCIAL_SECTORS else oglove(annual, quarterly)
        sn = safety_net(annual, quarterly, info, y.estimate_trends())
        mf = magic_formula(annual, quarterly, info)
        row.update({
            "O'Glove": og["verdict"],
            "FCF/NI 3y": round(og["fcf_to_ni_3y"], 2) if og["fcf_to_ni_3y"] == og["fcf_to_ni_3y"] else np.nan,
            "ROIC %": round(sn["roic"] * 100, 1) if sn["roic"] == sn["roic"] else np.nan,
            "PEG": sn["peg_yahoo"] or sn["peg_forward"],
            "FCF yield %": round(sn["fcf_yield"] * 100, 2) if sn["fcf_yield"] == sn["fcf_yield"] else np.nan,
            "Safety net": "FAIL" if any(f[0] == "SEVERE" for f in sn["flags"]) else
                          ("CAUTION" if any(f[0] == "WARN" for f in sn["flags"]) else "PASS"),
            "EY %": mf["earnings_yield"] * 100,
            "ROC %": mf["return_on_capital"] * 100,
        })
    except Exception as e:
        row.update({"O'Glove": f"n/a ({type(e).__name__})", "Safety net": "n/a"})
    steep_down = df["Close"].iloc[-1] < df["ema20"].iloc[-1] < df["ema50"].iloc[-1]
    row["Breakout"] = bool(row["RVOL"] >= 2.0 and row["Above 8-EMA"] and row["Above 20-EMA"] and not steep_down)
    row.update({k.title() if k != "risk_pct" else "Risk %": v for k, v in trade_levels(df).items()})
    return row


def screen_stocks(ticker_list, live: bool | None = None, progress=print) -> pd.DataFrame:
    live = market_open_now() if live is None else live
    results = []
    progress(f"Running quantitative and volume breakout screen ({'live session' if live else 'last close'})...")
    for symbol in ticker_list:
        try:
            results.append(screen_one(symbol.upper().strip(), live))
        except Exception as e:
            progress(f"Error processing {symbol}: {e}")
    df = pd.DataFrame(results)
    if df.empty:
        return df
    # Greenblatt ranks: rank EY and ROC separately (1 = best), sum, lower is better
    eligible = ~df["Sector"].isin(EXCLUDE_SECTORS) & df.get("EY %", pd.Series(dtype=float)).notna()
    if eligible.any():
        e = df[eligible]
        df.loc[eligible, "Magic rank"] = (e["EY %"].rank(ascending=False) + e["ROC %"].rank(ascending=False)).rank()
    for c in ("EY %", "ROC %"):
        if c in df:
            df[c] = df[c].round(1)
    # Composite gate: Phase 1 not failed AND Phase 3 breakout
    df["Actionable"] = df["Breakout"] & (df["O'Glove"] != "FAIL") & (df["Safety net"] != "FAIL")
    return df.sort_values(["Actionable", "Breakout", "Magic rank"], ascending=[False, False, True])


def load_tickers(path: str) -> list:
    """Accepts a Finviz CSV export (has a 'Ticker' column) or one ticker per line."""
    p = Path(path)
    if p.suffix.lower() == ".csv":
        df = pd.read_csv(p)
        col = next(c for c in df.columns if c.lower() in ("ticker", "symbol"))
        return df[col].dropna().astype(str).tolist()
    return [t.strip() for t in p.read_text().replace(",", "\n").splitlines() if t.strip()]

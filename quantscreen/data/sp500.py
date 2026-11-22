"""Current S&P 500 members (Wikipedia API, the same polite fetch as n100_history) and the frozen large-US universe of the pooled
pullback forward test (validation/forward_pullback_us_large.json).

The frozen list is written once, at registration, from data before the forward start: S&P 500 + Nasdaq-100 members with an average
traded value of at least MIN_DOLLAR_VOL over the 20 completed sessions before the freeze. It is never rebuilt for that test: a later
list would be a different hypothesis. Trading 212 availability cannot be checked automatically (its site blocks automated reading),
so the list is "large, liquid US stocks", labelled as such."""
from __future__ import annotations

import json
import re

import pandas as pd

from .n100_history import DIR, _clean, _wikitext

SP500 = DIR / "sp500_current.csv"
US_LARGE = DIR / "us_large_frozen.csv"
US_LARGE_META = DIR / "us_large_meta.json"
MIN_DOLLAR_VOL = 300e6  # same bar as emails.MIN_STOCK_DOLLAR_VOL
SYM = re.compile(r"\{\{\s*(?:Nyse|Nasdaq|NYSE|NASDAQ|Cboe|BATS)\w*\s*\|\s*([A-Za-z0-9.\-]+)")


def yahoo_ticker(t: str) -> str:
    return t.upper().replace(".", "-")  # BRK.B -> BRK-B


def parse_sp500(w: str) -> list:
    start = w.index('id="constituents"')
    end = w.index("|}", start)
    out, first = [], False
    for ln in w[start:end].splitlines():
        if ln.startswith("|-"):
            first = True
            continue
        if first and ln.startswith("|"):
            first = False
            m = SYM.search(ln)
            t = m.group(1) if m else re.sub(r"[^A-Z0-9.\-]", "", _clean(ln.lstrip("|")).upper())
            if t:
                out.append(yahoo_ticker(t))
    return list(dict.fromkeys(out))


def fetch() -> dict:
    w, rev = _wikitext("List of S&P 500 companies")
    cur = parse_sp500(w)
    pd.DataFrame({"ticker": cur}).to_csv(SP500, index=False)
    return {"current": len(cur), "revision": rev}


SP400 = DIR / "sp400_current.csv"
SP600 = DIR / "sp600_current.csv"
COMMODITIES = ["GC=F", "SI=F", "PL=F", "PA=F", "HG=F", "CL=F", "BZ=F", "NG=F", "RB=F", "HO=F",
               "ZC=F", "ZW=F", "ZS=F", "KC=F", "SB=F", "CC=F", "CT=F", "LE=F"]  # Yahoo continuous futures (front month, not back-adjusted)


def fetch_broad() -> dict:
    """Current S&P MidCap 400 and SmallCap 600 members (Wikipedia), for the broad historic study. Today's members only."""
    out = {}
    for page, f in (("List of S&P 400 companies", SP400), ("List of S&P 600 companies", SP600)):
        w, rev = _wikitext(page)
        cur = parse_sp500(w)
        pd.DataFrame({"ticker": cur}).to_csv(f, index=False)
        out[f.name] = {"members": len(cur), "revision": rev}
    return out


def dollar_volume(df: pd.DataFrame, before: pd.Timestamp, sessions: int = 20) -> float | None:
    d = df[df.index < before].tail(sessions)
    if len(d) < sessions:
        return None
    return float((d["Close"] * d["Volume"]).mean())


def freeze(store, before: pd.Timestamp, n100: list) -> dict:
    """Write the frozen universe from bars strictly before `before`. Refuses to overwrite an existing frozen list."""
    if US_LARGE.exists():
        raise SystemExit(f"{US_LARGE.name} already exists: the pre-registered list is frozen")
    sp = list(pd.read_csv(SP500)["ticker"])
    cand = list(dict.fromkeys(sp + list(n100)))
    keep, thin, none = [], [], []
    for t in cand:
        dv = dollar_volume(store.load(t, "1d"), before)
        (none if dv is None else keep if dv >= MIN_DOLLAR_VOL else thin).append(t)
    pd.DataFrame({"ticker": keep}).to_csv(US_LARGE, index=False)
    meta = {"frozen": str(pd.Timestamp.now(tz="UTC"))[:16], "bars_before": str(before.date()), "candidates": len(cand),
            "kept": len(keep), "below_liquidity": thin, "no_bars": none, "min_dollar_vol": MIN_DOLLAR_VOL,
            "source": "S&P 500 (en.wikipedia.org 'List of S&P 500 companies') + backtests/universe/nasdaq100_current.csv"}
    US_LARGE_META.write_text(json.dumps(meta, indent=1))
    return meta


if __name__ == "__main__":  # python -m quantscreen.data.sp500 fetch | freeze YYYY-MM-DD
    import sys
    from .store import BarStore
    if sys.argv[1:2] == ["fetch"]:
        print(fetch())
    elif sys.argv[1:2] == ["broad"]:
        print(fetch_broad())
    elif sys.argv[1:2] == ["freeze"]:
        from ..bt.run import universe
        print(json.dumps(freeze(BarStore(), pd.Timestamp(sys.argv[2], tz="UTC"), universe("nasdaq100_current")), indent=1))
    else:
        raise SystemExit("usage: python -m quantscreen.data.sp500 fetch | freeze YYYY-MM-DD")

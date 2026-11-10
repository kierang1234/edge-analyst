"""In-sample (development) replay of the email's ordered check, quantscreen/notify/confluence_v2.py.

Every completed 1h bar before the holdout start is checked with only the bars up to it. A signal opens a plan exactly as the
forward test settles it (validation/forward_confluence_v2.json rules): next-bar fill, limit cancelled if Target 1 comes first,
half at T1 and half at T2, stop first, gap fills, costs from data/costs.csv (unconfirmed estimates) subtracted in R.
One trade per 4H sweep, and no new signal on a market until its trade has closed.

Markets: QQQ + 14 stocks from the bar store (regular session), and Yahoo's continuous front-month futures (about two years
of 1h bars; rolls between contracts can create gaps). Each trade is tagged full (all 4 steps + 2 confirmations) or close.

Output: backtests/email_v2_insample.json and a section printed for research/RESULTS.md.
Run: .venv/bin/python research/email_v2_study.py [--v3]   (needs the network for the futures; --v3 replays confluence_v3 instead)
"""
from __future__ import annotations

import json
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

VERSION = 3 if "--v3" in sys.argv else 2
OUT = ROOT / "backtests" / ("email_v3_insample.json" if VERSION == 3 else "email_v2_insample.json")
FUTURES = {"US100": "NQ=F", "US500": "ES=F", "US30": "YM=F", "US2000": "RTY=F",
           "GOLD": "GC=F", "SILVER": "SI=F", "PLATINUM": "PL=F", "OIL": "CL=F", "BRENT": "BZ=F", "NATGAS": "NG=F", "GASOLINE": "RB=F",
           "CORN": "ZC=F", "SOYBEAN": "ZS=F", "CHWHEAT": "ZW=F", "COFFEE": "KC=F", "SUGAR": "SB=F", "COCOA": "CC=F",
           "US10YR": "ZN=F", "USBOND": "ZB=F", "US5YR": "ZF=F", "US2YR": "ZT=F", "UBOND": "UB=F"}
GROUP = {**{s: "index futures" for s in ("US100", "US500", "US30", "US2000")},
         **{s: "metals and energy" for s in ("GOLD", "SILVER", "PLATINUM", "OIL", "BRENT", "NATGAS", "GASOLINE")},
         **{s: "agricultural" for s in ("CORN", "SOYBEAN", "CHWHEAT", "COFFEE", "SUGAR", "COCOA")},
         **{s: "bonds" for s in ("US10YR", "USBOND", "US5YR", "US2YR", "UBOND")}}
STOCKS = ["QQQ", "NVDA", "AAPL", "MSFT", "AMZN", "GOOGL", "META", "AVGO", "TSLA", "AMD", "NFLX", "MU", "PLTR", "COIN", "CRWD"]
WARM_BARS = 200


def load(symbol: str, end: pd.Timestamp) -> pd.DataFrame | None:
    if symbol in FUTURES:
        from quantscreen.providers import YahooProvider
        df = YahooProvider(FUTURES[symbol]).prices("730d", "1h")
        df = df.copy()
        df.index = df.index.tz_convert("UTC")
    else:
        from quantscreen.data.store import BarStore
        df = BarStore().load(symbol, "1h")
        df = df[df["Session"] == "regular"]
    df = df[["Open", "High", "Low", "Close", "Volume"]].dropna()
    df = df[df.index + pd.Timedelta(hours=1) <= end]  # development data only: every bar has closed before the holdout start
    return df if len(df) > WARM_BARS + 100 else None


def replay(symbol: str) -> dict:
    from quantscreen.bt.forward_confluence import _bars, settle_legs, signals_at
    from quantscreen.bt.split import holdout_start
    rules = json.loads((ROOT / "validation" / f"forward_confluence_v{VERSION}.json").read_text())["rules"]
    rules = {"fill_window_bars": rules["fill_window_bars"], "max_hold_bars": 14}
    end = holdout_start("1h")
    try:
        df = load(symbol, end)
    except Exception as e:
        return {"symbol": symbol, "error": str(e)[:100]}
    if df is None:
        return {"symbol": symbol, "error": "too few bars"}
    bars, seen, trades, unfilled = _bars(df), set(), [], 0
    h = {"version": 3} if VERSION == 3 else {"version": 2, "min_total": 5}
    i = WARM_BARS
    while i < len(df) - 1:
        step = i + 1
        for res, key, hold in signals_at(bars, i, h):
            if key in seen:
                continue
            seen.add(key)
            plan = res["plan"]
            kind = "market" if plan["entry"] == bars[i]["c"] else "limit"
            got = settle_legs(symbol, plan, kind, bars[i + 1]["t"], df.iloc[i + 1:], {**rules, "max_hold_bars": hold})
            if got is None:
                i = len(df)
                break
            if not got["filled"]:
                unfilled += 1
                continue
            trades.append({"t": bars[i]["t"], "side": plan["side"], "full": bool(res["ok"]), "hold": res["hold"][0], "r": round(got["net_r"], 4)})
            step = int(df.index.searchsorted(pd.Timestamp(got["exit_utc"], unit="s", tz="UTC"))) + 1
            break
        i = step if i < len(df) else i
    return {"symbol": symbol, "group": GROUP.get(symbol, "stocks"), "from": str(df.index[WARM_BARS].date()), "to": str(df.index[-1].date()),
            "bars": len(df), "unfilled": unfilled, "trades": trades}


def stats(rs: list) -> dict:
    a = np.array(rs, float)
    if not len(a):
        return {"n": 0}
    return {"n": int(len(a)), "won_pct": round(float((a > 0).mean() * 100), 1), "avg_r": round(float(a.mean()), 3),
            "se_r": round(float(a.std(ddof=1) / np.sqrt(len(a))), 3) if len(a) > 1 else None}


def summarise(rows: list) -> dict:
    out = {"what": "in-sample (development) replay of confluence_v2, before the holdout start; costs are unconfirmed estimates",
           "symbols": {}, "groups": {}}
    groups: dict = {}
    for r in rows:
        if "error" in r:
            out["symbols"][r["symbol"]] = {"error": r["error"]}
            continue
        t = r["trades"]
        rec = {"group": r["group"], "from": r["from"], "to": r["to"], "unfilled": r["unfilled"],
               "all": stats([x["r"] for x in t]), "full": stats([x["r"] for x in t if x["full"]]), "close": stats([x["r"] for x in t if not x["full"]])}
        out["symbols"][r["symbol"]] = rec
        g = groups.setdefault(r["group"], {"trades": [], "from": r["from"], "to": r["to"], "symbols": []})
        g["trades"] += t
        g["symbols"].append(r["symbol"])
        g["from"], g["to"] = min(g["from"], r["from"]), max(g["to"], r["to"])
    for name, g in groups.items():
        t = g["trades"]
        out["groups"][name] = {"symbols": g["symbols"], "from": g["from"], "to": g["to"], "all": stats([x["r"] for x in t]),
                               "full": stats([x["r"] for x in t if x["full"]]), "close": stats([x["r"] for x in t if not x["full"]])}
    return out


def main() -> None:
    syms = list(FUTURES) + STOCKS
    with ProcessPoolExecutor(4) as ex:
        rows = list(ex.map(replay, syms))
    s = summarise(rows)
    OUT.write_text(json.dumps(s, indent=2) + "\n")
    print("| Group | Markets | Dates | All trades | Won | Avg R | Full setups | Won | Avg R | Close setups | Won | Avg R |")
    print("|---|---|---|---|---|---|---|---|---|---|---|---|")
    for name, g in s["groups"].items():
        f = lambda k: f"{g[k].get('n', 0)} | {g[k].get('won_pct', '-')}% | {g[k].get('avg_r', '-')}"
        print(f"| {name} | {len(g['symbols'])} | {g['from']} to {g['to']} | {f('all')} | {f('full')} | {f('close')} |")
    errs = {k: v["error"] for k, v in s["symbols"].items() if "error" in v}
    if errs:
        print("Not loaded:", errs)


if __name__ == "__main__":
    main()

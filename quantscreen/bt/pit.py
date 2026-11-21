"""Phase 4: daily_pullback_uptrend on point-in-time Nasdaq-100 members vs today's 30 (validation/phase4_pit.json).

Development data only (bars before the 1d holdout start); the setup file is unchanged. `python -m quantscreen.bt pit` writes
backtests/universe/pit_daily_pullback.json.
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

from ..data import n100_history as nh
from ..data.store import BarStore
from ..data.universe import NASDAQ100_LIQUID
from .engine import run_orders
from .rules import atr, orders_for
from .run import load_config
from .split import holdout_start, load_dev

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "backtests" / "universe" / "pit_daily_pullback.json"
ALIAS = {"FB": "META", "PCLN": "BKNG"}  # renamed tickers whose history Yahoo keeps under the new symbol


def _prices(tickers: list, store: BarStore, log=print) -> dict:
    from ..data.yahoo import YahooBars
    y, out, missing = YahooBars(), {}, []
    for t in tickers:
        sym = ALIAS.get(t, t)
        try:
            if store.last_ts("yahoo", sym, "1d") is None:
                store.update(sym, "1d", y)
            df = load_dev(sym, "1d", store)
        except Exception as e:
            log(f"  {t}: {type(e).__name__}: {str(e)[:80]}")
            df = pd.DataFrame()
        if len(df) > 260:
            out[t] = df
        else:
            missing.append(t)
    return out, missing


def _trades(data: dict, cfg: dict, start, end, member_filter: bool) -> pd.DataFrame:
    rows = []
    for t, df in data.items():
        orders = orders_for(df, cfg)
        a = atr(df)
        keep = []
        for od in orders:
            d = df.index[od["i"]].tz_convert(None).normalize() if df.index.tz is not None else df.index[od["i"]].normalize()
            if not (start <= d < end):
                continue
            if member_filter:
                m = nh.members(d.date())
                if m is None or t not in m:
                    continue
            od["atr"] = float(a[od["i"]]) if not np.isnan(a[od["i"]]) else None
            keep.append(od)
        rows += run_orders(df, keep, cfg["targets"], t, cfg["id"], ("shares",))
    return pd.DataFrame(rows)


def _judge(t: pd.DataFrame) -> dict:
    from ..edge.factorlab import _days, boot
    if t is None or not len(t):
        return {"n": 0}
    t = t.sort_values("fill_time")
    r = t["net_r_shares"].to_numpy(float)
    b = boot(_days(t["fill_time"].astype(str)), lambda i: float(r[i].mean()))
    srt = np.sort(r)
    return {"n": int(len(t)), "symbols": int(t["symbol"].nunique()), "from": str(t["fill_time"].min())[:10], "to": str(t["fill_time"].max())[:10],
            "net_r": round(float(r.mean()), 4), "ci95": b["ci95"], "gross_r": round(float(t["gross_r"].mean()), 4),
            "won": round(float((r > 0).mean()), 3), "without_best_5": round(float(srt[:-5].mean()), 4) if len(r) > 10 else None,
            "by_year": {int(y): round(float(g.mean()), 3) for y, g in t["net_r_shares"].groupby(pd.to_datetime(t["fill_time"], utc=True).dt.year)}}


def run(log=print) -> dict:
    store = BarStore()
    cfg = load_config(ROOT / "setups" / "daily_pullback_uptrend.json")
    meta = json.loads(nh.META.read_text())
    start = pd.Timestamp(meta["first_change"])
    end = holdout_start("1d", store).tz_convert(None).normalize()
    ever = nh.ever_members(start, end - pd.Timedelta(days=1))
    log(f"{len(ever)} tickers were Nasdaq-100 members between {start.date()} and {end.date()}; loading daily bars")
    data, missing = _prices(ever, store, log)
    # coverage: member-days with prices, sampled at month ends
    cov_m, cov_p = 0, 0
    for d in pd.date_range(start, end - pd.Timedelta(days=1), freq="ME"):
        mem = nh.members(d.date()) or set()
        cov_m += len(mem)
        cov_p += sum(1 for t in mem if t in data and len(data[t].loc[:d.tz_localize("UTC") if data[t].index.tz is not None else d]) > 200)
    today = set(pd.read_csv(nh.CURRENT)["ticker"])
    A = _trades({t: data[t] if t in data else load_dev(t, "1d", store) for t in NASDAQ100_LIQUID}, cfg, start, end, member_filter=False)
    B = _trades(data, cfg, start, end, member_filter=True)
    res = {"generated": str(pd.Timestamp.now(tz="UTC"))[:16], "setup": cfg["id"], "window": [str(start.date()), str(end.date())],
           "membership": meta, "tickers_ever": len(ever), "tickers_with_prices": len(data), "tickers_without_prices": missing,
           "member_days_with_prices": round(cov_p / cov_m, 3) if cov_m else None,
           "A_today_30": _judge(A), "B_point_in_time": _judge(B),
           "B_members_today": _judge(B[B["symbol"].isin(today)] if len(B) else B),
           "B_removed_since": _judge(B[~B["symbol"].isin(today)] if len(B) else B),
           "caveat": "Development data only (signals before the 1d holdout start); costs: the shares profile. Removed tickers without "
                     "prices (mostly acquired or delisted) are missing, so some survivorship bias remains in B."}
    a, b = res["A_today_30"], res["B_point_in_time"]
    res["lines"] = [
        f"Window {res['window'][0]} to {res['window'][1]} (development). {len(ever)} tickers were members; {len(data)} have Yahoo prices; "
        f"{res['member_days_with_prices']:.0%} of member-months are covered.",
        f"A, today's 30 large members: {a['n']} trades, {a['net_r']:+.3f}R a trade after costs (95% interval {a['ci95'][0]} to {a['ci95'][1]}).",
        f"B, point-in-time members: {b['n']} trades on {b['symbols']} tickers, {b['net_r']:+.3f}R (95% interval {b['ci95'][0]} to {b['ci95'][1]}).",
        f"B split: members today {res['B_members_today'].get('net_r')}R over {res['B_members_today'].get('n')}; removed since "
        f"{res['B_removed_since'].get('net_r')}R over {res['B_removed_since'].get('n')}."]
    OUT.write_text(json.dumps(res, indent=1, default=str))
    from ..edge.papers import write_doc
    write_doc()
    for x in res["lines"]:
        log(x)
    return res

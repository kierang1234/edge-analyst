"""Survivorship check for a stock-group finalist (protocol amendment 1): its fixed pick on point-in-time Nasdaq-100 members.
python research/search/pit_check.py X106 [GROUP]   (GROUP defaults to stocks; e.g. nasdaq100 for X4401)"""
from __future__ import annotations

import json
import sys
from functools import lru_cache
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from quantscreen.book import walkforward as W  # noqa: E402
from quantscreen.book.filters import masks  # noqa: E402
from quantscreen.book.proof import day_ci  # noqa: E402
from quantscreen.bt.engine import run_orders  # noqa: E402
from quantscreen.bt.rules import atr, orders_for  # noqa: E402
from quantscreen.data import n100_history as nh  # noqa: E402

HERE = ROOT / "research" / "search"
PROTO = json.loads((HERE / "protocol.json").read_text())
DEV_END = pd.Timestamp(PROTO["dev_end"], tz="UTC")
ALIAS = {"FB": "META", "PCLN": "BKNG"}


@lru_cache(None)
def mem(day) -> frozenset:
    return nh.members(day) or frozenset()


def main(sid: str, gid: str = "stocks"):
    spec = json.loads(next((ROOT / "setups" / "search").glob(f"{sid}_v*.json")).read_text())
    rnd = json.loads((HERE / f"round{spec['round']}.json").read_text())
    cell = next(c for c in rnd["cells"] if c["id"] == sid and c["group"] == gid)
    pick = cell["current_pick"]["variant"]
    cfg = W.base_cfg(spec)
    g = spec["groups"][gid]
    filt = pick.split("|")[0].split("+") if pick.split("|")[0] != "base" else []
    W._init(DEV_END.isoformat())
    from quantscreen.data.yahoo import YahooBars
    y, store = YahooBars(), W._W["store"]
    tickers = nh.ever_members("2010-01-01", DEV_END.tz_convert(None))
    rows, missing = [], []
    for t in tickers:
        sym = ALIAS.get(t, t)
        try:
            if store.last_ts("yahoo", sym, "1d") is None:
                store.update(sym, "1d", y)
            df = W.load_bars(sym, "1d", "stocks")
        except Exception:
            df = pd.DataFrame()
        if len(df) < 260:
            missing.append(t)
            continue
        df.attrs.update(symbol=sym, group=gid)  # rules that read per-stock data (X4401: earnings dates) need the symbol
        orders = orders_for(df, cfg)
        a = atr(df)
        keep = []
        for od in orders:
            d = df.index[od["i"]].tz_convert(None).normalize()
            if d < pd.Timestamp("2010-01-01") or t not in mem(d.date()):
                continue
            od["atr"] = float(a[od["i"]]) if not np.isnan(a[od["i"]]) else None
            keep.append(od)
        if not keep:
            continue
        if filt:
            mk = masks(df, np.array([o["i"] for o in keep]), filt, W._W["ctx"], False, sym, W._W["ins"])
            ok = np.ones(len(keep), bool)
            for f in filt:
                ok &= mk[f]
            keep = [o for o, k in zip(keep, ok) if k]
        rows += [r for r in run_orders(df, keep, cfg["targets"], t, sid, (g["cost"],)) if pd.Timestamp(r["exit_time"]) < DEV_END]
    tr = pd.DataFrame(rows)
    r = tr[f"net_r_{g['cost']}"].to_numpy(float)
    lo, hi = day_ci(r, pd.to_datetime(tr["signal_time"], utc=True).dt.floor("D").to_numpy(), 0.95)
    out = {"strategy": sid, "group": gid, "variant": pick, "members_ever": len(tickers), "missing_history": missing, "trades": int(len(tr)),
           "symbols": int(tr["symbol"].nunique()), "net_r": round(float(r.mean()), 4), "gross_r": round(float(tr["gross_r"].mean()), 4),
           "ci95": [round(lo, 4), round(hi, 4)], "pass": bool(r.mean() > 0 and lo > 0),
           "by_year": {int(k): round(float(v.mean()), 3) for k, v in pd.Series(r).groupby(pd.to_datetime(tr["signal_time"], utc=True).dt.year.to_numpy())}}
    (HERE / f"pit_{sid}.json").write_text(json.dumps(out, indent=1))
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main(sys.argv[1], *(sys.argv[2:3]))

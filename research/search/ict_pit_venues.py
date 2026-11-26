"""Round 13: the ICT-on-stocks venue cost study (plan: research/search/study_ict_pit_venues.json, committed before any run).
Frozen variants of S43 S25 S26 X702 on point-in-time Nasdaq-100 members, development years only (signal and exit before 2024-01-01).
Writes research/search/round13.json and appends 4 cells to ledger.csv. python research/search/ict_pit_venues.py"""
from __future__ import annotations

import csv
import json
import sys
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from quantscreen.book import walkforward as W  # noqa: E402
from quantscreen.book.proof import day_ci, random_pctl  # noqa: E402
from quantscreen.data import n100_history as nh  # noqa: E402

HERE = ROOT / "research" / "search"
PLAN = json.loads((HERE / "study_ict_pit_venues.json").read_text())
PROTO = json.loads((HERE / "protocol.json").read_text())
DEV_END = pd.Timestamp(PROTO["dev_end"], tz="UTC")
START = pd.Timestamp("2016-01-01", tz="UTC")
ALIAS = {"FB": "META", "PCLN": "BKNG"}
SHARES_PCT = 0.31  # protocol.json "costs": shares round trip


@lru_cache(None)
def mem(day: str) -> frozenset:
    return frozenset(ALIAS.get(t, t) for t in (nh.members(day) or ()))


def spec_for(sid: str) -> dict:
    if sid.startswith("X"):
        s = json.loads(next((ROOT / "setups" / "search").glob(f"{sid}_v*.json")).read_text())
    else:
        s = {b["id"]: b for b in W.load_book()}[sid]
    W.base_cfg(s)  # raises if the rule changed after registration
    return s


def stats(t: pd.DataFrame, col: str, conf: float) -> dict:
    r = t[col].to_numpy(float)
    days = pd.to_datetime(t["signal_time"], utc=True).dt.floor("D").to_numpy()
    lo, hi = day_ci(r, days, 0.95)
    slo, shi = day_ci(r, days, conf)
    return {"mean_r": round(float(r.mean()), 4), "won_pct": round(float((r > 0).mean() * 100), 1),
            "ci95": None if lo is None else [round(lo, 4), round(hi, 4)], "ci_strict": None if slo is None else [round(slo, 4), round(shi, 4)]}


def _job(a):
    spec, gid, sym, variant = a
    try:
        return [r for r in W.simulate((spec, gid, sym)) if r["variant"] == variant]
    except Exception:
        return []


def main(workers: int = 7):
    with (HERE / "ledger.csv").open() as fh:
        n_cells = sum(1 for _ in csv.DictReader(fh)) + len(PLAN["cells"])
    conf = 1 - 0.05 / n_cells
    tickers = sorted({ALIAS.get(t, t) for t in nh.ever_members(START.tz_convert(None), DEV_END.tz_convert(None))})
    W._init(DEV_END.isoformat())
    store = W._W["store"]
    have = [s for s in tickers if store.last_ts("alpaca", s, "15m") is not None]
    # member-days covered by bars (survivorship check)
    bdays = pd.bdate_range(START.tz_convert(None), DEV_END.tz_convert(None) - pd.Timedelta(days=1), freq="W-WED")
    md = [(str(d.date()), s) for d in bdays for s in mem(str(d.date()))]
    cover = round(sum(s in set(have) for _, s in md) / max(1, len(md)) * 100, 1)
    res = {"round": 13, "protocol": PROTO["id"], "plan": PLAN["id"], "dev_end": PROTO["dev_end"], "cells_in_search": n_cells,
           "strict_level": round(conf, 5), "built": str(pd.Timestamp.now(tz="UTC"))[:16],
           "members_ever": len(tickers), "members_with_bars": len(have), "missing": sorted(set(tickers) - set(have)),
           "member_weeks_covered_pct": cover, "cells": []}
    print("members", len(tickers), "with bars", len(have), "member-weeks covered", cover, "%", flush=True)
    rows_out = []
    with ProcessPoolExecutor(workers, initializer=W._init, initargs=(DEV_END.isoformat(),)) as ex:
        for cid, c in PLAN["cells"].items():
            base = spec_for(c["strategy"])
            g0 = base["groups"].get("cfd_proxies") or next(iter(base["groups"].values()))
            grp = dict(g0, markets=have, cost="stock_cfd", provider="alpaca")
            spec = dict(base, groups={"nasdaq_pit": grp})
            rows = [r for o in ex.map(_job, [(spec, "nasdaq_pit", s, c["variant"]) for s in have], chunksize=4) for r in o]
            t = pd.DataFrame(rows)
            if len(t):
                sig = pd.to_datetime(t["signal_time"], utc=True)
                t = t[(sig >= START) & (pd.to_datetime(t["exit_time"], utc=True) < DEV_END)]
                t = t[[sym in mem(str(d.date())) for sym, d in zip(t["symbol"], pd.to_datetime(t["signal_time"], utc=True))]].reset_index(drop=True)
            cell = {"id": cid, "strategy": c["strategy"], "variant": c["variant"], "group": "nasdaq_pit", "trades": int(len(t))}
            if len(t):
                rel = (t["fill"] / t["risk"]).astype(float)
                t["net_shares"] = t["gross_r"] - SHARES_PCT / 100 * rel
                cell.update({"from": str(t["signal_time"].min())[:10], "to": str(t["signal_time"].max())[:10],
                             "stocks": int(t["symbol"].nunique()),
                             "gross": stats(t, "gross_r", conf),
                             "break_even_cost_pct": round(float(t["gross_r"].mean() / rel.mean() * 100), 4),
                             "venues": {"t212_stock_cfd": stats(t, "net_r", conf), "t212_invest_shares": stats(t, "net_shares", conf)}})
                pct = random_pctl(spec, "nasdaq_pit", t, ex)
                cell["random_pctl_t212_stock_cfd"] = pct
                fin = any(len(t) >= 100 and v["ci_strict"] and v["ci_strict"][0] > 0 for v in cell["venues"].values()) and pct is not None and pct > 90
            else:
                fin = False
            cell["finalist"] = bool(fin)
            res["cells"].append(cell)
            rows_out.append({"round": 13, "id": cid, "group": "nasdaq_pit", "trades": cell["trades"],
                             "net_r": cell.get("venues", {}).get("t212_stock_cfd", {}).get("mean_r"), "finalist": bool(fin)})
            print(json.dumps(cell), flush=True)
    (HERE / "round13.json").write_text(json.dumps(res, indent=1, default=str))
    with (HERE / "ledger.csv").open("a", newline="") as fh:
        csv.DictWriter(fh, fieldnames=["round", "id", "group", "trades", "net_r", "finalist"]).writerows(rows_out)
    return res


if __name__ == "__main__":
    main()

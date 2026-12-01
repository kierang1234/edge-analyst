"""One look at the locked years for a search finalist (protocol: holdout_pass). Refuses a second look at the same cell.
python research/search/holdout.py X106 stocks"""
from __future__ import annotations

import json
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from quantscreen.book import walkforward as W  # noqa: E402
from quantscreen.book.proof import day_ci, random_pctl  # noqa: E402

HERE = ROOT / "research" / "search"
PROTO = json.loads((HERE / "protocol.json").read_text())
H0, H1 = (pd.Timestamp(x, tz="UTC") for x in PROTO["holdout"])
LEDGER = HERE / "holdout_used.json"


def main(sid: str, gid: str, exception: bool = False):
    used = json.loads(LEDGER.read_text()) if LEDGER.exists() else []
    if any(u["id"] == sid and u["group"] == gid for u in used):
        raise SystemExit(f"{sid} {gid} has already had its one look at the locked years")
    spec = json.loads(next((ROOT / "setups" / "search").glob(f"{sid}_v*.json")).read_text())
    rnd = json.loads((HERE / f"round{spec['round']}.json").read_text())
    cell = next(c for c in rnd["cells"] if c["id"] == sid and c["group"] == gid)
    named = [a for k, a in PROTO.items() if k.startswith("amendment_") and sid in a.get("change", "") and gid in a.get("change", "")]
    if not cell["finalist"] and not (exception and named):
        raise SystemExit("not a finalist (and not named in a logged exception)")
    pick = cell["current_pick"]["variant"]
    used.append({"id": sid, "group": gid, "variant": pick, "at": str(pd.Timestamp.now(tz="UTC"))[:16], "exception": bool(exception)})
    LEDGER.write_text(json.dumps(used, indent=1))  # logged before the numbers are seen
    g = spec["groups"][gid]
    with ProcessPoolExecutor(8, initializer=W._init, initargs=(H1.isoformat(),)) as ex:
        sim = dict(spec, keep_open=exception)
        rows = [r for out in ex.map(W.simulate, [(sim, gid, s) for s in W.markets(g)], chunksize=4) for r in out]
        t = pd.DataFrame(rows)
        st = pd.to_datetime(t["signal_time"], utc=True)
        t = t[(t["variant"] == pick) & (st >= H0) & (pd.to_datetime(t["exit_time"], utc=True) <= H1)]
        t.to_csv(HERE / f"holdout_{sid}_{gid}_trades.csv.gz", index=False)
        r = t["net_r"].to_numpy(float)
        lo, hi = day_ci(r, pd.to_datetime(t["signal_time"], utc=True).dt.floor("D").to_numpy(), 0.95)
        pct = random_pctl(dict(spec, random_match_holds=spec["base"]["timeframe"] == "1d"), gid, t, ex) if len(t) else None
    out = {"id": sid, "group": gid, "variant": pick, "locked_years": PROTO["holdout"], "trades": int(len(t)), "net_r": round(float(r.mean()), 4),
           "gross_r": round(float(t["gross_r"].mean()), 4), "won_pct": round(float((r > 0).mean() * 100), 1), "ci95": [round(lo, 4), round(hi, 4)],
           "random_pctl_info": pct, "pass": bool(len(t) >= 30 and r.mean() > 0 and lo > 0),
           "by_year": {int(k): round(float(v.mean()), 3) for k, v in pd.Series(r).groupby(pd.to_datetime(t["signal_time"], utc=True).dt.year.to_numpy())}}
    (HERE / f"holdout_{sid}_{gid}.json").write_text(json.dumps(out, indent=1))
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], "--exception" in sys.argv)

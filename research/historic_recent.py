"""One read of the holdout years on markets these setups never saw in those years (pre-registered in research/historic_recent.json).

Run once from the repo root: .venv/bin/python research/historic_recent.py --i-have-the-users-say-so
Writes backtests/historic/recent.json and appends to HISTORIC.md. Logs every holdout use in backtests/holdout.json."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "research"))
sys.path.insert(0, str(ROOT))

import historic_cross_market as hc  # noqa: E402
from quantscreen.altdata.store import AltStore  # noqa: E402
from quantscreen.bt.baselines import percentile, random_entries  # noqa: E402
from quantscreen.bt.events import event_dates, event_trades  # noqa: E402
from quantscreen.bt.run import universe  # noqa: E402
from quantscreen.bt.split import claim_holdout, holdout_start, load_full  # noqa: E402
from quantscreen.bt.validate import trades_for  # noqa: E402
from quantscreen.data.store import BarStore  # noqa: E402

PREREG = ROOT / "research" / "historic_recent.json"
OUT = ROOT / "backtests" / "historic" / "recent.json"
TESTS = 26  # amendment 1
CONF = 1 - 0.05 / TESTS


def ci(t, conf=CONF, reps=20000, seed=11):
    d = pd.to_datetime(t["signal_time"], utc=True).dt.strftime("%Y-%m-%d")
    g = t.groupby(d)["net_r_shares"].agg(["sum", "count"])
    if len(g) < 2:
        return (None, None)
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, len(g), size=(reps, len(g)))
    m = g["sum"].to_numpy()[idx].sum(1) / g["count"].to_numpy()[idx].sum(1)
    a = (1 - conf) / 2
    return float(np.quantile(m, a)), float(np.quantile(m, 1 - a))


def summarise(cfg, t, data, cell, start, reps):
    if len(t):
        t = t[(pd.to_datetime(t["signal_time"], utc=True) >= start) & ~t["exit_reason"].astype(str).str.contains("end_of_data")]
    row = {"cell": cell, "setup": cfg["id"], "timeframe": cfg["timeframe"], "markets": len(data), "trades": int(len(t))}
    if t.empty:
        return {**row, "net_mean": None, "reading": "no trades"}
    r = t["net_r_shares"].to_numpy(float)
    lo95, hi95 = hc.day_blocked_ci(t)
    lo, hi = ci(t)
    span = {s: df[df.index >= start - pd.Timedelta(days=60)] for s, df in data.items()}
    span = {s: df for s, df in span.items() if len(df) > 60}
    rnd = random_entries(span, cfg, t, reps)
    pctl = percentile(r.mean(), rnd.get("net_shares_dist", [])) if rnd.get("reps") else None
    st = pd.to_datetime(t["signal_time"], utc=True)
    reading = ("against" if r.mean() <= 0 else
               "supports" if len(r) >= 100 and lo is not None and lo > 0 and pctl is not None and pctl > 90 else "unclear")
    return {**row, "from": str(st.min().date()), "to": str(st.max().date()), "net_mean": round(float(r.mean()), 4),
            "gross_mean": round(float(t["gross_r"].mean()), 4), "ci95": [round(lo95, 4), round(hi95, 4)],
            "ci_bonferroni": [round(lo, 4), round(hi, 4)], "won_pct": round(float((r > 0).mean() * 100), 1),
            "random_net_mean": rnd.get("net_shares_mean"), "pctl_vs_random": pctl,
            "by_market": {s: [int(len(g)), round(float(g["net_r_shares"].mean()), 4)] for s, g in t.groupby("symbol")}
            if len(data) <= 12 else None, "reading": reading}


def main():
    if "--i-have-the-users-say-so" not in sys.argv:
        raise SystemExit("one-time holdout read: run only with the user's say-so (--i-have-the-users-say-so)")
    if OUT.exists():
        raise SystemExit(f"{OUT.name} exists: this read is done once")
    pr = json.loads(PREREG.read_text())
    assert pr["amendment_1"]["tests"] == TESTS
    cm = json.loads(hc.PREREG.read_text())
    store, alt = BarStore(), AltStore()
    cfgs = {k: hc.cfg_for(k, h) for grp in cm["setups"].values() for k, h in grp.items()}
    for k, cfg in cfgs.items():  # log every use before any holdout bar is read
        claim_holdout(k, cm["setups"]["hourly" if cfg["timeframe"] == "1h" else "events" if k in cm["setups"]["events"] else "daily"][k],
                      cfg["timeframe"], force=True)
    log = lambda *a: print(*a, flush=True)  # noqa: E731
    rows = []
    s1d, s1h = holdout_start("1d", store), holdout_start("1h", store)
    daily, hourly, events = cm["setups"]["daily"], cm["setups"]["hourly"], cm["setups"]["events"]

    def daily_set(names, since=s1d):
        out = {}
        for s in names:
            df = hc.clean(load_full(s, "1d", store))
            if since is not None:
                df = df[df.index >= since - hc.WARM]
            if len(df) > 260:
                out[s] = df
        return out

    def hourly_set(names, since=s1h):
        out = {}
        for s in names:
            df = hc.clean(load_full(s, "1h", store))
            df = df[df["Session"] == "regular"]
            if since is not None:
                df = df[df.index >= since - pd.Timedelta(days=30)]
            if len(df) > 60:
                out[s] = df
        return out

    def price(cell, data, setups, start, reps, repeat=False):
        for k in setups:
            r = summarise(cfgs[k], trades_for(cfgs[k], data, since=start), data, cell, start, reps)
            if repeat:
                r.update(reading="repeat (seen 5 Nov)", counted=False)
            rows.append(r)
            log(cell, k, r["trades"], r["net_mean"], r["reading"])

    def event_cells(cell, data, reps):
        for k in events:
            ev = event_dates(cfgs[k], alt)
            ev = ev[ev["public_date"] >= s1d.tz_convert(None).normalize()]
            rows.append(summarise(cfgs[k], event_trades(cfgs[k], data, ev), data, cell, s1d, reps))
            log(cell, k, rows[-1]["trades"], rows[-1]["net_mean"], rows[-1]["reading"])

    idx = ["SPY", "DIA", "IWM", "^GSPC", "^DJI", "^RUT"]
    price("recent_indices", daily_set(idx), daily, s1d, 200)
    price("recent_hourly", hourly_set(["SPY", "DIA", "IWM"]), hourly, s1h, 200)
    ndq = set(universe("nasdaq100_current"))
    data = daily_set([x for x in universe("us_broad") if x not in ndq])
    log("broad non-Nasdaq stocks with bars:", len(data))
    price("recent_stocks_broad", data, daily, s1d, 20)
    event_cells("recent_stocks_broad", data, 30)
    data = daily_set(list(ndq))
    log("Nasdaq-100 stocks with bars:", len(data))
    price("recent_nasdaq_stocks", data, daily, s1d, 20, repeat=True)
    event_cells("recent_nasdaq_stocks", data, 30)
    com = universe("commodities")
    data = daily_set(com, since=None)
    log("commodities with daily bars:", len(data))
    first = min(df.index[0] for df in data.values())
    price("commodities_daily", data, daily, first, 100)
    data = hourly_set(com, since=None)
    log("commodities with hourly bars:", len(data))
    price("commodities_hourly", data, hourly, min(df.index[0] for df in data.values()), 100)

    last = str(max(df.index.max() for df in data.values()).date())
    OUT.write_text(json.dumps({"prereg": str(PREREG.relative_to(ROOT)), "run_at": str(pd.Timestamp.now(tz="UTC"))[:16],
                               "data_through": last, "tests": TESTS, "bonferroni_conf": CONF, "rows": rows}, indent=1, default=str))
    md = ["", "# Recent years (holdout read once, 22 Nov 2026)", "",
          f"Pre-registered in `{PREREG.relative_to(ROOT)}`. Markets these setups were never run on in these years; data to {last}. "
          f"A pass needs 100+ trades, the {CONF:.2%} day-blocked interval (Bonferroni for {TESTS} tests) above 0 and better than 90% of "
          "random entries. Evidence only: nothing switches on trade calls by itself.", "",
          "| Cell | Setup | Trades | Dates | Net a trade | 95% interval | Strict interval | Won | Percentile vs random | Reading |",
          "|---|---|---|---|---|---|---|---|---|---|"]
    for r in rows:
        a, b = r.get("ci95"), r.get("ci_bonferroni")
        md.append(f"| {r['cell']} | {r['setup']} | {r['trades']} | {r.get('from', '–')} to {r.get('to', '–')} | {hc._f(r.get('net_mean'))} | "
                  f"{'–' if not a else f'{a[0]:+.3f} to {a[1]:+.3f}'} | {'–' if not b else f'{b[0]:+.3f} to {b[1]:+.3f}'} | "
                  f"{'–' if r.get('won_pct') is None else str(r['won_pct']) + '%'} | "
                  f"{'–' if r.get('pctl_vs_random') is None else round(r['pctl_vs_random'], 1)} | **{r['reading']}** |")
    with open(hc.MD, "a") as f:
        f.write("\n".join(md) + "\n")
    log("wrote", OUT.relative_to(ROOT))


if __name__ == "__main__":
    main()

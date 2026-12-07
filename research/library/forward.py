"""python -m research.library.forward [--workers 4] [--only A,K]

Live virtual test of the strategy library (user's call, 7 Dec 2026: keep every strategy in the playbook, keep testing them live, and
try adjusted versions until something makes positive R). Pre-registration: research/library/forward.json (written 7 Dec 2026, before
any of its data); adjusted versions: research/library/adjust/r<k>.json, each with its own start.

- Every strategy x market group x variant (menu AND ablation variants) of research/library/strategies.py, plus every adjusted version,
  is simulated on the newest completed bars with the backtest's own simulator and costs.
- Only CLOSED trades whose signal bar opens on or after the test's start count. Earlier bars are warm-up only.
- A counted trade is frozen as first counted (backtests/research/library_forward_trades.csv.gz; never edited): the data can be revised
  later, the record can't. A new trade overlapping a frozen one (same test, market, variant) isn't counted.
- Status (fixed): under 30 trades TESTING; from the 30th, average below 0R = DROPPED (sticky); at 100 trades AND 20 signal days judged
  once: KEPT if the day-blocked interval at 1 - 0.05/N (N = every test) is above 0 and the average at 1.5x costs is positive, else
  DROPPED. KEPT is a candidate for the user, never a trade call by itself; approval stays the user's (config/strategies.yaml).
Writes backtests/research/library_forward.json (+ the frozen trades, + state). Paper only: nothing here places an order."""
from __future__ import annotations

import argparse
import hashlib
import json
import time
import traceback
import warnings
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd

warnings.filterwarnings("ignore")

from research.harness import data as D  # noqa: E402
from research.harness import protocol as P  # noqa: E402
from research.library import adjust as A  # noqa: E402
from research.library import run as RUN  # noqa: E402
from research.library import strategies as S  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).parent
PREREG = HERE / "forward.json"
OUT = ROOT / "backtests" / "research" / "library_forward.json"
FROZEN = ROOT / "backtests" / "research" / "library_forward_trades.csv.gz"
STATE = ROOT / "backtests" / "research" / "library_forward_state.json"
SERIES = ROOT / "data" / "lib_cache" / "series.json"
CODE = ["research/library/strategies.py", "research/library/common.py", "research/library/run.py", "research/library/adjust.py",
        "research/harness/sim.py"]
COLS = ["test", "base", "group", "variant", "key", "symbol", "side", "signal_time", "fill_time", "exit_time", "fill", "stop", "risk",
        "gross_r", "net_r", "net_r_p", "net_r_inv", "exit_reason", "nights", "counted_utc"]
MIN_JUDGE, MIN_DROP, MIN_DAYS = 100, 30, 20


def code_hash() -> dict:
    return {p: hashlib.sha256((ROOT / p).read_bytes()).hexdigest()[:16] for p in CODE}


def tests() -> list:
    """[(cell, start, kind)]: the 27 base cells (all variants) from the pre-registration's start, then every adjusted version."""
    pre = json.loads(PREREG.read_text())
    reg = S.registry()
    out = [(i, None, pre["start"], "base") for i in range(len(reg))]
    for r in A.rounds():
        for k, item in enumerate(r["items"]):
            out.append((None, (r["file"], k), r["start"], "adjusted"))
    return out


def _cell(spec):
    idx, adj, _, _ = spec
    reg = S.registry()
    if adj is None:
        return reg[idx]
    rnd = next(r for r in A.rounds() if r["file"] == adj[0])
    return A.cell_for(dict(rnd["items"][adj[1]], round=rnd["file"]), reg)


def job(spec) -> dict:
    cell = _cell(spec)
    start = pd.Timestamp(spec[2], tz="UTC")
    gname, keys = next(iter(cell["groups"].items()))
    used = set()
    st = D.store()
    orig = type(st).load

    def load(self, symbol, tf, provider, *a, **k):
        used.add((symbol, tf, provider))
        return orig(self, symbol, tf, provider, *a, **k)
    type(st).load = load
    t0 = time.time()
    try:
        t, ohlc = RUN.simulate(dict(cell, end="2100-01-01"), keys)
        last = max((f.index[-1] for f in ohlc.values() if len(f)), default=None)
    except Exception:  # noqa: BLE001
        return {"test": cell["id"], "group": gname, "error": traceback.format_exc()[-500:], "used": sorted(used)}
    finally:
        type(st).load = orig
    if not t.empty:
        t = t[(t["signal_time"] >= start) & ~t["exit_reason"].astype(str).str.contains("end_of_data")].copy()
        t["test"], t["base"], t["group"] = cell["id"], cell.get("adjusted", {}).get("base", cell["id"]), gname
    n_var = len(cell["menu"]) + (0 if cell.get("adjusted") else len(RUN.variants(cell)[1]))
    return {"test": cell["id"], "group": gname, "trades": t, "variants": n_var, "last_bar": None if last is None else str(last),
            "seconds": round(time.time() - t0, 1), "used": sorted(used), "start": spec[2], "kind": spec[3],
            "adjusted": cell.get("adjusted"), "name": cell["name"]}


def freeze(new: pd.DataFrame) -> pd.DataFrame:
    old = pd.read_csv(FROZEN, parse_dates=["signal_time", "fill_time", "exit_time"]) if FROZEN.exists() else pd.DataFrame(columns=COLS)
    for c in ("signal_time", "fill_time", "exit_time"):
        old[c] = pd.to_datetime(old[c], utc=True)
    if new.empty:
        return old
    new = new.copy()
    new["counted_utc"] = pd.Timestamp.now(tz="UTC").floor("s")
    add = []
    key = ["test", "group", "variant", "symbol"]
    have = {k: g for k, g in old.groupby(key)} if len(old) else {}
    for k, g in new.groupby(key):
        prev = have.get(k)
        for _, r in g.sort_values("signal_time").iterrows():
            if prev is not None and len(prev):
                if (prev["signal_time"] == r["signal_time"]).any():
                    continue  # already counted: keep the first version
                if ((prev["fill_time"] <= r["exit_time"]) & (prev["exit_time"] >= r["fill_time"])).any():
                    continue  # overlaps a counted trade
            add.append(r)
            prev = pd.concat([prev, r.to_frame().T]) if prev is not None else r.to_frame().T
    if add:
        out = pd.concat([old, pd.DataFrame(add).reindex(columns=COLS)], ignore_index=True)
        out.to_csv(FROZEN, index=False)
        return out
    return old


def score(fr: pd.DataFrame, n_tests: int, state: dict) -> list:
    z = P.norm.ppf(1 - 0.05 / max(n_tests, 2))
    rows = []
    for (test, group, var), g in fr.groupby(["test", "group", "variant"]):
        r = g["net_r"].to_numpy(float)
        days = pd.to_datetime(g["signal_time"], utc=True).dt.tz_convert("America/New_York").dt.date.to_numpy()
        n, nd = len(r), len(set(days))
        avg = float(r.mean())
        se = RUN.boot_se(r, days, 2000, 20261207)
        sid = f"{test}|{group}|{var}"
        prev = state.get(sid)
        if prev in ("DROPPED", "KEPT"):
            status = prev
        elif n >= MIN_JUDGE and nd >= MIN_DAYS:
            lo = None if se is None else avg - z * se
            status = "KEPT" if lo is not None and lo > 0 and float(g["net_r_p"].mean()) > 0 else "DROPPED"
        elif n >= MIN_DROP and avg < 0:
            status = "DROPPED"
        else:
            status = "TESTING"
        if status in ("DROPPED", "KEPT"):
            state[sid] = status
        rows.append({"test": test, "base": g["base"].iloc[0], "group": group, "variant": var, "trades": n, "signal_days": nd,
                     "won_pct": round(100 * float((r > 0).mean()), 1), "avg_r": round(avg, 4), "total_r": round(float(r.sum()), 2),
                     "avg_r_gross": round(float(g["gross_r"].mean()), 4),
                     "invest_longs": (lambda v: None if v.notna().sum() == 0 else
                                      {"trades": int(v.notna().sum()), "avg_r": round(float(v.mean()), 4)})(
                         pd.to_numeric(g.get("net_r_inv", pd.Series(dtype=float)), errors="coerce")), "avg_r_pessimistic": round(float(g["net_r_p"].mean()), 4),
                     "ci95": None if se is None else [round(avg - 1.96 * se, 3), round(avg + 1.96 * se, 3)],
                     "from": str(g["signal_time"].min())[:10], "to": str(g["exit_time"].max())[:10], "status": status,
                     "label": ("too few to judge" if n < MIN_DROP else "progress, not evidence" if status == "TESTING" else status)})
    return sorted(rows, key=lambda x: -x["avg_r"])


def picks() -> dict:
    """Each backtest cell's walk-forward pick for its latest fold (the variant it would trade now), from the latest results run."""
    runs = sorted(p for p in (HERE / "results").glob("*") if (p / "results.json").exists() and not p.name.endswith("_TEST"))
    if not runs:
        return {}
    res = json.loads((runs[-1] / "results.json").read_text())["results"]
    out = {}
    for x in res:
        p = [q for q in x.get("picks", []) if q.get("variant")]
        out[f"{x['id']}|{x['group']}"] = {"variant": p[-1]["variant"] if p else None, "status": x.get("status"),
                                         "record": x.get("record"), "run": runs[-1].name}
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--only")
    ap.add_argument("--refresh", action="store_true", help="first bring the bars the tests used last time up to date")
    ap.add_argument("--live", action="store_true", help="only the live setups of qualifying tests (library_live.json)")
    ap.add_argument("--start", help="smoke test only (needs --only): count from this date instead; nothing is written")
    a = ap.parse_args()
    if a.live:
        live()
        return
    if a.start and not a.only:
        raise SystemExit("--start is for smoke tests with --only")
    pre = json.loads(PREREG.read_text())
    if a.refresh and SERIES.exists():
        syms = {x[0] for x in json.loads(SERIES.read_text())}
        print(f"refreshed {refresh(syms)} bars for {len(syms)} symbols", flush=True)
    specs = tests()
    if a.start:
        specs = [(i, adj, a.start, kind) for i, adj, _, kind in specs]
    if a.only:
        want = set(a.only.split(","))
        specs = [s for s in specs if _cell(s)["id"] in want or _cell(s).get("adjusted", {}).get("base") in want]
    t0 = time.time()
    res, used, frames = [], set(), []
    with ProcessPoolExecutor(a.workers) as ex:
        for r in ex.map(job, specs):
            used |= {tuple(u) for u in r.get("used", [])}
            if r.get("error"):
                print(f"{r['test']} {r['group']}: ERROR {r['error'][-200:]}", flush=True)
            else:
                print(f"{r['test']:8} {r['group'][:40]:40} {len(r['trades']):4} new closed trades  ({r['seconds']}s)", flush=True)
                if len(r["trades"]):
                    frames.append(r["trades"])
            res.append({k: v for k, v in r.items() if k not in ("trades", "used")})
    SERIES.parent.mkdir(parents=True, exist_ok=True)
    old = set(tuple(x) for x in json.loads(SERIES.read_text())) if SERIES.exists() else set()
    SERIES.write_text(json.dumps(sorted(old | used)))
    if a.only:
        new = pd.concat(frames, ignore_index=True) if frames else pd.DataFrame(columns=COLS)
        if len(new):
            print(new.groupby(["test", "variant"])["net_r"].agg(["size", "mean"]).round(3).to_string())
        print("--only run: nothing frozen or written")
        return
    new = pd.concat(frames, ignore_index=True) if frames else pd.DataFrame(columns=COLS)
    fr = freeze(new)
    state = json.loads(STATE.read_text()) if STATE.exists() else {}
    n_tests = sum(x.get("variants", 0) for x in res)
    rows = score(fr, n_tests, state) if len(fr) else []
    STATE.write_text(json.dumps(state, indent=1, sort_keys=True))
    counts = {k: sum(1 for x in rows if x["status"] == k) for k in ("TESTING", "DROPPED", "KEPT")}
    out = {"built_utc": int(time.time()), "built": time.strftime("%Y-%m-%d %H:%M"), "prereg": "research/library/forward.json",
           "start": pre["start"], "code_hash_now": code_hash(), "code_hash_registered": pre.get("code_hash"),
           "code_changed": code_hash() != pre.get("code_hash"), "n_tests": n_tests, "trades": int(len(fr)), "counts": counts,
           "rules": pre["rules"], "rows": rows, "picks": picks(),
           "cells": [{k: x.get(k) for k in ("test", "name", "group", "kind", "start", "variants", "last_bar", "error", "adjusted")}
                     for x in res],
           "rounds": [{"file": r["file"], "written": r["written"], "start": r["start"], "versions": len(r["items"]), "why": r.get("why")}
                      for r in A.rounds()],
           "note": "Live virtual test, paper only. Under 30 trades is too few to judge; under 100 it's progress, not evidence. KEPT is a "
                   "candidate for you to approve, never a trade call by itself.", "took_s": round(time.time() - t0)}
    OUT.write_text(json.dumps(out, indent=1, default=str))
    live()
    print(f"{len(fr)} counted trades over {n_tests} tests; {counts}; {OUT}")



# ---------------------------------------------------------------- live setups of the tests that qualify (user's call, 7 Dec 2026:
# "if it's promising just deliver it in the notifications or the scan"). Qualifies = the backtest status is PROMISING / MEETS THE
# CRITERIA (its current walk-forward pick), or the live virtual record has 30+ trades, its 95% range above 0 and isn't DROPPED.
# Always labelled not proven, paper only. `python -m research.library.forward --live` (Mac launchd, every 15 minutes in US hours).
LIVE = ROOT / "backtests" / "research" / "library_live.json"
BAR_MIN = {"5m": 5, "15m": 15, "1h": 60, "4h": 240, "1d": 1440}


def qualifying(fwd: dict | None = None) -> list:
    """[{test, group, variant, why, record, record_kind}] from the latest backtest picks and the live virtual record."""
    fwd = fwd if fwd is not None else (json.loads(OUT.read_text()) if OUT.exists() else {})
    out = []
    for k, p in (fwd.get("picks") or picks()).items():
        if p.get("status") in ("PROMISING", "MEETS THE CRITERIA") and p.get("variant"):
            t, g = k.split("|", 1)
            out.append({"test": t, "group": g, "variant": p["variant"], "record": p.get("record"), "record_kind": "out-of-sample walk-forward",
                        "why": f"backtest status {p['status']}"})
    for r in fwd.get("rows") or []:
        ci = r.get("ci95") or [None]
        if r["trades"] >= MIN_DROP and r["status"] != "DROPPED" and ci[0] is not None and ci[0] > 0:
            out.append({"test": r["test"], "group": r["group"], "variant": r["variant"], "record": r, "record_kind": "live virtual (forward)",
                        "why": f"live virtual record {r['trades']} trades, {r['avg_r']:+.3f}R, 95% range above 0"})
    seen, uniq = set(), []
    for q in out:
        if (q["test"], q["group"], q["variant"]) not in seen:
            seen.add((q["test"], q["group"], q["variant"]))
            uniq.append(q)
    return uniq


def _spec_for(test: str, group: str):
    for s in tests():
        c = _cell(s)
        if c["id"] == test and group in c["groups"]:
            return s, c
    return None, None


def refresh(symbols: set, log=print) -> int:
    """Newest bars for these symbols on the series the store already holds (Alpaca SIP intraday, Yahoo daily). Keys from .env, never printed."""
    import sqlite3
    from quantscreen.data.alpaca import AlpacaBars
    from quantscreen.data.store import BarStore
    from quantscreen.data.yahoo import YahooBars
    con = sqlite3.connect(ROOT / "data" / "bars.db")
    have = con.execute("select distinct provider, symbol, tf from bars where (provider='alpaca' and tf in ('5m','15m','1h')) "
                       "or (provider='yahoo' and tf='1d')").fetchall()
    st, n = BarStore(), 0
    src = {"alpaca": AlpacaBars(feed="sip"), "yahoo": YahooBars()}
    for prov, sym, tf in have:
        if sym in symbols:
            try:
                n += st.update(sym, tf, src[prov]) or 0
            except Exception as e:  # noqa: BLE001
                log(f"refresh {prov} {sym} {tf}: {type(e).__name__}")
    return n


def live_signals(q: dict) -> list:
    """Setups on the LAST completed bar of each market (entry at the next bar's open), as cards for the setup list."""
    spec, cell = _spec_for(q["test"], q["group"])
    if cell is None:
        return []
    menu, extra = RUN.variants(cell) if not cell.get("adjusted") else (cell["menu"], [])
    v = next((x for x in menu + extra if RUN.vid(x) == q["variant"]), None)
    if v is None:
        return []
    out = []
    now = pd.Timestamp.now(tz="UTC")
    for key in cell["groups"][q["group"]]:
        try:
            fr, od = cell["fn"](key, v)
        except Exception:  # noqa: BLE001
            continue
        frames = fr if isinstance(fr, dict) else {RUN._sym_of(cell, key): fr}
        for sym, f in frames.items():
            o_list = od.get(sym, []) if isinstance(od, dict) else od
            if f is None or f.empty or not o_list:
                continue
            last = len(f) - 1
            width = int(f.attrs.get("bar_min") or np.median(np.diff(f.index.asi8[-50:])) / 6e10)
            if now - (f.index[-1] + pd.Timedelta(minutes=min(width, 1440))) > pd.Timedelta(minutes=max(2 * width, 45) if width < 1440 else 60 * 30):
                continue  # the last bar is old: nothing live here
            for o in o_list:
                if o["i"] != last:
                    continue
                ref = float(o["entry"]) if o.get("type") == "limit" and o.get("entry") is not None else float(f["Close"].iloc[last])
                stop = float(o["stop"]) if o.get("stop") is not None else None
                if stop is None or (ref - stop) * o["side"] <= 0:
                    continue
                risk = abs(ref - stop)
                tg = list(o.get("targets") or [])
                t1 = ref + o["side"] * tg[0][0] * risk if tg else o.get("target_px")
                t2 = ref + o["side"] * tg[1][0] * risk if len(tg) > 1 else None
                out.append({"test": q["test"], "base": cell.get("adjusted", {}).get("base", cell["id"]), "name": cell["name"],
                            "group": q["group"], "variant": q["variant"], "market": sym, "side": "LONG" if o["side"] > 0 else "SHORT",
                            "timeframe": f"{width}m" if width < 1440 else "1d", "signal_bar_utc": str(f.index[last]),
                            "entry": round(ref, 4), "order": "limit" if o.get("type") == "limit" else "market (next bar's open)",
                            "stop": round(stop, 4), "t1": None if t1 is None else round(float(t1), 4),
                            "t2": None if t2 is None else round(float(t2), 4), "r_t1": tg[0][0] if tg else None,
                            "r_t2": tg[1][0] if len(tg) > 1 else None, "record": q["record"], "record_kind": q["record_kind"],
                            "why": q["why"], "bars": [{"t": int(ts.timestamp()), "o": float(r.Open), "h": float(r.High), "l": float(r.Low),
                                                       "c": float(r.Close)} for ts, r in f.tail(120).iterrows()]})
    return out


def live(log=print) -> dict:
    qs = qualifying()
    out = {"built_utc": int(time.time()), "built": time.strftime("%Y-%m-%d %H:%M"), "qualifying": qs, "setups": [],
           "note": "Strategy-library setups from tests that qualify (backtest PROMISING, or a live virtual record with 30+ trades and its "
                   "95% range above 0). Not proven, paper only. Alpaca SIP bars are about 15 minutes delayed on the free plan."}
    if qs:
        syms = set()
        for q in qs:
            _, c = _spec_for(q["test"], q["group"])
            for k in (c or {}).get("groups", {}).get(q["group"], []):
                syms |= set(k) if isinstance(k, tuple) else {k}
        log(f"refreshed {refresh(syms | {'QQQ', 'SPY', '^VIX'}, log)} bars for {len(syms)} markets")
        for q in qs:
            out["setups"] += live_signals(q)
    LIVE.write_text(json.dumps(out, indent=1, default=str))
    log(f"{len(qs)} qualifying tests, {len(out['setups'])} live setups -> {LIVE}")
    return out


if __name__ == "__main__":
    main()

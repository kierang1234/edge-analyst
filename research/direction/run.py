"""Runs direction_v1 exactly as registered (prereg.json). `python -m research.direction.run`: development, then the one locked look.
Refuses a second run."""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

from quantscreen import outlook as O
from research.harness import data as D

HERE = Path(__file__).parent
PRE = json.loads((HERE / "prereg.json").read_text())
LOCK, END = pd.Timestamp("2024-01-01"), pd.Timestamp("2026-12-24")
rng = np.random.default_rng(20261224)


def panel(symbols: list) -> pd.DataFrame:
    parts = []
    for s in symbols:
        d = D.daily(s)
        if len(d) < 400:
            continue
        c = d["Close"].copy()
        c.index = pd.to_datetime(c.index).tz_localize(None).normalize()
        c = c[c.index < END]
        f = O.features(c)
        lc, dates = np.log(c.to_numpy(float)), c.index.to_numpy()
        for name, h in O.HORIZONS.items():
            fwd, end = np.full(len(c), np.nan), np.full(len(c), np.datetime64("NaT"), "datetime64[ns]")
            fwd[:-h], end[:-h] = lc[h:] - lc[:-h], dates[h:]
            f[f"r{h}"], f[f"e{h}"] = fwd, end
        f["market"] = s
        parts.append(f[np.isfinite(f[O.FEATURES + ["s", "s_base"]].to_numpy(float)).all(1)])
    return pd.concat(parts).rename_axis("date").reset_index()


def pin(y, q, a):
    return np.maximum(a * (y - q), (a - 1) * (y - q))


def walk(p: pd.DataFrame, h: int, years) -> pd.DataFrame:
    out = []
    p = p[p[f"r{h}"].notna()]
    for y in years:
        t0 = pd.Timestamp(f"{y}-01-01")
        tr, te = p[p[f"e{h}"] < t0], p[(p["date"] >= t0) & (p["date"] < t0 + pd.DateOffset(years=1))]
        if t0 < LOCK:
            te = te[te[f"e{h}"] < LOCK]
        if len(tr) < 1000 or te.empty:
            continue
        r = tr[f"r{h}"].to_numpy()
        m = O.fit(tr[O.FEATURES].to_numpy(float), (r > 0).astype(float))
        x = pd.DataFrame({"date": te["date"], "up": (te[f"r{h}"] > 0).astype(float), "p": O.predict(m, te[O.FEATURES].to_numpy(float)), "base": m["base"]})
        ret = te[f"r{h}"].to_numpy()
        for tag, col in (("m", "s"), ("b", "s_base")):
            q = np.percentile(r / (tr[col].to_numpy() * np.sqrt(h)), [10, 90])
            k = te[col].to_numpy() * np.sqrt(h)
            x[f"in_{tag}"] = (ret >= q[0] * k) & (ret <= q[1] * k)
            x[f"pin_{tag}"] = pin(ret, q[0] * k, .1) + pin(ret, q[1] * k, .9)
        out.append(x)
    return pd.concat(out)


def skill(x: pd.DataFrame, alpha: float) -> dict:
    g = pd.DataFrame({"q": x["date"].dt.to_period("Q"), "m": (x["p"] - x["up"]) ** 2, "b": (x["base"] - x["up"]) ** 2}).groupby("q").sum().to_numpy()
    i = rng.integers(0, len(g), (2000, len(g)))
    d = g[i].sum(1)
    lo, hi = np.percentile(1 - d[:, 0] / d[:, 1], [50 * alpha, 100 - 50 * alpha])
    return {"skill_pct": round(100 * (1 - g[:, 0].sum() / g[:, 1].sum()), 3), "interval_pct": [round(100 * lo, 3), round(100 * hi, 3)], "confidence": round(1 - alpha, 5),
            "forecasts": len(x), "quarters": len(g), "dates": [str(x["date"].min().date()), str(x["date"].max().date())],
            "hit_pct": round(100 * float(((x["p"] > .5) == (x["up"] > 0)).mean()), 2), "always_up_pct": round(100 * float(x["up"].mean()), 2),
            "calibration": [{"forecast_pct": round(100 * float(c["p"].mean()), 1), "rose_pct": round(100 * float(c["up"].mean()), 1), "n": len(c)}
                            for _, c in x.groupby(pd.qcut(x["p"], 5, duplicates="drop"), observed=True)]}


def rng_stats(x: pd.DataFrame) -> dict:
    cov = 100 * float(x["in_m"].mean())
    a, b = float(x["pin_m"].mean()), float(x["pin_b"].mean())
    return {"coverage_pct": round(cov, 1), "baseline_coverage_pct": round(100 * float(x["in_b"].mean()), 1), "pinball_vs_baseline_pct": round(100 * (a / b - 1), 2),
            "ok": bool(75 <= cov <= 85 and a < b)}


def main():
    if O.RESULT.exists():
        raise SystemExit("direction_v1 has already been run: one run only (prereg.json).")
    cells = {}
    for g, syms in PRE["groups"].items():
        syms = D.stocks() if g == "stocks" else syms
        p = panel(syms)
        for name, h in O.HORIZONS.items():
            dev = walk(p, h, range(2005, 2024))
            lock = walk(p, h, range(2024, 2027))
            d = skill(dev, .05 / 12)
            passed = d["skill_pct"] > 0 and d["interval_pct"][0] > 0
            direction = {"development": d, "locked": None, "verdict": "DOES NOT BEAT THE BASE RATE"}
            if passed:  # the one locked look, only for a cell that passed development
                k = direction["locked"] = skill(lock, .05)
                direction["verdict"] = "BEATS THE BASE RATE" if k["skill_pct"] > 0 and k["interval_pct"][0] > 0 else "FAILED ON THE LOCKED YEARS"
            ra, rb = rng_stats(dev), rng_stats(lock)
            t = p[p[f"r{h}"].notna()]
            r = t[f"r{h}"].to_numpy()
            cells[f"{g}|{name}"] = {"group": g, "horizon": name, "sessions": h, "markets": int(p["market"].nunique()), "direction": direction,
                                    "range": {"development": ra, "locked": rb, "verdict": "HOLDS" if ra["ok"] and rb["ok"] else "DOES NOT HOLD"},
                                    "model": O.fit(t[O.FEATURES].to_numpy(float), (r > 0).astype(float)),
                                    "range_q": np.percentile(r / (t["s"].to_numpy() * np.sqrt(h)), [10, 90]).tolist()}
            print(g, name, direction["verdict"], d["skill_pct"], d["interval_pct"], "hit", d["hit_pct"], "up", d["always_up_pct"],
                  "| locked", direction["locked"] and (direction["locked"]["skill_pct"], direction["locked"]["interval_pct"]), "| range", ra, rb, flush=True)
    O.RESULT.write_text(json.dumps({"id": PRE["id"], "built": str(pd.Timestamp.now(tz="UTC"))[:16], "prereg": "research/direction/prereg.json", "cells": cells}, indent=1))


if __name__ == "__main__":
    main()

"""Root cause of the engine's losses on the CFD markets (user's request, 1 Dec 2026: "find the root cause through backtesting").

Diagnosis only: the SAME 6925 filled trades of replay 20261201-2159 (live engine, cfd_proxies SPY QQQ DIA IWM GLD SLV USO UNG,
15m regular-session bars, 2016-03 to 2026-11) are taken apart. Nothing here is a strategy or a trade call; any idea it suggests must be
written as a new pre-registered setup (research/search protocol) and judged on fresh data.

Questions, each answered by re-simulating the same entries on the same bars (completed bars, stop first on a bar touching both, gap
fills at the open, flat at the session's last bar, cost = the trade's own cost in price):
 1 Direction: after the fill, does price move the trade's way? Signed move at +1/+2/+4/+8/+16 bars and the session close, in R and ATR,
   against random entries (same market, same time of day on a random other session, same side, same risk in ATR).
 2 Chasing: how far price had already moved the trade's way between the signal bar's close and the fill.
 3 Exits: the same entries with every stop (0.5-3x the engine's) x target (0.5-3R, or hold to the close); also the opposite side.
 4 Where: by setup, side, trend alignment, hour, market, year.

    .venv/bin/python -m research.rootcause   -> research/results/2026-12-01-rootcause/ROOTCAUSE.md, backtests/research/rootcause.json
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RUN = "20261201-2159"
OUT_MD = ROOT / "research" / "results" / "2026-12-01-rootcause" / "ROOTCAUSE.md"
OUT_JSON = ROOT / "backtests" / "research" / "rootcause.json"
HORIZONS = [1, 2, 4, 8, 16]
STOPS = [0.5, 1.0, 1.5, 2.0, 3.0]
TARGETS = [0.5, 1.0, 1.5, 2.0, 3.0, None]  # None = hold to the session close
SEED = 7


def _bars(symbol: str) -> pd.DataFrame:
    from quantscreen.edge.data import load
    df = load(symbol, derive_1h=False)["15m"].sort_index()
    ny = df.index.tz_convert("America/New_York")
    df = df.assign(day=ny.date, minute=ny.hour * 60 + ny.minute)
    df = df[(df["minute"] >= 570) & (df["minute"] < 960)]  # regular session 09:30-16:00
    h, l, c = (df[x].to_numpy(float) for x in ("High", "Low", "Close"))
    pc = np.r_[np.nan, c[:-1]]
    tr = np.nanmax(np.c_[h - l, np.abs(h - pc), np.abs(l - pc)], axis=1)
    return df.assign(atr=pd.Series(tr, index=df.index).rolling(14).mean().shift(1))  # ATR known before the bar


class Market:
    def __init__(self, df: pd.DataFrame):
        self.df = df
        self.idx = df.index
        self.o, self.h, self.l, self.c, self.atr = (df[x].to_numpy(float) for x in ("Open", "High", "Low", "Close", "atr"))
        day = df["day"].to_numpy()
        self.day = day
        change = np.r_[day[1:] != day[:-1], True]
        last = np.flatnonzero(change)
        self.end = np.repeat(last, np.diff(np.r_[-1, last]))  # last bar index of each bar's session
        self.minute = df["minute"].to_numpy()
        self.by_slot = {}
        for i, (d, m) in enumerate(zip(day, self.minute)):
            self.by_slot.setdefault(m, []).append(i)

    def at(self, ts) -> int | None:
        i = self.idx.searchsorted(pd.Timestamp(ts))
        return int(i) if i < len(self.idx) and self.idx[i] == pd.Timestamp(ts) else None


def _path(m: Market, i: int, s: int, px: float, risk: float):
    e = m.end[i]
    up = (s * (m.h[i:e + 1] - px) if s > 0 else s * (m.l[i:e + 1] - px)) / risk     # best excursion each bar, in R
    dn = (-s * (m.l[i:e + 1] - px) if s > 0 else -s * (m.h[i:e + 1] - px)) / risk   # worst excursion each bar, in R
    op = s * (m.o[i:e + 1] - px) / risk
    return up, dn, op, s * (m.c[e] - px) / risk


def _exit(up, dn, op, close_r, stop: float, tgt: float | None) -> float:
    """R in units of the NEW risk (stop x engine risk). Stop first on a bar touching both; a bar opening past the stop fills at its open."""
    hit_s = np.flatnonzero(dn >= stop)
    hit_t = np.flatnonzero(up >= tgt * stop) if tgt is not None else np.array([], int)
    ks = hit_s[0] if len(hit_s) else 10 ** 9
    kt = hit_t[0] if len(hit_t) else 10 ** 9
    if ks == 10 ** 9 and kt == 10 ** 9:
        return close_r / stop
    if ks <= kt:
        return min(-1.0, op[ks] / stop) if ks > 0 and op[ks] < -stop else -1.0
    return max(tgt, op[kt] / stop) if kt > 0 and op[kt] > tgt * stop else tgt


def _sim(rows: list, label: str) -> dict:
    """rows: (market, i, side, px, risk, cost_px). Returns gross direction table and the exit grid (net of cost)."""
    fwd = {h: [] for h in HORIZONS + ["close"]}
    fwd_atr = {h: [] for h in HORIZONS + ["close"]}
    grid = {(st, tg): [] for st in STOPS for tg in TARGETS}
    flip = {(st, tg): [] for st in STOPS for tg in TARGETS}
    mfe1 = []
    for m, i, s, px, risk, cost in rows:
        e = m.end[i]
        a = m.atr[i] if np.isfinite(m.atr[i]) and m.atr[i] > 0 else np.nan
        for h in HORIZONS:
            j = i + h - 1
            v = s * (m.c[j] - px) if j <= e else s * (m.c[e] - px)
            fwd[h].append(v / risk)
            fwd_atr[h].append(v / a)
        fwd["close"].append(s * (m.c[e] - px) / risk)
        fwd_atr["close"].append(s * (m.c[e] - px) / a)
        for side, store in ((s, grid), (-s, flip)):
            up, dn, op, cr = _path(m, i, side, px, risk)
            for st in STOPS:
                for tg in TARGETS:
                    store[(st, tg)].append(_exit(up, dn, op, cr, st, tg) - cost / (st * risk))
        up, dn, _, _ = _path(m, i, s, px, risk)
        k = np.flatnonzero(dn >= 1.0)
        mfe1.append(float(up[: (k[0] + 1) if len(k) else len(up)].max()))
    def stat(x):
        x = np.asarray(x, float)
        x = x[np.isfinite(x)]
        se = x.std(ddof=1) / np.sqrt(len(x)) if len(x) > 1 else np.nan
        return {"n": int(len(x)), "mean": round(float(x.mean()), 4), "t": round(float(x.mean() / se), 2) if se else None}
    mf = np.asarray(mfe1)
    return {"label": label, "n": len(rows),
            "direction_R": {str(h): stat(v) for h, v in fwd.items()},
            "direction_ATR": {str(h): stat(v) for h, v in fwd_atr.items()},
            "grid": {f"{st}|{tg}": stat(v) for (st, tg), v in grid.items()},
            "flipped": {f"{st}|{tg}": stat(v) for (st, tg), v in flip.items()},
            "reach_before_stop": {f"{r}R": round(float((mf >= r).mean() * 100), 1) for r in (0.5, 1.0, 1.5, 2.0, 3.0)}}


def run() -> dict:
    t = pd.read_csv(ROOT / "reports" / RUN / "trades.csv")
    t = t[t["filled"].astype(str) == "True"].copy()
    t["s"] = np.where(t["side"] == "long", 1, -1)
    rng = np.random.default_rng(SEED)
    rows, rnd, keep, chase, risk_atr = [], [], [], [], []
    for sym, g in t.groupby("symbol"):
        m = Market(_bars(sym))
        for k, r in g.iterrows():
            i = m.at(r["fill_utc"])
            if i is None or r["risk_points"] <= 0 or not np.isfinite(m.atr[i]):
                continue
            px, risk, s = float(r["fill"]), float(r["risk_points"]), int(r["s"])
            cost = float(r["cost_r"]) * risk
            rows.append((m, i, s, px, risk, cost))
            keep.append(k)
            sig = m.at(pd.Timestamp(r["as_of"]) - pd.Timedelta(minutes=15))  # the signal bar (closes at as_of)
            chase.append(s * (px - m.c[sig]) / risk if sig is not None else np.nan)
            risk_atr.append(risk / m.atr[i])
            # random entry: same market, same bar time on a random other session, same side, same risk in ATR, same cost in R
            pool = m.by_slot.get(m.minute[i], [])
            j = pool[rng.integers(len(pool))] if pool else i
            if np.isfinite(m.atr[j]) and m.atr[j] > 0:
                rr = risk / m.atr[i] * m.atr[j]
                rnd.append((m, j, s, float(m.o[j]), rr, cost / risk * rr))
    tk = t.loc[keep].assign(chase_r=chase, risk_atr=risk_atr)
    groups = {"ALL": list(range(len(rows)))}
    for col in ("setup_id", "side", "symbol"):
        for v, g in tk.reset_index(drop=True).groupby(col):
            groups[f"{col}={v}"] = g.index.tolist()
    out = {"run": RUN, "trades": len(rows), "built": str(pd.Timestamp.now(tz="UTC"))[:16],
           "sample": "diagnosis of an out-of-sample engine replay; in-sample for any new idea drawn from it",
           "engine_net_r": round(float(tk["net_r"].mean()), 4), "engine_gross_r": round(float(tk["gross_r"].mean()), 4),
           "cost_r": round(float(tk["cost_r"].mean()), 4),
           "chase_r": {"mean": round(float(np.nanmean(chase)), 3), "median": round(float(np.nanmedian(chase)), 3)},
           "risk_atr": {"median": round(float(np.median(risk_atr)), 2), "p25": round(float(np.percentile(risk_atr, 25)), 2),
                        "p75": round(float(np.percentile(risk_atr, 75)), 2)},
           "random": _sim(rnd, "random entries (same market, time of day, side, risk in ATR, cost)"),
           "groups": {}}
    for name, ix in groups.items():
        if len(ix) >= 30:
            out["groups"][name] = _sim([rows[i] for i in ix], name)
    tk2 = tk.reset_index(drop=True)
    out["by_chase"] = {q: {"n": int(len(g)), "net_r": round(float(g["net_r"].mean()), 3)}
                       for q, g in tk2.groupby(pd.qcut(tk2["chase_r"], 4, duplicates="drop").astype(str))}
    out["by_risk_atr"] = {q: {"n": int(len(g)), "net_r": round(float(g["net_r"].mean()), 3), "won_pct": round(float((g["net_r"] > 0).mean() * 100), 1)}
                          for q, g in tk2.groupby(pd.qcut(tk2["risk_atr"], 4).astype(str))}
    OUT_JSON.write_text(json.dumps(out, indent=1))
    OUT_MD.parent.mkdir(parents=True, exist_ok=True)
    OUT_MD.write_text(report(out))
    return out


def _cell(d: dict) -> str:
    return f"{d['mean']:+.3f} (t {d['t']})" if d.get("t") is not None else f"{d['mean']:+.3f}"


def report(o: dict) -> str:
    a, r = o["groups"]["ALL"], o["random"]
    L = ["# Root cause of the engine's losses on the CFD markets", "",
         f"Replay {o['run']}: {o['trades']} filled trades, SPY QQQ DIA IWM GLD SLV USO UNG 15m, 2016-03 to 2026-11. Engine result "
         f"{o['engine_net_r']:+.3f}R net ({o['engine_gross_r']:+.3f}R before {o['cost_r']:.3f}R costs). Diagnosis only: nothing here is a "
         "strategy; a new idea must be pre-registered and tested on fresh data.", "",
         "## 1. Direction after the fill (gross, signed so + means the trade's way)", "",
         "| Bars after fill | Setups (R) | Random (R) | Setups (ATR) | Random (ATR) |", "|---|---|---|---|---|"]
    for h in [str(x) for x in HORIZONS] + ["close"]:
        L.append(f"| {h} | {_cell(a['direction_R'][h])} | {_cell(r['direction_R'][h])} | {_cell(a['direction_ATR'][h])} | {_cell(r['direction_ATR'][h])} |")
    L += ["", "## 2. How far trades get before the stop", "",
          "| Reached | Setups | Random |", "|---|---|---|"]
    for k in a["reach_before_stop"]:
        L.append(f"| +{k} | {a['reach_before_stop'][k]}% | {r['reach_before_stop'][k]}% |")
    L += ["", f"Stop distance: median {o['risk_atr']['median']} ATR (quartiles {o['risk_atr']['p25']}-{o['risk_atr']['p75']}).",
          f"Chasing: price had already moved {o['chase_r']['mean']:+.3f}R (median {o['chase_r']['median']:+.3f}R) the trade's way from the signal bar's close to the fill.", "",
          "## 3. Same entries, every stop x target (net R per trade, in units of each cell's own risk)", "",
          "| Stop x engine | " + " | ".join("close" if t is None else f"{t}R" for t in TARGETS) + " |", "|---" * (len(TARGETS) + 1) + "|"]
    for st in STOPS:
        L.append(f"| {st} | " + " | ".join(f"{a['grid'][f'{st}|{tg}']['mean']:+.3f}" for tg in TARGETS) + " |")
    best = max(a["grid"].items(), key=lambda kv: kv[1]["mean"])
    L += ["", f"Best cell: stop x{best[0].split('|')[0]}, target {best[0].split('|')[1]}: {_cell(best[1])}.", "",
          "Opposite side (same entries, short instead of long and vice versa):", "",
          "| Stop x engine | " + " | ".join("close" if t is None else f"{t}R" for t in TARGETS) + " |", "|---" * (len(TARGETS) + 1) + "|"]
    for st in STOPS:
        L.append(f"| {st} | " + " | ".join(f"{a['flipped'][f'{st}|{tg}']['mean']:+.3f}" for tg in TARGETS) + " |")
    L += ["", "Random entries, same grid:", "",
          "| Stop x engine | " + " | ".join("close" if t is None else f"{t}R" for t in TARGETS) + " |", "|---" * (len(TARGETS) + 1) + "|"]
    for st in STOPS:
        L.append(f"| {st} | " + " | ".join(f"{r['grid'][f'{st}|{tg}']['mean']:+.3f}" for tg in TARGETS) + " |")
    L += ["", "## 4. By group (direction to the close, gross; best exit cell net)", "",
          "| Group | Trades | Move to close (R) | Move +4 bars (ATR) | Best exit cell |", "|---|---|---|---|---|"]
    for name, g in o["groups"].items():
        b = max(g["grid"].items(), key=lambda kv: kv[1]["mean"])
        L.append(f"| {name} | {g['n']} | {_cell(g['direction_R']['close'])} | {_cell(g['direction_ATR']['4'])} | {b[0]}: {b[1]['mean']:+.3f} |")
    L += ["", "## 5. Engine result by chasing and by stop distance", "", "| Chase quartile (R) | Trades | Net R |", "|---|---|---|"]
    L += [f"| {k} | {v['n']} | {v['net_r']:+.3f} |" for k, v in o["by_chase"].items()]
    L += ["", "| Stop distance quartile (ATR) | Trades | Net R | Won % |", "|---|---|---|---|"]
    L += [f"| {k} | {v['n']} | {v['net_r']:+.3f} | {v['won_pct']} |" for k, v in o["by_risk_atr"].items()]
    return "\n".join(L) + "\n"


if __name__ == "__main__":
    o = run()
    print(open(OUT_MD).read())

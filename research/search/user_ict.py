"""Search round 32 (X3201): the user's ICT day-trading model as written (setups/search/X3201_v1.json, registered before this code).

python -m research.search.user_ict [--markets QQQ,SPY] [--workers 4]
Development data only: signals before 2024-01-01. Appends every cell to research/search/ledger.csv and writes
research/search/x3201_result.json. Never reads the locked years (2024-01-01 on) for a decision: days from 2024 are skipped.

Pieces reused from the rulebook harness (research/rulebook): Ctx (5m blocks, completed higher-timeframe bias, liquidity levels) and the
research simulator (research/harness/sim.py: limit fills, stop first, T1 half + breakeven, session exit, costs)."""
from __future__ import annotations

import argparse
import json
import time
import warnings
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd

warnings.filterwarnings("ignore")

ROOT = Path(__file__).resolve().parents[2]
SPEC = json.loads((ROOT / "setups" / "search" / "X3201_v1.json").read_text())
DEV_END = pd.Timestamp("2024-01-01")
WINDOWS = ((570, 660), (840, 900))        # MSS bar opens 09:30-11:00 or 14:00-15:00 New York
AM_ONLY = ((600, 660),)                  # ablation: AM Silver Bullet only
EXIT_TOD = 15 * 60 + 25                  # the 5m bar that closes at 15:30 New York
KINDS = ("pdhl", "pwhl", "htf", "equal", "session")
VARIANTS = {"as_written": {"support": True, "skips": True, "windows": WINDOWS},
            "no_support": {"support": False, "skips": True, "windows": WINDOWS},
            "no_skips": {"support": True, "skips": False, "windows": WINDOWS},
            "am_only": {"support": True, "skips": True, "windows": AM_ONLY}}
# X3202 (round 33, setups/search/X3202_v1.json): the same model with a looser daily bias, three readings, each judged
VARIANTS_X3202 = {b: {"support": True, "skips": True, "windows": WINDOWS, "bias": b} for b in ("daily_only", "draw_near", "draw_close")}
# X3203 (round 35, setups/search/X3203_v1.json): no premium / discount rule, under each of the four bias readings
VARIANTS_X3203 = {b: {"support": True, "skips": True, "windows": WINDOWS, "bias": b, "discount": False}
                  for b in ("both", "daily_only", "draw_near", "draw_close")}
# X3204 (round 36, setups/search/X3204_v1.json): market entry on the break; index / commodity CFDs only
VARIANTS_X3204 = {"with_discount": {"support": True, "skips": True, "windows": WINDOWS, "entry": "market"},
                  "no_discount": {"support": True, "skips": True, "windows": WINDOWS, "entry": "market", "discount": False}}
RUNS = {"X3201": {"round": 32, "variants": VARIANTS, "judged": ("as_written",)},
        "X3202": {"round": 33, "variants": VARIANTS_X3202, "judged": tuple(VARIANTS_X3202)},
        "X3203": {"round": 35, "variants": VARIANTS_X3203, "judged": tuple(VARIANTS_X3203)},
        "X3204": {"round": 36, "variants": VARIANTS_X3204, "judged": tuple(VARIANTS_X3204), "groups": ("index_commodity_cfds",)}}


# ------------------------------------------------------------------ per-bar readings (completed data only)
def hourly_from_5m(df: pd.DataFrame) -> pd.DataFrame:
    """1h bars from the 5m regular session: 09:30-10:30, ..., 15:30-16:00. close_t = when the bar is complete."""
    b = (df["tod"].to_numpy() - 570) // 60
    g = df.assign(_b=b).groupby([df["date"], "_b"])
    out = pd.DataFrame({"Open": g["Open"].first(), "High": g["High"].max(), "Low": g["Low"].min(), "Close": g["Close"].last(),
                        "start": g["Close"].apply(lambda x: x.index[0]), "last": g["Close"].apply(lambda x: x.index[-1])})
    out = out.reset_index()
    out["close_t"] = out["last"] + pd.Timedelta(minutes=5)
    return out.sort_values("start").reset_index(drop=True)


def aux_readings(df: pd.DataFrame, daily: pd.DataFrame | None, fomc: set, skip_days: set) -> dict:
    """Arrays aligned with the 5m bars. Every value at bar i uses bars that CLOSED at or before bar i's close (5m) or before its
    open (1h: a 1h bar counts once complete)."""
    from quantscreen.bt.rules import stoch_rsi_k
    n = len(df)
    c = df["Close"]
    v = df["Volume"].to_numpy(float) if "Volume" in df else np.ones(n)
    k5 = stoch_rsi_k(c)
    vavg20 = pd.Series(v).shift(1).rolling(20).mean().to_numpy()
    # 1h: Stochastic RSI and the chop count, both as of the latest COMPLETED 1h bar before bar i's open (same session for chop)
    hb = hourly_from_5m(df)
    k1 = stoch_rsi_k(hb["Close"].reset_index(drop=True))
    k1_prev = np.r_[np.nan, k1[:-1]]
    chop = np.zeros(len(hb))
    for _, g in hb.groupby("date"):
        hi, lo, signs, cnt = -np.inf, np.inf, [], 0
        for r in g.itertuples():
            hi, lo = max(hi, r.High), min(lo, r.Low)
            s = np.sign(r.Close - (hi + lo) / 2)
            if s != 0:
                if signs and s != signs[-1]:
                    cnt += 1
                signs.append(s)
            chop[r.Index] = cnt
    pos = np.searchsorted(hb["close_t"].values, df.index.values, side="right") - 1
    ok = pos >= 0
    same = np.zeros(n, bool)
    same[ok] = hb["date"].values[pos[ok]] == df["date"].values[ok]
    p = np.maximum(pos, 0)
    k1h = np.where(ok, k1[p], np.nan)
    k1h_prev = np.where(ok, k1_prev[p], np.nan)
    chop_n = np.where(same, chop[p], 0)
    # session range so far, cumulative volume so far, the same minutes' average over the previous 10 sessions
    date = df["date"].to_numpy()
    first = np.r_[True, date[1:] != date[:-1]]
    grp = np.cumsum(first) - 1
    h, l = df["High"].to_numpy(float), df["Low"].to_numpy(float)
    rng_so_far = pd.Series(h).groupby(grp).cummax().to_numpy() - pd.Series(l).groupby(grp).cummin().to_numpy()
    cumv = pd.Series(v).groupby(grp).cumsum().to_numpy()
    piv = pd.DataFrame({"d": date, "t": df["tod"].to_numpy(), "cv": cumv}).pivot_table(index="d", columns="t", values="cv")
    avg10 = piv.shift(1).rolling(10, min_periods=10).mean()
    cv_avg = np.array([avg10.at[d, t] if (d in avg10.index and t in avg10.columns) else np.nan for d, t in zip(date, df["tod"].to_numpy())])
    adr = np.full(n, np.nan)
    if daily is not None and len(daily):
        d = daily.copy()
        d.index = d.index.tz_localize(None) if d.index.tz is not None else d.index
        a14 = (d["High"] - d["Low"]).rolling(14).mean().shift(1)  # completed sessions before day D
        adr = np.array([a14.get(pd.Timestamp(x), np.nan) for x in date], float)
    close_loc = np.full(n, np.nan)  # X3202 draw_close: the previous session's close in its own range (0 = low, 1 = high)
    if daily is not None and len(daily):
        loc = ((d["Close"] - d["Low"]) / (d["High"] - d["Low"]).replace(0, np.nan)).shift(1)
        close_loc = np.array([loc.get(pd.Timestamp(x), np.nan) for x in date], float)
    fomc_day = np.array([pd.Timestamp(x) in fomc for x in date])
    skip_day = np.array([pd.Timestamp(x) in skip_days for x in date])
    return {"k5": k5, "vol": v, "vavg20": vavg20, "k1h": k1h, "k1h_prev": k1h_prev, "chop": chop_n, "rng": rng_so_far,
            "cumv": cumv, "cumv_avg": cv_avg, "adr": adr, "close_loc": close_loc, "fomc": fomc_day, "skip_day": skip_day}


def support(aux: dict, side: int, sweep_i: int, mss_i: int) -> tuple:
    """(names of supporting readings that agree, contradiction?)."""
    agree = []
    v, va = aux["vol"], aux["vavg20"]
    if (np.isfinite(va[mss_i]) and v[mss_i] > va[mss_i]) or (np.isfinite(va[sweep_i]) and v[sweep_i] >= 1.5 * va[sweep_i]):
        agree.append("volume")
    k = aux["k5"]
    for j in range(sweep_i + 1, mss_i + 1):
        if np.isfinite(k[j - 1]) and np.isfinite(k[j]) and ((k[j - 1] < 20 <= k[j]) if side > 0 else (k[j - 1] > 80 >= k[j])):
            agree.append("stoch_rsi_5m")
            break
    k1, k0 = aux["k1h"][mss_i], aux["k1h_prev"][mss_i]
    contra = False
    if np.isfinite(k1) and np.isfinite(k0):
        if side * (k1 - k0) > 0:
            agree.append("stoch_rsi_1h")
        contra = (k1 > 80 and k1 < k0) if side > 0 else (k1 < 20 and k1 > k0)
    return agree, contra


def day_bias(ctx, aux: dict, v: dict, s0: int, i: int, t4) -> int:
    """The bias at bar i. as written (X3201): the daily bias AND the 4H structure agree. X3202 readings: see X3202_v1.json."""
    b = v.get("bias", "both")
    if b == "both":
        return int(ctx.bias[i]) if (t4 is not None and ctx.bias[i] == t4[i]) else 0
    if b == "daily_only":
        return int(ctx.bias[i])
    if b == "draw_close":
        x = aux["close_loc"][i]
        return 0 if not np.isfinite(x) or x == 0.5 else (1 if x > 0.5 else -1)
    if b == "draw_near":
        lv = ctx.days.get(s0, {})
        hi, lo, op = lv.get("PDH"), lv.get("PDL"), ctx.o[s0]
        if hi is None or lo is None or not (lo < op < hi):
            return 0
        return 1 if hi - op < op - lo else (-1 if op - lo < hi - op else 0)
    raise ValueError(b)


def skipped(aux: dict, i: int, s0: int, tod: int) -> str | None:
    if aux["fomc"][i] and 810 <= tod <= 870:
        return "fomc"
    if aux["skip_day"][i]:
        return "holiday_or_earnings"
    if aux["chop"][i] >= 3:
        return "chop"
    if np.isfinite(aux["adr"][i]) and aux["rng"][i] > 1.5 * aux["adr"][i]:
        return "range_over_1.5_adr"
    if np.isfinite(aux["cumv_avg"][i]) and aux["cumv"][i] < 0.5 * aux["cumv_avg"][i]:
        return "low_volume"
    return None


# ------------------------------------------------------------------ orders
def orders(ctx, aux: dict, v: dict, start: pd.Timestamp | None = None, end: pd.Timestamp = DEV_END) -> list:
    from quantscreen.engine import smc as S
    from research.rulebook import core as K
    h, l, c, a = ctx.h, ctx.l, ctx.c, ctx.a
    tod = ctx.tod
    four = ctx.htf.get("4h", {})
    t4, sh4, sl4 = four.get("trend"), four.get("sh"), four.get("sl")
    out, seen = [], set()
    for s0, s1 in zip(ctx.day_start, ctx.day_end):
        day = pd.Timestamp(ctx.date[s0])
        if day >= end or (start is not None and day < start):
            continue
        last_win = max(w[1] for w in v["windows"])
        span = np.flatnonzero(tod[s0:s1 + 1] < last_win) + s0
        if not len(span):
            continue
        ex = np.flatnonzero(tod[s0:s1 + 1] <= EXIT_TOD)
        exit_i = s0 + int(ex[-1]) if len(ex) else s1
        for side in (1, -1):
            lv = [x for x in ctx.levels(s0, s0, KINDS, side) if not x[0].startswith("ny_am")]
            sws = []
            for name, level in lv:
                sw = S.sweep_after(level, side, h, l, c, a, s0, int(span[-1]))
                if sw:
                    sws.append({**sw, "name": name})
            for sw in sorted(sws, key=lambda x: x["close_back"]):
                cb = sw["close_back"]
                e = next((ev for j in range(cb + 1, min(cb + 12, s1) + 1) for ev in ctx.bos_at.get(j, ())
                          if ev.side == side and ev.displacement), None)
                if e is None or (e.i, side) in seen:
                    continue
                win = next((w for w in v["windows"] if w[0] <= tod[e.i] < w[1]), None)
                if win is None:
                    continue
                if day_bias(ctx, aux, v, s0, e.i, t4) != side:
                    continue
                z, kind = K.move_fvg(ctx, e), "FVG"
                if z is None:
                    z, kind = K.first_ifvg(ctx, side, e.leg_start, e.i), "IFVG"
                if z is None:
                    continue
                ai = a[e.i]
                if not np.isfinite(ai):
                    continue
                market = v.get("entry") == "market"  # X3204: fill at the next bar's open; levels from the MSS bar's close
                px = float(c[e.i]) if market else ((z.top if side > 0 else z.bot) if (z.top - z.bot) < ai else z.mid)
                eq4 = (sh4[e.i] + sl4[e.i]) / 2 if (sh4 is not None and np.isfinite(sh4[e.i]) and np.isfinite(sl4[e.i])) else np.nan
                if v.get("discount", True) and (not np.isfinite(eq4) or side * (px - eq4) >= 0):  # longs below the 4H EQ, shorts above
                    continue
                stop = sw["extreme"] - side * 0.25 * ai
                if side * (px - stop) < 0.67 * ai:
                    stop = px - side * 0.67 * ai
                risk = side * (px - stop)
                if risk <= 0:
                    continue
                tg = [p for name, p in ctx.targets(s0, e.i, side, px) if not name.startswith("ny_am") and side * (p - px) >= 2 * risk]
                if not tg:
                    continue
                agree, contra = support(aux, side, sw["pierce"], e.i)
                if v["support"] and (not agree or contra):
                    continue
                if v["skips"] and skipped(aux, e.i, s0, int(tod[e.i])):
                    continue
                left = (win[1] - int(tod[e.i]) - ctx.mins) // ctx.mins  # bars after the MSS that still open inside the window (clock, not data)
                vu = e.i + min(6, left)
                if vu <= e.i:
                    continue
                seen.add((e.i, side))
                od = ({"type": "market", "valid_until": int(e.i) + 1} if market else
                      {"type": "limit", "entry": float(px), "valid_until": int(vu), "cancel_px": float(px + side * risk)})
                out.append({"i": int(e.i), "side": side, **od, "stop": float(stop), "target_prices": [(float(px + side * 2 * risk), 0.5), (float(tg[0]), 0.5)],
                            "be_after_t1": True, "exit_close_at": int(exit_i), "keep": ("meta",),
                            "meta": {"sweep": sw["name"], "zone": kind, "support": agree, "tp2": float(tg[0])}})
    return out


# ------------------------------------------------------------------ run
def _skip_days(symbol: str, dates: np.ndarray) -> set:
    """NYSE pre-holiday sessions, plus (stocks) the session containing or first following an earnings release."""
    from quantscreen.lib.data.base import NYSECalendar
    hol = set(NYSECalendar().holidays("2015-01-01", "2027-12-31"))
    days = sorted({pd.Timestamp(x) for x in dates})
    out = set()
    for d in days:
        nd = d + pd.Timedelta(days=3 if d.weekday() == 4 else 1)
        if nd in hol:
            out.add(d)
    if symbol in SPEC["groups"]["stocks"]["markets"]:
        import sqlite3
        db = ROOT / "data" / "altdata.db"
        if db.exists():
            con = sqlite3.connect(db)
            rel = [pd.Timestamp(r[0]) for r in con.execute("select ts_utc from events where kind='earnings' and symbol=?", (symbol,))]
            con.close()
            arr = np.array(days, dtype="datetime64[ns]")
            for t in rel:
                ny = t.tz_convert("America/New_York")
                d = pd.Timestamp(ny.date())
                if ny.hour * 60 + ny.minute >= 16 * 60:
                    k = np.searchsorted(arr, np.datetime64(d), side="right")
                    if k < len(arr):
                        out.add(pd.Timestamp(arr[k]))
                else:
                    out.add(d)
    return out


def market_job(job) -> pd.DataFrame:
    symbol, sid = job if isinstance(job, tuple) else (job, "X3201")
    import research.rulebook.ctx as RC
    from research.harness import data as D
    from research.harness import sim as SIM
    grp = next(g for g, x in SPEC["groups"].items() if symbol in x["markets"])
    start = pd.Timestamp(SPEC["groups"][grp]["from"][symbol])
    RC.START = pd.Timestamp(start, tz="UTC")
    t0 = time.time()
    ctx = RC.Ctx(symbol, "5m")
    ctx.df["atr_bar"] = ctx.a
    fomc = {pd.Timestamp(x) for x in pd.read_csv(ROOT / "research" / "lab" / "fomc_dates.csv")["decision_date"]}
    aux = aux_readings(ctx.df, D.daily(symbol), fomc, _skip_days(symbol, ctx.date))
    frames = []
    for vid, v in RUNS[sid]["variants"].items():
        ods = orders(ctx, aux, v, start=start)
        rows = SIM.run(ctx.df, ods, symbol, delay=0, atr_col="atr_bar")
        if rows:
            t = pd.DataFrame(rows)
            t = t[t["exit_reason"] != "end_of_data"]
            t = SIM.add_costs(t)
            frames.append(t.assign(variant=vid, group=grp, orders=len(ods)))
        print(f"{symbol} {vid}: {len(ods)} orders, {len(rows)} fills ({time.time() - t0:.0f}s)", flush=True)
    return pd.concat(frames, ignore_index=True) if frames else pd.DataFrame()


def daily_stop(t: pd.DataFrame) -> pd.DataFrame:
    """Per group and variant, in fill order: no new fill after 2 losing trades or +2R closed that New York day."""
    keep = []
    for _, g in t.sort_values("fill_time").groupby(["group", "variant", t["fill_time"].dt.tz_convert("America/New_York").dt.date]):
        taken = []
        for idx, r in g.iterrows():
            closed = [x for x in taken if x[0] <= r["fill_time"]]
            if sum(1 for x in closed if x[1] < 0) >= 2 or sum(x[1] for x in closed) >= 2:
                continue
            taken.append((r["exit_time"], r["net_r"]))
            keep.append(idx)
    return t.loc[keep]


def main(argv=None):
    from quantscreen.book.proof import day_ci
    ap = argparse.ArgumentParser()
    ap.add_argument("--markets")
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--spec", default="X3201", choices=sorted(RUNS))
    a = ap.parse_args(argv)
    groups = RUNS[a.spec].get("groups") or tuple(SPEC["groups"])
    mk = a.markets.split(",") if a.markets else [m for g in groups for m in SPEC["groups"][g]["markets"]]
    with ProcessPoolExecutor(min(a.workers, len(mk))) as ex:
        frames = [f for f in ex.map(market_job, [(m, a.spec) for m in mk]) if len(f)]
    t = pd.concat(frames, ignore_index=True)
    t["fill_time"] = pd.to_datetime(t["fill_time"], utc=True)
    t["exit_time"] = pd.to_datetime(t["exit_time"], utc=True)
    t = t[t["signal_time"] < pd.Timestamp(DEV_END, tz="UTC")]
    t = daily_stop(t)
    ledger = ROOT / "research" / "search" / "ledger.csv"
    led = pd.read_csv(ledger)
    run = RUNS[a.spec]
    cells = [(g, vid) for g in groups for vid in run["variants"]]
    n_cells = len(led) + len(cells)
    conf = 1 - 0.05 / n_cells
    res, rows = {}, []
    for g, vid in cells:
        x = t[(t["group"] == g) & (t["variant"] == vid)]
        r = x["net_r"].to_numpy(float)
        days = x["fill_time"].dt.tz_convert("America/New_York").dt.date.astype(str).to_numpy()
        lo, hi = day_ci(r, days, conf) if len(r) > 1 else (None, None)
        lo95, hi95 = day_ci(r, days, 0.95) if len(r) > 1 else (None, None)
        fin = bool(vid in run["judged"] and len(r) >= 100 and r.mean() > 0 and lo is not None and lo > 0)
        res[f"{g}|{vid}"] = {"trades": int(len(r)), "avg_net_r": round(float(r.mean()), 4) if len(r) else None,
                             "avg_gross_r": round(float(x["gross_r"].mean()), 4) if len(r) else None,
                             "won_pct": round(100 * float((r > 0).mean()), 1) if len(r) else None,
                             "ci95": [lo95, hi95], f"ci_strict_{conf:.5f}": [lo, hi],
                             "from": str(x["fill_time"].min())[:10] if len(r) else None, "to": str(x["fill_time"].max())[:10] if len(r) else None,
                             "by_market": {m: [int(len(y)), round(float(y["net_r"].mean()), 3)] for m, y in x.groupby("symbol")},
                             "by_year": {str(k): [int(len(y)), round(float(y["net_r"].mean()), 3)] for k, y in x.groupby(x["fill_time"].dt.year)},
                             "exit_reasons": x["exit_reason"].value_counts().to_dict(),
                             "zone": x["meta"].map(lambda m: m["zone"]).value_counts().to_dict() if len(r) else {},
                             "median_risk_atr": round(float((x["risk"] / x["atr"]).median()), 3) if len(r) else None,
                             "finalist": fin, "judged": vid in run["judged"]}
        rows.append({"round": run["round"], "id": a.spec if vid == "as_written" else f"{a.spec}.{vid}", "group": g, "trades": int(len(r)),
                     "net_r": round(float(r.mean()), 4) if len(r) else "", "finalist": fin})
    pd.concat([led, pd.DataFrame(rows)], ignore_index=True).to_csv(ledger, index=False)
    out = {"id": a.spec, "round": run["round"], "built": str(pd.Timestamp.now(tz="UTC"))[:16], "n_cells": n_cells, "strict_conf": conf,
           "development_end": str(DEV_END.date()), "cells": res,
           "note": "Development data only (signals before 2024-01-01); costs: Trading 212 spreads (research/harness/costs.py) and 0.05 ATR stop "
                   "slippage. Judged cells: " + ", ".join(run["judged"]) + "; any others are ablations for information. Random-entry check runs only if the strict "
                   "interval passes. Fills on 5m bars (the user enters on the 1m); no London killzone or Asia/London levels in these years."}
    (ROOT / "research" / "search" / f"{a.spec.lower()}_result.json").write_text(json.dumps(out, indent=1, default=str))
    for k, v in res.items():
        print(k, {kk: v[kk] for kk in ("trades", "avg_net_r", "avg_gross_r", "won_pct", "ci95", "finalist")})


if __name__ == "__main__":
    main()

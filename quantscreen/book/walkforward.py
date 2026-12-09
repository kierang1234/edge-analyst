"""Walk-forward test of the strategy book (docs/STRATEGIES.md; proof bar chosen by the user, 22 Nov 2026).

For every strategy x market group: simulate each fixed variant (filters on/off x exits) over all history with the existing engine
(bt.rules / bt.events orders, bt.engine.run_orders: completed bars, next-bar fills, stop first, costs in R). Then, fold by fold
(daily: calendar years from 2010; hourly: quarters from the first quarter 6+ months into the data), pick the variant using only
trades that CLOSED before the fold starts, and score the fold with that variant only. The stitched folds are the record."""
from __future__ import annotations

import json
import os
from concurrent.futures import ProcessPoolExecutor
from itertools import combinations
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
BOOK_DIR = ROOT / "setups" / "book"
OUT_DIR = ROOT / "backtests" / "book"
FIRST_YEAR = 2010
MIN_TRAIN = 30
from .filters import NAMES as FILTER_NAMES  # noqa: E402

MIN_STOP_FROM = 24  # S24 on: wick / bar stops get a 0.25 ATR minimum distance (found after the first run: S31 had -307R trades)
INSIDER_RULES = ("spring", "rsi2_snapback", "vwap_reclaim_filing", "gap_down_demand", "bull_trap_short")

TARGETS = {"wide": [{"r": 2, "size": 0.5}, {"r": 4, "size": 0.5}], "close_only": [],
           "half1_close": [{"r": 1, "size": 0.5}],
           "fvg_eq": [],
           "quick1r": [{"r": 1, "size": 1.0}], "quick1_5r": [{"r": 1.5, "size": 1.0}],
           "trail": [], "cut2_1r": [{"r": 1, "size": 1.0}], "cut2_2r": [{"r": 2, "size": 1.0}],
           "liq": [], "liq_half1r": []}  # search round 16 (1 Dec 2026): the user's quick exits  # search round 12: the whole position at the order's fvg_eq_ahead price (ICT rules), else no trade  # search round 7: half at 1R, the rest held to the stop or the New York close
CUT_BARS = {"cut2_1r": 2, "cut2_2r": 2}  # search round 17 (the user's management): out at the 2nd bar's close if not in profit
# search round 17: `trail` = no target, the order's own trail_px trailing stop (bt/bigmove.py), held to the close


# ---------------------------------------------------------------- the book
def load_book() -> list:
    """Latest version of every strategy file, in S-number order."""
    best = {}
    for f in BOOK_DIR.glob("S*_v*.json"):
        s = json.loads(f.read_text())
        if s["id"] not in best or s["version"] > best[s["id"]]["version"]:
            best[s["id"]] = {**s, "_file": str(f.relative_to(ROOT))}
    return [best[k] for k in sorted(best, key=lambda x: int(x[1:]))]


def variants(group: dict, exits: dict) -> list:
    fs = group["filters"]
    out = []
    for k in range(len(fs) + 1):
        for combo in combinations(fs, k):
            for ex in exits:
                out.append({"id": ("+".join(combo) or "base") + ("" if ex == "base" else f"|{ex}"), "filters": list(combo), "exit": ex})
    return out


def markets(group: dict) -> list:
    from ..bt.run import universe
    m = group["markets"]
    if isinstance(m, list):
        return m
    if m == "us_filings":
        return list(dict.fromkeys(universe("us_large_frozen") + universe("nasdaq100_current")))
    return universe(m)


def base_cfg(spec: dict) -> dict | None:
    from ..bt.registry import config_hash
    from ..bt.run import load_config
    if not spec["base"]["file"].endswith(".json"):
        return None
    cfg = load_config(ROOT / spec["base"]["file"])
    if config_hash(cfg) != spec["base"]["config_hash"]:
        raise SystemExit(f"{spec['base']['file']} changed after {spec['id']} was registered: register a new version")
    return cfg


def folds(intraday: bool, start: pd.Timestamp, end: pd.Timestamp, first_year: int = FIRST_YEAR) -> list:
    if not intraday:
        return [(pd.Timestamp(f"{y}-01-01", tz="UTC"), min(pd.Timestamp(f"{y + 1}-01-01", tz="UTC"), end)) for y in range(first_year, end.year + 1)
                if pd.Timestamp(f"{y}-01-01", tz="UTC") < end]
    q = (start + pd.Timedelta(days=182)).to_period("Q").start_time.tz_localize("UTC")
    if q < start + pd.Timedelta(days=182):
        q = (q + pd.offsets.QuarterBegin(startingMonth=1)).normalize()
    out = []
    while q < end:
        nxt = q + pd.offsets.QuarterBegin(startingMonth=1)
        out.append((q, min(nxt, end)))
        q = nxt
    return out


def base_targets(spec: dict, cfg: dict) -> list:
    return spec["day_trade"]["targets"] if spec.get("day_trade") else cfg["targets"]


def day_trade(spec: dict, orders: list) -> list:
    """Same-day versions (S19-S23): fill at the next open, stop 1 daily ATR away, exit by that day's close (one bar)."""
    if not spec.get("day_trade"):
        return orders
    k = spec["day_trade"]["stop_atr"]
    out = []
    for od in orders:
        if not od.get("atr"):
            continue
        od = {key: v for key, v in od.items() if key not in ("stop", "max_dist")}
        od.update(stop_dist=k * od["atr"], max_bars=1, type="market")
        out.append(od)
    return out


# ---------------------------------------------------------------- per-market simulation (runs in worker processes)
_W: dict = {}


def _init(end_iso: str):
    from ..altdata.store import AltStore
    from ..data.store import BarStore
    from .filters import Context, insider_days
    s = BarStore()
    _W.update(store=s, end=pd.Timestamp(end_iso), ctx=Context(s.load("SPY", "1d"), s.load("^VIX", "1d")))
    try:
        alt = AltStore()
        _W["alt"] = alt
        rows = alt.load("insider")
        _W["ins"] = insider_days(rows)
        _W["ins_rows"] = {k: g for k, g in rows.groupby("symbol")}
    except Exception:
        _W["alt"], _W["ins"], _W["ins_rows"] = None, {}, {}
    from ..bt.insider_setups import market_context
    _W["mctx"] = market_context(s)


def load_bars(symbol: str, tf: str, group_id: str, store=None, end=None, provider: str = "yahoo") -> pd.DataFrame:
    store = store or _W["store"]
    end = end or _W["end"]
    if tf == "4h":
        return four_hour(store.load(symbol, "1h", provider), end)
    df = store.load(symbol, tf, provider)
    if df.empty:
        return df
    df = df[df.index < end]
    df = df[df["High"] > df["Low"]]  # no-range bars (back-filled / close-only history) can't be simulated
    if tf in ("5m", "15m", "1h") and group_id != "futures_1h" and "Session" in df:
        df = df[df["Session"] == "regular"]
    return df


def four_hour(h1: pd.DataFrame, end) -> pd.DataFrame:
    """4H bars for same-day trading (added 22 Nov 2026): completed 1h bars from 04:00 to 16:00 New York (pre-market + regular),
    grouped 04:00-08:00, 08:00-12:00, 12:00-16:00, so the last bar ends at the New York close. A bin with a missing hour is dropped."""
    if h1.empty:
        return h1
    h1 = h1[(h1.index < end) & (h1["High"] > h1["Low"])]
    et = h1.index.tz_convert("America/New_York")
    m = et.hour * 60 + et.minute
    keep = (m >= 240) & (m < 960) & (et.dayofweek < 5)
    h1, et, m = h1[keep], et[keep], m[keep]
    key = pd.Series(et.normalize() + pd.to_timedelta(240 + (m - 240) // 240 * 240, unit="m"), index=h1.index)
    g = h1.groupby(key.to_numpy())
    out = pd.DataFrame({"Open": g["Open"].first(), "High": g["High"].max(), "Low": g["Low"].min(), "Close": g["Close"].last(),
                        "Volume": g["Volume"].sum(), "n": g["Open"].size()})
    out = out[out["n"] >= 3].drop(columns="n")  # half-days and gaps
    out.index = pd.DatetimeIndex(out.index).tz_convert("UTC")
    out["Session"] = "regular"
    return out


def _event_dates(cfg: dict) -> pd.DataFrame:
    from ..bt.events import event_dates
    key = cfg["id"]
    if key not in _W:
        _W[key] = event_dates(cfg, _W["alt"]) if _W.get("alt") is not None else pd.DataFrame(columns=["symbol", "public_date"])
    return _W[key]


def stop_floor(spec: dict, atr_value):
    """Minimum stop distance in price: 0.25 ATR from S24 on (amendment, 22 Nov 2026); a spec's own `min_stop_atr` (search round 14) replaces it."""
    if not atr_value or int(spec["id"][1:]) < MIN_STOP_FROM:
        return None
    return float(spec.get("min_stop_atr", 0.25)) * float(atr_value)


def simulate(job: tuple) -> list:
    """(spec, group_id, symbol) -> trade rows for every variant."""
    spec, gid, symbol = job
    from ..bt.engine import run_orders
    from ..bt.rules import atr, orders_for
    from .filters import masks
    g = spec["groups"][gid]
    tf = spec["base"]["timeframe"]
    intraday = tf != "1d"
    df = load_bars(symbol, tf, gid, provider=g.get("provider", "yahoo"))
    if spec.get("bars_from"):  # forward test: only the warm-up bars before the start, not the whole history
        df = df[df.index >= pd.Timestamp(spec["bars_from"], tz="UTC")]
    if len(df) < 260:
        return []
    df.attrs.update(symbol=symbol, group=gid)  # rules that compare with a linked market (SMT) know which one this is
    if spec["id"] in ("S10", "S11"):
        return _confluence(spec, gid, symbol, df)
    cfg = base_cfg(spec)
    if cfg["entry"]["rule"] in INSIDER_RULES:  # S35-S39: the rule needs the stock's own filings and the market context
        from ..bt.insider_setups import Insiders
        from ..bt.insider_setups import orders as insider_orders
        orders = insider_orders(df, cfg, symbol, Insiders(_W["ins_rows"].get(symbol)), _W["mctx"])
    elif cfg["entry"]["rule"] == "event":
        from ..bt.events import orders_from_events
        ev = _event_dates(cfg)
        dates = ev.loc[ev["symbol"] == symbol, "public_date"]
        if not len(dates):
            return []
        orders = orders_from_events(df, dates, cfg)
    else:
        orders = orders_for(df, cfg)
    if not orders:
        return []
    a = atr(df)
    for od in orders:
        od["atr"] = float(a[od["i"]]) if not np.isnan(a[od["i"]]) else None
        d = stop_floor(spec, od["atr"])
        if d:
            od["min_dist"] = d
    orders = day_trade(spec, orders)
    if spec.get("require_flags"):  # search round 12: a strategy's frozen confluences, required on every order (no menu)
        orders = [od for od in orders if all((od.get("flags") or {}).get(f) for f in spec["require_flags"])]
    if spec.get("market_entry"):  # search round 12: no limit; fill at the open of the bar after the signal bar, stop unchanged
        orders = [{**{k: v for k, v in od.items() if k != "entry"}, "type": "market", "valid_until": od["i"] + 1} for od in orders]
    if not orders:
        return []
    idx = np.array([od["i"] for od in orders])
    std = [f for f in g["filters"] if f in FILTER_NAMES]
    mk = masks(df, idx, std, _W["ctx"], intraday, symbol, _W["ins"])
    for f in g["filters"]:
        if f not in FILTER_NAMES:  # rule-made confluences (ICT): each order carries its own flag
            mk[f] = np.array([bool((od.get("flags") or {}).get(f)) for od in orders])
    cost = g["cost"]
    rows = []
    for v in variants(g, spec["exits"]):
        if spec.get("only_variant") and v["id"] != spec["only_variant"]:
            continue  # forward test: the frozen variant only
        keep = np.ones(len(orders), bool)
        for f in v["filters"]:
            keep &= mk[f]
        sel = [dict(od) for od, k in zip(orders, keep) if k]
        if not sel:
            continue
        if v["exit"] == "trail":
            sel = [{**od, "trail": od["trail_px"]} for od in sel if od.get("trail_px")]
        if v["exit"] in CUT_BARS:
            sel = [{**od, "cut_bars": CUT_BARS[v["exit"]]} for od in sel]
        if v["exit"] == "fvg_eq":
            sel = [{**od, "target_px": od["fvg_eq_ahead"]} for od in sel if od.get("fvg_eq_ahead") is not None]
        if v["exit"] in ("liq", "liq_half1r"):  # search round 31: the order's own liquidity price (liq_px); half at 1R first for liq_half1r
            sel = [{**od, "target_px": od["liq_px"], **({"scale_r": 1.0} if v["exit"] == "liq_half1r" else {})} for od in sel if od.get("liq_px") is not None]
        tg = base_targets(spec, cfg) if v["exit"] == "base" else TARGETS[v["exit"]]
        for t in run_orders(df, sel, tg, symbol, spec["id"], (cost,)):
            if "end_of_data" in str(t["exit_reason"]) and not spec.get("keep_open"):
                continue  # keep_open (strategy search, amendment 2): a trade still open at the end is marked at the last close
            rows.append({"variant": v["id"], "symbol": symbol, "side": t["side"], "signal_time": t["signal_time"], "fill_time": t["fill_time"],
                         "exit_time": t["exit_time"], "fill": t["fill"], "stop": t["stop"], "risk": t["risk"], "risk_atr": t["risk_atr"],
                         "exit_reason": t["exit_reason"], "gross_r": t["gross_r"], "net_r": t[f"net_r_{cost}"], "nights": t["nights"]})
    return rows


def _confluence(spec: dict, gid: str, symbol: str, df: pd.DataFrame) -> list:
    """S10 / S11: the email check replayed bar by bar (the in-sample study's replay, run to the end of the data)."""
    import json as _j
    from ..bt.forward_confluence import _bars, settle_legs, signals_at
    from .filters import masks
    ver = 2 if spec["id"] == "S10" else 3
    rules = _j.loads((ROOT / "validation" / f"forward_confluence_v{ver}.json").read_text())["rules"]
    rules = {"fill_window_bars": rules["fill_window_bars"], "max_hold_bars": 14}
    df = df[["Open", "High", "Low", "Close", "Volume"]].dropna()
    bars, seen, raw = _bars(df), set(), []
    h = {"version": 3} if ver == 3 else {"version": 2}
    i = 200
    while i < len(df) - 1:
        step = i + 1
        for res, key, hold in signals_at(bars, i, h):
            if key in seen or not res.get("ok"):
                continue
            seen.add(key)
            plan = res["plan"]
            kind = "market" if plan["entry"] == bars[i]["c"] else "limit"
            got = settle_legs(symbol, plan, kind, bars[i + 1]["t"], df.iloc[i + 1:], {**rules, "max_hold_bars": hold})
            if got is None:
                i = len(df)
                break
            if not got["filled"]:
                continue
            ex = pd.Timestamp(got["exit_utc"], unit="s", tz="UTC")
            raw.append({"i": i, "side": plan["side"], "entry": plan["entry"], "stop": plan["stop"], "net_r": got["net_r"], "exit_time": ex})
            step = int(df.index.searchsorted(ex)) + 1
            break
        i = step if i < len(df) else i
    if not raw:
        return []
    g = spec["groups"][gid]
    idx = np.array([r["i"] for r in raw])
    mk = masks(df, idx, g["filters"], _W["ctx"], True, symbol, {})
    rows = []
    for v in variants(g, spec["exits"]):
        keep = np.ones(len(raw), bool)
        for f in v["filters"]:
            keep &= mk[f]
        for r, k in zip(raw, keep):
            if k:
                rows.append({"variant": v["id"], "symbol": symbol, "side": r["side"], "signal_time": df.index[r["i"]], "fill_time": df.index[r["i"] + 1],
                             "exit_time": r["exit_time"], "fill": r["entry"], "stop": r["stop"], "risk": abs(r["entry"] - r["stop"]), "risk_atr": None,
                             "exit_reason": "settled", "gross_r": None, "net_r": r["net_r"], "nights": 0})
    return rows


# ---------------------------------------------------------------- picking and stitching
def lower_bound(t: pd.DataFrame) -> float:
    """Lower 95% bound of the mean net R, clustered by signal day (trades on one day move together)."""
    d = pd.to_datetime(t["signal_time"], utc=True).dt.strftime("%Y-%m-%d")
    g = t.groupby(d)["net_r"].agg(["sum", "count"])
    n = g["count"].sum()
    m = g["sum"].sum() / n
    se = np.sqrt(((g["sum"] - m * g["count"]) ** 2).sum()) / n
    return float(m - 1.96 * se)


def walk(trades: pd.DataFrame, fold_list: list, min_train: int = MIN_TRAIN) -> tuple:
    """-> (record trades, picks). A fold's pick uses only trades that closed before the fold starts."""
    rec, picks = [], []
    if trades.empty:
        return pd.DataFrame(), [{"from": str(a.date()), "to": str(b.date()), "variant": None, "why": "no trades"} for a, b in fold_list]
    st = pd.to_datetime(trades["signal_time"], utc=True)
    ex = pd.to_datetime(trades["exit_time"], utc=True)
    for a, b in fold_list:
        train = trades[ex < a]
        best, score = None, 0.0
        for v, g in train.groupby("variant"):
            if len(g) >= min_train:
                lb = lower_bound(g)
                if lb > score:
                    best, score = v, lb
        if best is None:
            picks.append({"from": str(a.date()), "to": str(b.date()), "variant": None, "why": "no variant positive on earlier data: sits out"})
            continue
        test = trades[(trades["variant"] == best) & (st >= a) & (st < b)]
        picks.append({"from": str(a.date()), "to": str(b.date()), "variant": best, "train_lower_bound": round(score, 4), "trades": int(len(test))})
        rec.append(test)
    return (pd.concat(rec) if rec else pd.DataFrame(columns=trades.columns)), picks


def current_pick(trades: pd.DataFrame, now: pd.Timestamp, min_train: int = MIN_TRAIN) -> dict:
    """The variant the live strategy uses today: picked from every trade closed before now."""
    _, p = walk(trades, [(now, now + pd.Timedelta(days=1))], min_train)
    return p[0]


def equity(record: pd.DataFrame) -> list:
    """[(month, trades, cumulative net R)] of the record, for the Strategy book page."""
    if record is None or not len(record):
        return []
    m = pd.to_datetime(record["signal_time"], utc=True).dt.strftime("%Y-%m")
    g = record.groupby(m)["net_r"].agg(["count", "sum"])
    cum = g["sum"].cumsum()
    return [[k, int(c), round(float(v), 2)] for k, c, v in zip(g.index, g["count"], cum)]


def variant_stats(t: pd.DataFrame) -> dict:
    """Every variant's whole-history result (user's request, 27 Nov 2026: log everything): trades, dates, markets, won %, gross and
    net R, the day-blocked 95% interval and total R. In-sample: the whole history, every variant, not walk-forward."""
    from .proof import day_ci
    out = {}
    t = t.assign(gross_r=pd.to_numeric(t["gross_r"], errors="coerce"), net_r=pd.to_numeric(t["net_r"], errors="coerce"))
    for v, g in t.groupby("variant"):
        g = g[g["net_r"].notna()]
        if not len(g):
            continue
        r = g["net_r"].to_numpy(float)
        st = pd.to_datetime(g["signal_time"], utc=True)
        lo, hi = day_ci(r, st.dt.floor("D").to_numpy(), 0.95, reps=1000)
        out[v] = {"trades": int(len(g)), "from": str(st.min())[:10], "to": str(st.max())[:10], "markets": int(g["symbol"].nunique()),
                  "won_pct": round(float((r > 0).mean() * 100), 1),
                  "gross_r": None if g["gross_r"].isna().all() else round(float(g["gross_r"].mean()), 4),
                  "net_r": round(float(r.mean()), 4), "total_r": round(float(r.sum()), 1),
                  "ci95": [None if lo is None else round(lo, 4), None if hi is None else round(hi, 4)]}
    return out


def market_rows(spec: dict, gid: str, t: pd.DataFrame) -> pd.DataFrame:
    """Every variant on every single market: trades, won %, gross and net R (in-sample, whole history)."""
    if not len(t):
        return pd.DataFrame()
    t = t.assign(gross_r=pd.to_numeric(t["gross_r"], errors="coerce"), net_r=pd.to_numeric(t["net_r"], errors="coerce"))
    g = t.assign(win=(t["net_r"] > 0).astype(float)).groupby(["variant", "symbol"])
    m = g.agg(trades=("net_r", "size"), won_pct=("win", "mean"), gross_r=("gross_r", "mean"), net_r=("net_r", "mean"),
              total_r=("net_r", "sum"), first=("signal_time", "min"), last=("signal_time", "max")).reset_index()
    m["won_pct"] = (m["won_pct"] * 100).round(1)
    for k in ("gross_r", "net_r"):
        m[k] = m[k].round(4)
    m["total_r"] = m["total_r"].round(2)
    m["first"], m["last"] = (pd.to_datetime(m[k], utc=True).dt.strftime("%Y-%m-%d") for k in ("first", "last"))
    m.insert(0, "group", gid)
    m.insert(0, "strategy", spec["id"])
    return m


def run(end: pd.Timestamp, only: list | None = None, workers: int | None = None, log=print, groups: list | None = None) -> dict:
    """Simulate, walk forward and judge every strategy x group. Writes backtests/book/."""
    from .proof import judge, random_pctl, with_random
    book = [s for s in load_book() if not only or s["id"] in only]
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    (OUT_DIR / "trades").mkdir(exist_ok=True)
    cells, per_market = [], []
    workers = workers or max(1, min(6, (os.cpu_count() or 2) - 1))
    with ProcessPoolExecutor(workers, initializer=_init, initargs=(end.isoformat(),)) as ex:
        for spec in book:
            for gid, g in spec["groups"].items():
                if groups and gid not in groups:
                    continue
                names = markets(g)
                jobs = [(spec, gid, s) for s in names]
                rows = [r for out in ex.map(simulate, jobs, chunksize=4) for r in out]
                t = pd.DataFrame(rows)
                intraday = spec["base"]["timeframe"] != "1d"
                first = pd.to_datetime(t["signal_time"], utc=True).min() if len(t) else end
                fl = folds(intraday, first, end)
                record, picks = walk(t, fl)
                cell = {"strategy": spec["id"], "name": spec["name"], "version": spec["version"], "group": gid, "timeframe": spec["base"]["timeframe"],
                        "markets": len(names), "markets_traded": int(t["symbol"].nunique()) if len(t) else 0,
                        "variants": len(variants(g, spec["exits"])), "folds": len(fl), "picks": picks,
                        "current_pick": current_pick(t, end) if len(t) else None, "t212": g.get("t212")}
                cell["random_pctl"] = random_pctl(spec, gid, record, ex) if len(record) and spec["id"] not in ("S10", "S11") else None
                cell.update(judge(record, fl))
                cell = with_random(cell)
                if not len(record) and len(t) and all(p["variant"] is None for p in picks):
                    cell.update(status="sits out", why_not=["no variant had a positive lower 95% bound on earlier data in any fold"])
                cell["all_history"] = {v: {"trades": int(len(g)), "net_r": round(float(g["net_r"].mean()), 4)}
                                       for v, g in t.groupby("variant")} if len(t) else {}
                try:  # the log must never stop the walk-forward (27 Nov 2026: a non-numeric gross R did)
                    cell["variant_log"] = variant_stats(t) if len(t) else {}
                    per_market.append(market_rows(spec, gid, t))
                except Exception as e:
                    cell["variant_log"] = {}
                    log(f"  log {spec['id']} {gid}: {type(e).__name__}: {str(e)[:80]}")
                cell["equity_monthly"] = equity(record)
                if len(record):
                    record.sort_values("signal_time").to_csv(OUT_DIR / "trades" / f"{spec['id']}_{gid}.csv.gz", index=False)
                cells.append(cell)
                log(f"{spec['id']} {gid}: {cell['record'].get('trades', 0)} record trades, net {cell['record'].get('net_r')}, {cell['status']}")
    pm = pd.concat([x for x in per_market if len(x)], ignore_index=True) if any(len(x) for x in per_market) else pd.DataFrame()
    if len(pm) and not only and not groups:  # the full log only from a full run (the weekly job commits site_trades/)
        (OUT_DIR / "site_trades").mkdir(exist_ok=True)
        pm.sort_values(["strategy", "group", "variant", "symbol"]).to_csv(OUT_DIR / "site_trades" / "ledger_markets.csv.gz", index=False)
        log(f"ledger: {len(pm)} variant x market rows")
    return {"end": str(end), "cells": cells}


def refresh_jobs() -> list:
    """(symbol, timeframe) pairs the nightly refresh updates: SPY, VIX, the 180 ETFs, every book market, and (9 Dec 2026) the daily
    markets and rule peers of every strategy-lab forward file (validation/forward_lab_*.json), which the nightly scoreboard simulates."""
    from .etf_trend import markets as etf_markets
    jobs = [("SPY", "1d"), ("^VIX", "1d")] + [(s, "1d") for s in etf_markets()]  # the monthly ETF trend rule's 180 ETFs
    for spec in load_book():
        tf = spec["base"]["timeframe"]
        tf = "1h" if tf == "4h" else tf  # 4h bars are built from stored 1h bars (four_hour); there is no 4h feed (KeyError before 4 Dec 2026)
        for g in spec["groups"].values():
            jobs += [(s, tf) for s in markets(g)]
    for f in sorted((ROOT / "validation").glob("forward_lab_*.json")):
        try:
            pre = json.loads(f.read_text())
            for cell in pre.get("cells", []):
                files = cell["spec_file"] if isinstance(cell["spec_file"], list) else [cell["spec_file"]]
                for sf in files:
                    spec = json.loads((ROOT / sf).read_text())
                    if spec["base"]["timeframe"] != "1d":
                        continue  # intraday lab cells use the book's own intraday markets
                    for gid in cell["group"].split("+"):
                        if gid in spec["groups"]:
                            jobs += [(s, "1d") for s in markets(spec["groups"][gid])]
                    if spec["base"]["file"].endswith(".json"):
                        base = json.loads((ROOT / spec["base"]["file"]).read_text())
                        jobs += [(str(s), "1d") for s in (base.get("entry") or {}).get("peers", []) if isinstance(s, str)]
        except Exception:
            continue
    return list(dict.fromkeys(jobs))


def refresh(log=print, pause: float = 0.6) -> int:
    """Bring every book market's bars up to date (daily, and hourly for the hourly strategies), plus SPY and VIX. Polite: one
    request at a time; failures are logged and skipped."""
    import time
    from ..data.store import BarStore
    from ..data.yahoo import YahooBars
    store, y, n = BarStore(), YahooBars(), 0
    for s, tf in refresh_jobs():
        try:
            n += store.update(s, tf, y) or 0
        except Exception as e:
            log(f"  {s} {tf}: {type(e).__name__}: {str(e)[:80]}")
            if "Too Many" in str(e):
                time.sleep(30)
        time.sleep(pause)
    return n

"""Forward test of the strategies with a positive record (validation/forward_book.json, written 22 Nov 2026 before any forward data).

Each cell is frozen: its rule (pinned by config hash) and today's variant. Trades count only when the signal bar opens on or after
forward_start; earlier bars are indicator warm-up. Before a cell reaches its trigger (100 trades) the output is progress only: trades
so far and an estimated judging date, never a win rate or expectancy (CLAUDE.md). At the trigger it is judged once against
config/objective.json. `run()` is called weekly from `python -m quantscreen.book signals --save` and stored in signals.json."""
from __future__ import annotations

import json
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
PREREG = ROOT / "validation" / "forward_book.json"
X1701 = ROOT / "validation" / "forward_x1701.json"  # round 17: opening drive after a quiet day, virtual from 2 Dec 2026
ALL = ROOT / "validation" / "forward_all.json"  # every book strategy (user's request, 23 Nov 2026), scored by scoreboard.py
TRIGGER = 100
WARM = {"1d": 500, "15m": 60, "1h": 120, "5m": 30, "4h": 120}  # calendar days of bars before the start, for indicators


def _specs(cell: dict) -> list:
    files = cell["spec_file"] if isinstance(cell["spec_file"], list) else [cell["spec_file"]]
    out = []
    for f in files:
        s = json.loads((ROOT / f).read_text())
        gids = [g for g in s["groups"] if g in cell["group"].split("+")]
        out += [(s, g) for g in gids]
    return out


def _job(a):
    from . import walkforward as W
    spec, gid, sym = a
    return W.simulate((spec, gid, sym))


def cell_trades(cell: dict, start: pd.Timestamp, now: pd.Timestamp, ex) -> pd.DataFrame:
    from . import walkforward as W
    rows = []
    for spec, gid in _specs(cell):
        W.base_cfg(spec)  # raises if the rule changed after registration
        g = dict(spec["groups"][gid])
        if spec["base"]["timeframe"] != "1d":
            g["provider"] = "yahoo"  # the forward feed (prereg: the GitHub job has no Alpaca keys)
        tf = spec["base"]["timeframe"]
        sim = dict(spec, groups={gid: g}, bars_from=str((start - pd.Timedelta(days=WARM.get(tf, 500))).date()))
        if cell.get("variant"):  # one frozen variant; without one (the wide test) every variant on the menu
            sim["only_variant"] = cell["variant"]
        rows += [r for out in ex.map(_job, [(sim, gid, s) for s in W.markets(g)], chunksize=8) for r in out]
    t = pd.DataFrame(rows)
    if t.empty:
        return t
    st = pd.to_datetime(t["signal_time"], utc=True)
    keep = (st >= start) & (pd.to_datetime(t["exit_time"], utc=True) < now)
    if cell.get("variant"):
        keep &= t["variant"] == cell["variant"]
    return t[keep].sort_values("signal_time")


FROZEN_DIR = ROOT / "backtests" / "book" / "site_trades"  # committed by the nightly job (it commits only site_trades/ and two json files)
FREEZE_KEY = ["strategy", "group", "variant", "symbol", "side", "signal_time"]
FREEZE_COLS = FREEZE_KEY + ["fill_time", "exit_time", "fill", "stop", "exit_reason", "gross_r", "net_r", "frozen_at"]


def frozen_path(pre: dict) -> Path | None:
    """Where a pre-registration's frozen closed trades live, or None if it doesn't freeze (amendment, 28 Nov 2026)."""
    return FROZEN_DIR / f"frozen_{pre['id']}.csv.gz" if pre.get("freeze_closed_trades") else None


def freeze(t: pd.DataFrame, cell: dict, path: Path | None, now: pd.Timestamp, store: dict | None = None) -> pd.DataFrame:
    """A closed forward trade, once counted, stays as it was counted (user's call, 28 Nov 2026): Yahoo revises the last session's
    bars after the close, so a re-run can drop or move a trade that was there the night before. Tonight's closed trades are merged
    with the frozen ones for this cell: a frozen trade keeps its recorded fill, exit and R; a frozen trade missing tonight is kept; a
    new trade overlapping a frozen trade's holding time on the same market, variant and side is the same trade seen on revised bars
    and is not counted again. `store` (path -> DataFrame) collects the updated table; write it with write_frozen."""
    if path is None:
        return t
    if store is not None and path in store:
        old_all = store[path]
    else:
        old_all = pd.read_csv(path, dtype={"variant": str}) if path.exists() else pd.DataFrame(columns=FREEZE_COLS)
    mine = (old_all["strategy"] == cell["strategy"]) & (old_all["group"] == cell["group"]) if len(old_all) else pd.Series([], dtype=bool)
    old = old_all[mine] if len(old_all) else old_all
    new = t.copy() if len(t) else pd.DataFrame(columns=FREEZE_COLS)
    new["strategy"], new["group"] = cell["strategy"], cell["group"]
    new["variant"] = new["variant"].fillna("").astype(str) if "variant" in new else ""
    for k in ("signal_time", "fill_time", "exit_time"):
        new[k] = pd.to_datetime(new[k], utc=True).dt.strftime("%Y-%m-%dT%H:%M:%SZ") if len(new) else new.get(k)
    if len(old):
        old = old.assign(variant=old["variant"].fillna("").astype(str))
        k_old = set(map(tuple, old[FREEZE_KEY].astype(str).to_numpy()))
        seen = new[FREEZE_KEY].astype(str).apply(tuple, axis=1).isin(k_old) if len(new) else pd.Series([], dtype=bool)
        cand = new[~seen] if len(new) else new
        if len(cand):  # drop new trades that overlap a frozen one (same trade, revised bars)
            o = old.assign(_f=pd.to_datetime(old["fill_time"], utc=True), _x=pd.to_datetime(old["exit_time"], utc=True))
            def clash(r):
                m = o[(o["variant"] == r["variant"]) & (o["symbol"].astype(str) == str(r["symbol"])) & (o["side"].astype(str) == str(r["side"]))]
                if not len(m):
                    return False
                f, x = pd.Timestamp(r["fill_time"]), pd.Timestamp(r["exit_time"])
                return bool(((m["_f"] <= x) & (m["_x"] >= f)).any())
            cand = cand[~cand.apply(clash, axis=1)]
    else:
        cand = new
    cand = cand.assign(frozen_at=str(now)[:16]) if len(cand) else cand
    add = cand[[c for c in FREEZE_COLS if c in cand]] if len(cand) else cand
    merged = pd.concat([x for x in (old, add) if len(x)], ignore_index=True) if len(old) or len(add) else pd.DataFrame(columns=FREEZE_COLS)
    if store is not None:
        rest = old_all[~mine] if len(old_all) else old_all
        parts = [x for x in (rest, merged) if len(x)]
        store[path] = pd.concat(parts, ignore_index=True) if parts else pd.DataFrame(columns=FREEZE_COLS)
    out = merged.copy()
    for k in ("gross_r", "net_r", "fill", "stop"):
        if k in out:
            out[k] = pd.to_numeric(out[k], errors="coerce")
    return out.sort_values("signal_time").reset_index(drop=True)


def write_frozen(store: dict) -> None:
    for path, df in store.items():
        path.parent.mkdir(parents=True, exist_ok=True)
        df[[c for c in FREEZE_COLS if c in df]].sort_values(["strategy", "group", "variant", "symbol", "signal_time"]).to_csv(path, index=False)


def daily_picks(t: pd.DataFrame, keep: int = 250) -> list:
    """The paper-trade log (user's request, 22 Nov 2026): on each signal day, the one trade with the best reward after costs, i.e.
    the smallest cost in R (cost / risk: the same targets, so the best cost-adjusted reward-to-risk). Days without a signal have no
    trade. Every number is the simulator's, on bars that arrived after the start."""
    if t.empty:
        return []
    ts = pd.to_datetime(t["signal_time"], utc=True)
    daily_bar = (ts.dt.hour == 0) & (ts.dt.minute == 0)  # daily bars are stamped at UTC midnight: their own date, not New York's
    t = t.assign(day=np.where(daily_bar, ts.dt.strftime("%Y-%m-%d"), ts.dt.tz_convert("America/New_York").dt.strftime("%Y-%m-%d")),
                 cost_r=(t["gross_r"] - t["net_r"]).astype(float))
    best = t.sort_values(["day", "cost_r"]).groupby("day", as_index=False).first()
    out = [{"day": r.day, "market": r.symbol, "side": r.side, "entry": round(float(r.fill), 4), "stop": round(float(r.stop), 4),
            "exit": str(r.exit_time)[:16], "exit_reason": str(r.exit_reason), "net_r": round(float(r.net_r), 3), "signals_that_day": int((t["day"] == r.day).sum())}
           for r in best.itertuples()]
    return out[-keep:]


TRADE_KEYS = ("symbol", "side", "signal_time", "fill_time", "exit_time", "fill", "stop", "exit_reason", "gross_r", "net_r")


def trade_list(t: pd.DataFrame) -> list:
    """The simulator's closed trades as plain rows (times as ISO text, prices and R rounded)."""
    def num(x):
        try:
            v = float(x)
        except (TypeError, ValueError):
            return None
        return None if np.isnan(v) else round(v, 4)

    out = []
    for r in (t.to_dict("records") if len(t) else []):
        row = {k: r.get(k) for k in TRADE_KEYS}
        for k in ("signal_time", "fill_time", "exit_time"):
            v = row[k]
            row[k] = pd.Timestamp(v).tz_convert("UTC").isoformat() if v is not None and str(v) not in ("NaT", "nan", "None") else None
        for k in ("fill", "stop", "gross_r", "net_r"):
            row[k] = num(row[k])
        if None in (row["fill"], row["net_r"], row["signal_time"]):
            continue  # nothing to copy (a trade with no fill or result); a missing stop is kept and skipped by the journal import
        s_ = row["side"]
        row["side"] = (1 if str(s_).lower() in ("long", "buy", "1") else -1) if isinstance(s_, str) else int(s_)
        row["exit_reason"] = str(row["exit_reason"])
        out.append(row)
    return out


def judge_due(pre: dict, cell: dict, n: int, days: int) -> bool:
    """When a cell gets its one judgement: at TRIGGER trades; with judge_min_signal_days in the pre-registration (forward_all amendment 2,
    25 Nov 2026) also on that many different signal days, except cells already judged under the old rule (judged_under_old_rule)."""
    if n < TRIGGER:
        return False
    need = pre.get("judge_min_signal_days")
    old = any(j["strategy"] == cell["strategy"] and j["group"] == cell["group"] for j in pre.get("judged_under_old_rule", []))
    return old or not need or days >= int(need)


def the_verdict(pre: dict, cell: dict, t: pd.DataFrame, per_month: float) -> dict:
    """The ONE judgement (judged once): a cell listed in judged_under_old_rule keeps its recorded verdict; any other cell is judged on
    its closed trades (in exit order) up to the first trade at which judge_due held, never re-judged as later trades arrive
    (fixed 26 Nov 2026: S19 stocks was being re-judged every night and turned KEPT)."""
    for j in pre.get("judged_under_old_rule", []):
        if j["strategy"] == cell["strategy"] and j["group"] == cell["group"]:
            return {"pass": j["verdict"] == "KEPT", "recorded": j["verdict"], "date": j.get("date"),
                    "note": "verdict recorded under the old rule (forward_all amendment 2); not re-judged"}
    s = t.assign(_x=pd.to_datetime(t["exit_time"], utc=True)).sort_values("_x", kind="stable")
    d = pd.to_datetime(s["signal_time"], utc=True).dt.floor("D")
    for k in range(TRIGGER, len(s) + 1):
        if judge_due(pre, cell, k, int(d.iloc[:k].nunique())):
            return judge(s.iloc[:k].drop(columns="_x"), per_month)
    return judge(s.drop(columns="_x"), per_month)


def judge(t: pd.DataFrame, per_month: float) -> dict:
    from ..edge.objective import drawdown_p95, load_objective
    from .proof import day_ci
    obj = load_objective()
    # Under 2 signal days the day-blocked interval is undefined (None): it is not above 0, so the judgement fails (the fixed rule).
    r = t["net_r"].to_numpy(float)
    lo, hi = day_ci(r, pd.to_datetime(t["signal_time"], utc=True).dt.floor("D").to_numpy(), 0.95)
    dd = drawdown_p95(r, per_month, obj["risk_pct"])
    ok = len(r) >= obj["constraints"]["min_oos_trades"] and lo is not None and lo > 0 and (dd is None or dd * obj["risk_pct"] <= obj["constraints"]["max_drawdown_pct"])
    return {"trades": int(len(r)), "net_r": round(float(r.mean()), 4), "won_pct": round(float((r > 0).mean() * 100), 1), "ci95": [None if lo is None else round(lo, 4), None if hi is None else round(hi, 4)],
            "drawdown_12m_p95_r": dd, "pass": bool(ok)}


def run(now: pd.Timestamp | None = None, workers: int = 2, log=print, prereg: Path = PREREG, paper_log: bool = True,
        trade_rows: bool = False) -> dict:
    from . import walkforward as W
    from .fairscore import fair, max_hold
    from .scoreboard import score
    pre = json.loads(Path(prereg).read_text())
    start = pd.Timestamp(pre["forward_start"], tz="UTC")
    now = now or pd.Timestamp.now(tz="UTC")
    out = {"id": pre["id"], "forward_start": pre["forward_start"], "built": str(now)[:16], "trigger": TRIGGER, "cells": []}
    fpath, fstore = frozen_path(pre), {}
    with ProcessPoolExecutor(workers, initializer=W._init, initargs=(now.isoformat(),)) as ex:
        for cell in pre["cells"]:
            try:
                t = freeze(cell_trades(cell, start, now, ex), cell, fpath, now, fstore)
            except Exception as e:
                out["cells"].append({"strategy": cell["strategy"], "group": cell["group"], "error": f"{type(e).__name__}: {str(e)[:80]}"})
                continue
            per_m = (cell.get("record_before") or {}).get("trades_per_month") or 0
            n = int(len(t))
            row = {"strategy": cell["strategy"], "group": cell["group"], "variant": cell["variant"], "trades": n, "trigger": TRIGGER,
                   "last_signal": str(t["signal_time"].max())[:10] if n else None,
                   "estimated_judging_date": str((start + pd.Timedelta(days=30.4 * TRIGGER / per_m)).date()) if per_m else None}
            picks = daily_picks(t)
            r = np.array([p["net_r"] for p in picks], float)
            row["paper"] = {"trades": len(picks), "total_r": round(float(r.sum()), 2) if len(r) else 0.0,
                            "won": int((r > 0).sum()), "note": "one trade a signal day (the best after costs); under 30 trades is too few to judge",
                            "log": picks[-60:] if paper_log else []}
            days = int(pd.to_datetime(t["signal_time"], utc=True).dt.floor("D").nunique()) if n else 0
            judged = judge_due(pre, cell, n, days)
            row["signal_days"] = days
            if n >= TRIGGER and not judged:
                row["waiting"] = f"judged at {TRIGGER} trades and {pre.get('judge_min_signal_days')} signal days: {days} days so far"
            verdict = the_verdict(pre, cell, t, per_m) if judged else None
            row["score"] = score(t, verdict)
            try:
                row["fair"] = fair(t, max_hold(cell), now)  # finished signals only; shown beside the score, decides nothing
            except Exception as e:  # information only: never let it break the scoreboard
                row["fair"] = None
                log(f"fair score {cell['strategy']} {cell['group']}: {type(e).__name__}")
            for k in ("name", "timeframe", "book_status"):
                if k in cell:
                    row[k] = cell[k]
            if judged:
                row["verdict"] = verdict
            if trade_rows:  # every closed forward trade, for the journal's virtual trades (user's request, 25 Nov 2026)
                try:
                    row["trades"] = trade_list(t)
                except Exception as e:  # never let the export break the scoreboard
                    row["trades"], row["trades_error"] = [], f"{type(e).__name__}: {str(e)[:80]}"
            out["cells"].append(row)
            log(f"forward {cell['strategy']} {cell['group']}: {n} of {TRIGGER} trades")
    write_frozen(fstore)
    if fpath is not None:
        out["frozen"] = "closed trades are frozen once counted (amendment, 28 Nov 2026)"
    return out

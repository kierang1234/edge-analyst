"""Phase 4: every Decision Card the app produces is logged and scored automatically.

Table `decision_cards` in the journal database (the online Postgres when DATABASE_URL is set, else data/journal.db), one
row per market, mode and closed 15m bar (the engine is deterministic per bar, so repeats collapse). Cards with a setup
(LONG/SHORT, or WAIT/AVOID with paper levels) are settled from later 15m bars by the backtest's own simulator, so live
and backtest results are measured the same way. scorecard() compares them; live_edge() feeds the live record back to the
engine, which turns a setup into AVOID when its last 30 settled cards lost money.
"""
from __future__ import annotations

import json
import time

import pandas as pd

ET = "America/New_York"
SCHEMA = ("CREATE TABLE IF NOT EXISTS decision_cards (id TEXT PRIMARY KEY, created_utc BIGINT, symbol TEXT, mode TEXT, action TEXT, "
          "setup_id TEXT, side TEXT, conviction TEXT, source TEXT, card TEXT, status TEXT, result TEXT)")
ROLLING = 30
_SCHEMA_DONE: set = set()
THRESHOLDS = __import__("pathlib").Path(__file__).resolve().parents[2] / "backtests" / "edge" / "demote.json"


def thresholds(run_id: str | None = None, runs: int = 4000, seed: int = 17) -> dict:
    """Phase 6: per setup, the 5th percentile of the average R of 30 trades drawn from its backtest trades (resampled). A setup
    whose last 30 live (or paper) results average below it is demoted to AVOID. Written to backtests/edge/demote.json."""
    import numpy as np
    root = THRESHOLDS.parents[2]
    run_id = run_id or json.loads((root / "config" / "edge.json").read_text())["run_id"]
    t = pd.read_csv(root / "reports" / run_id / "trades.csv")
    t["key"] = [f"{s}_ct" if str(c).lower() == "true" else s for s, c in zip(t["setup_id"], t["counter_trend"])]
    rng = np.random.default_rng(seed)
    out = {}
    for k, g in t.groupby("key"):
        r = g["net_r"].to_numpy(float)
        if len(r) >= ROLLING:
            means = rng.choice(r, (runs, ROLLING), replace=True).mean(axis=1)
            out[k] = {"p5_30": round(float(np.percentile(means, 5)), 4), "backtest_n": int(len(r)), "backtest_avg_r": round(float(r.mean()), 4)}
    THRESHOLDS.write_text(json.dumps({"run_id": run_id, "rule": f"demote when the last {ROLLING} settled results average below p5_30", "setups": out}, indent=1))
    return out


def _p5() -> dict:
    try:
        return json.loads(THRESHOLDS.read_text()).get("setups", {})
    except Exception:
        return {}


def _journal():
    from ..journal import Journal
    j = Journal()
    if j.describe() not in _SCHEMA_DONE:
        with j.conn() as c:
            c.execute(SCHEMA)
        _SCHEMA_DONE.add(j.describe())
    return j


def card_id(card: dict) -> str:
    t = pd.Timestamp(card.get("as_of_utc") or pd.Timestamp.now(tz="UTC")).floor("15min")
    return f"{card.get('ticker')}|{card.get('mode', 'trade')}|{t.isoformat()}"


def log_card(card: dict, source: str = "site") -> bool:
    """Record a card (idempotent). Never raises: tracking must not break a page or an email."""
    try:
        if not card.get("ticker") or card.get("error") or card.get("data", {}).get("status") == "replay":
            return False
        j = _journal()
        has_plan = bool(card.get("setup_id") and card.get("entry") and card.get("stop") and card.get("targets"))
        with j.conn() as c:
            c.execute("INSERT OR IGNORE INTO decision_cards (id, created_utc, symbol, mode, action, setup_id, side, conviction, source, card, status, result) "
                      "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                      (card_id(card), int(pd.Timestamp(card.get("as_of_utc")).timestamp()), card["ticker"], card.get("mode", "trade"),
                       card.get("action"), card.get("setup_id"), card.get("side"), card.get("conviction"), source,
                       json.dumps(card, default=str)[:60000], "open" if has_plan else "no plan", None))
            for a in card.get("armed") or []:  # Phase 6: armed if/then plans are settled too (paper)
                pc = armed_card(card, a)
                if pc:
                    c.execute("INSERT OR IGNORE INTO decision_cards (id, created_utc, symbol, mode, action, setup_id, side, conviction, source, card, status, result) "
                              "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                              (f"{card_id(card)}|armed|{a.get('setup_id')}|{a.get('side')}", int(pd.Timestamp(card.get("as_of_utc")).timestamp()),
                               card["ticker"], card.get("mode", "trade"), "ARMED", a.get("setup_id"), a.get("side"), "C", source,
                               json.dumps(pc, default=str)[:60000], "open", None))
        return True
    except Exception:
        return False


def armed_card(card: dict, a: dict) -> dict | None:
    """An armed plan as a settle-able paper card: entry at its trigger (stop order unless the plan says limit), its stop, all out at
    target 1 (armed plans carry one target)."""
    try:
        e, st, t1 = float(a["entry"]), float(a["stop"]), float(a["target_1"])
    except (KeyError, TypeError, ValueError):
        return None
    if not (abs(e - st) > 0 and (t1 - e) * (e - st) > 0):
        return None
    return {"ticker": card.get("ticker"), "mode": card.get("mode", "trade"), "as_of_utc": card.get("as_of_utc"), "action": "ARMED",
            "setup_id": a.get("setup_id"), "side": a.get("side"), "volatility": card.get("volatility"), "time_stop_utc": card.get("time_stop_utc"),
            "entry": {"type": a.get("entry_type") or "stop", "price": e, "zone": [e, e]}, "stop": {"price": st},
            "targets": [{"price": t1}, {"price": t1}]}


def _bars_after(symbol: str, since: pd.Timestamp) -> pd.DataFrame | None:
    from ..engine.snapshot import _shift, _yahoo, _basis
    from ..instruments import resolve
    spec = resolve(symbol)
    feed = spec.get("fut") or spec["cash"]
    df = _yahoo(feed, "60d", "15m")
    df = _shift(df, _basis(spec)) if spec.get("fut") else df
    df = df[(df.index >= since) & (df.index + pd.Timedelta(minutes=15) <= pd.Timestamp.now(tz="UTC"))]
    if spec["kind"] not in ("index", "commodity", "fx", "crypto"):
        et = df.index.tz_convert(ET)
        m = et.hour * 60 + et.minute
        df = df[(m >= 570) & (m < 960)]
    return df


def settle(limit: int = 300, log=lambda *_: None) -> int:
    """Settle open cards whose outcome is known (exit, expiry or the time stop has passed)."""
    from ..engine.decision import load_params
    from .replay import simulate
    j = _journal()
    with j.conn() as c:
        rows = c.execute("SELECT id, symbol, card FROM decision_cards WHERE status='open' ORDER BY created_utc LIMIT ?", (limit,)).fetchall()
    p = load_params()
    done, cache = 0, {}
    for r in rows:
        card = json.loads(r["card"])
        at = pd.Timestamp(card["as_of_utc"])
        try:
            if r["symbol"] not in cache:
                cache[r["symbol"]] = _bars_after(r["symbol"], at - pd.Timedelta(days=1))
            after = cache[r["symbol"]]
            after = after[after.index >= at] if after is not None else None
            if after is None or not len(after):
                continue
            ts = card.get("time_stop_utc")
            if not ts:
                a = at.tz_convert(ET)
                ts = (a.normalize() + pd.Timedelta(hours=15, minutes=45)).tz_convert("UTC").isoformat()
            card["time_stop_utc"] = ts
            if after.index[-1] < pd.Timestamp(ts) and not _exited_early(card, after, p, simulate, r["symbol"]):
                continue  # still running
            res = simulate(card, after, r["symbol"], p)
            with j.conn() as c:
                c.execute("UPDATE decision_cards SET status=?, result=? WHERE id=?",
                          ("settled" if res.get("filled") else "not filled", json.dumps(res, default=str), r["id"]))
            done += 1
        except Exception as e:
            log(f"settle {r['id']}: {type(e).__name__}: {e}")
    return done


def _exited_early(card, after, p, simulate, symbol) -> bool:
    """True if the trade already ended (stop, both targets, or expired unfilled) before the time stop."""
    res = simulate(card, after, symbol, p)
    if not res.get("filled"):
        return len(after) >= p["setups"]["entry_valid_bars"]
    return not str(res.get("exit_reason", "")).startswith("open")


def _settled() -> pd.DataFrame:
    j = _journal()
    with j.conn() as c:
        rows = c.execute("SELECT id, created_utc, symbol, action, setup_id, side, conviction, source, result FROM decision_cards "
                         "WHERE status='settled' ORDER BY created_utc").fetchall()
    out = []
    for r in rows:
        res = json.loads(r["result"] or "{}")
        out.append({**{k: r[k] for k in ("id", "created_utc", "symbol", "action", "setup_id", "side", "conviction", "source")},
                    "net_r": res.get("net_r"), "paper": r["action"] not in ("LONG", "SHORT")})
    return pd.DataFrame(out)


_LIVE: dict = {"t": 0.0, "data": {}}


def live_edge(ttl_s: int = 600, wait: bool = False) -> dict:
    """{setup_id: live_trades, live_avg_r, last_30_avg_r, status} from settled cards (paper and real calls both count:
    they're forward results of the same rules). Cached 10 minutes; empty when the database can't be reached.
    Once loaded, an expired copy is returned at once and re-read in the background (a page never waits on the journal)."""
    if time.time() - _LIVE["t"] < ttl_s:
        return _LIVE["data"]
    if _LIVE["t"] and not wait:
        if not _LIVE.get("busy"):
            import threading
            _LIVE["busy"] = True

            def bg():
                try:
                    live_edge(ttl_s, wait=True)
                finally:
                    _LIVE["busy"] = False
            threading.Thread(target=bg, daemon=True, name="live-edge").start()
        return _LIVE["data"]
    out = {}
    try:
        t = _settled()
        from .cfd_record import CFD

        def part(g):
            r = g["net_r"].dropna()
            last = r.iloc[-ROLLING:]
            return {"live_trades": int(len(r)), "live_avg_r": round(float(r.mean()), 3) if len(r) else None,
                    "last_30_avg_r": round(float(last.mean()), 3) if len(last) else None}
        for k, g in (t.groupby("setup_id") if len(t) else []):
            r = g["net_r"].dropna()
            last = r.iloc[-ROLLING:]
            p5 = (_p5().get(k) or {}).get("p5_30")
            below = len(r) >= ROLLING and p5 is not None and float(last.mean()) < p5
            out[k] = {"live_trades": int(len(r)), "live_avg_r": round(float(r.mean()), 3) if len(r) else None,
                      "last_30_avg_r": round(float(last.mean()), 3) if len(last) else None, "demote_below": p5,
                      "status": "avoid" if len(r) >= ROLLING and (float(last.mean()) < 0 or below) else None,
                      "why": (f"last {ROLLING} average {float(last.mean()):+.3f}R is below the backtest's 5th percentile ({p5:+.3f}R)" if below else
                              f"lost money over the last {ROLLING}" if len(r) >= ROLLING and float(last.mean()) < 0 else None),
                      # 1 Dec 2026: CFD-market cards apart from single stocks (the engine judges CFD markets on these)
                      "by_group": {"cfd": part(g[g["symbol"].isin(CFD)]), "stock": part(g[~g["symbol"].isin(CFD)])}}
    except Exception:
        pass
    _LIVE.update(t=time.time(), data=out)
    return out


def scorecard() -> dict:
    from ..engine.decision import load_edge
    bt = (load_edge(merge_live=False).get("setups") or {})
    t = _settled()
    rows = []
    for k, g in (t.groupby("setup_id") if len(t) else []):
        r = g["net_r"].dropna()
        b = bt.get(k) or {}
        last30 = float(r.iloc[-ROLLING:].mean()) if len(r) else None
        p5 = (_p5().get(k) or {}).get("p5_30")
        status = (f"downgraded to AVOID: last 30 below the backtest's 5th percentile ({p5:+.3f}R)" if len(r) >= ROLLING and p5 is not None and last30 < p5 else
                  "downgraded to AVOID: lost money over the last 30 settled cards" if len(r) >= ROLLING and last30 < 0 else
                  "below the backtest" if b.get("oos_avg_r") is not None and len(r) >= ROLLING and last30 < b["oos_avg_r"] else
                  f"{len(r)} of {ROLLING} needed to judge" if len(r) < ROLLING else "in line with the backtest")
        rows.append({"setup": k, "n": int(len(r)), "avg_r": round(float(r.mean()), 3) if len(r) else None,
                     "rolling_20": round(float(r.iloc[-20:].mean()), 3) if len(r) else None,
                     "rolling_50": round(float(r.iloc[-50:].mean()), 3) if len(r) else None,
                     "paper_share": round(float(g["paper"].mean()), 2), "backtest_avg_r": b.get("oos_avg_r"), "status": status})
    by_conv = [{"key": k, "n": int(len(g)), "avg_r": round(float(g["net_r"].mean()), 3)} for k, g in t.groupby("conviction")] if len(t) else []
    by_sym = [{"key": k, "n": int(len(g)), "avg_r": round(float(g["net_r"].mean()), 3)} for k, g in t.groupby("symbol")] if len(t) else []
    return {"setups": sorted(rows, key=lambda x: -x["n"]), "by_conviction": by_conv, "by_ticker": by_sym, "settled": int(len(t)),
            "note": "Settled from later 15m bars with the backtest's own simulator, after estimated costs. Most cards are paper (WAIT with levels) "
                    "until a setup proves an edge; they still measure the rules forward."}


def tick(universe: str = "core", log=print, budget_s: int = 600) -> dict:
    """The scheduled job: log a card for every market in the universe, then settle what can be settled."""
    from ..engine import analyze
    from .data import UNIVERSES
    t0, logged, cards = time.time(), 0, []
    for sym in UNIVERSES[universe]:
        if time.time() - t0 > budget_s:
            break
        try:
            c = analyze(sym, "trade")
            cards.append(c)
            logged += log_card(c, "scanner")
        except Exception as e:
            log(f"track {sym}: {type(e).__name__}: {str(e)[:80]}")
    settled = settle(log=log) if time.time() - t0 < budget_s else 0
    return {"logged": logged, "settled": settled, "seconds": round(time.time() - t0), "cards": cards}

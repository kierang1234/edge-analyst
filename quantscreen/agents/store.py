"""Every review, logged: table agent_reviews in the online journal (Neon Postgres, free; DATABASE_URL), else data/agent_reviews.db.

Each review is settled later from completed 15m bars on the same feed the setup used, with the journal's own rules
(journal.settle.settle_plan: next-bar fills, stop first, half off at T1, flat by 21:00 UK, cost in R). The user's real result on a
setup they took can be added with `python -m quantscreen.agents outcome KEY R`."""
from __future__ import annotations

import json
import time
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
LOCAL = ROOT / "data" / "agent_reviews.db"
SCHEMA = """CREATE TABLE IF NOT EXISTS agent_reviews (key TEXT PRIMARY KEY, created_utc BIGINT, market TEXT, strategy TEXT, side TEXT,
 status TEXT, rr REAL, score REAL, verdict TEXT, gate_pass INTEGER, shadow INTEGER, model TEXT, calls INTEGER, body TEXT,
 settled_utc BIGINT, triggered INTEGER, result_r REAL, exit_reason TEXT, mine_r REAL)"""


def connect(path: Path | str | None = None):
    """A one-use connection (use it in `with`)."""
    if path is None:
        try:
            from ..journal.db import _PgConn, database_url
            url = database_url()
            if url:
                c = _PgConn(url)
                c.execute(SCHEMA)
                return c
        except Exception:
            pass
        path = LOCAL
    from ..journal.db import _SqliteConn
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    c = _SqliteConn(Path(path))
    c.execute(SCHEMA)
    return c


def _row(r) -> dict:
    return dict(r) if not isinstance(r, dict) else r


def reviewed_keys(since_days: int = 4, path=None) -> set:
    with connect(path) as c:
        rows = c.execute("SELECT key FROM agent_reviews WHERE created_utc > ?", (int(time.time()) - since_days * 86400,)).fetchall()
    return {_row(r)["key"] for r in rows}


def save(setup: dict, evidence: dict, review: dict, gate: dict, cfg: dict, path=None) -> None:
    final = review.get("final") or {}
    body = json.dumps({"evidence": evidence, "review": review, "gate": gate, "plan": plan_for(setup)}, default=str)
    with connect(path) as c:
        c.execute("""INSERT INTO agent_reviews (key, created_utc, market, strategy, side, status, rr, score, verdict, gate_pass, shadow,
                     model, calls, body) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?) ON CONFLICT (key) DO NOTHING""",
                  (setup["key"], int(time.time()), setup.get("market"), setup.get("strategy"), setup.get("side"), setup.get("status"),
                   evidence.get("rr_after_costs"), final.get("score"), final.get("verdict") or "UNREVIEWED",
                   None if gate.get("pass") is None else int(bool(gate["pass"])), int(bool(cfg.get("shadow"))),
                   ",".join(review.get("models") or []) or None, review.get("calls"), body))


def plan_for(setup: dict, now: pd.Timestamp | None = None) -> dict | None:
    """The setup's own levels as a journal plan, for settling (None when it has no entry / stop / target)."""
    e, s, t1 = setup.get("entry"), setup.get("stop"), setup.get("t1")
    if e is None or s is None or t1 is None or e == s:
        return None
    now = now or pd.Timestamp.now(tz="UTC")
    order = str(setup.get("order") or "").lower()
    kind = "stop" if " stop " in f" {order} " else "limit" if "limit" in order else "market"
    side = str(setup.get("side") or "").upper()
    close_uk = pd.Timestamp(now.tz_convert("Europe/London").date()).tz_localize("Europe/London") + pd.Timedelta(hours=21)
    cost_r = float(setup.get("cost_r") or 0.0)
    return {"created_utc": int(now.timestamp()), "settle_tf": "15m", "direction": "long" if side in ("LONG", "BUY") else "short",
            "entry": float(e), "stop": float(s), "tp1": float(t1), "tp2": None if setup.get("t2") is None else float(setup["t2"]),
            "scale_half": 1 if setup.get("t2") is not None else 0, "entry_type": kind, "trigger_window_bars": 8,
            "max_hold_bars": 40, "exit_by_utc": int(close_uk.tz_convert("UTC").timestamp()), "cost_points": cost_r * abs(float(e) - float(s))}


def settle(path=None, fetch=None, log=print) -> int:
    """Settle open reviews older than their 21:00 UK close-out. fetch(symbol) -> completed 15m bars (default: the engine snapshot's)."""
    from ..journal.settle import settle_plan
    if fetch is None:
        def fetch(sym):
            from ..engine.snapshot import build_snapshot
            return build_snapshot(sym, "trade")["bars"]["15m"]
    now = int(time.time())
    with connect(path) as c:
        rows = [_row(r) for r in c.execute("SELECT key, market, body FROM agent_reviews WHERE settled_utc IS NULL").fetchall()]
    bars, done = {}, 0
    for r in rows:
        b = json.loads(r["body"])
        plan = b.get("plan")
        sym = (b.get("evidence") or {}).get("setup", {}).get("symbol") or r["market"]
        if plan is None or plan["exit_by_utc"] > now:
            if plan is None:
                _finish(path, r["key"], None, None, "no plan")
                done += 1
            continue
        try:
            if sym not in bars:
                bars[sym] = fetch(sym)
            df = bars[sym]
        except Exception as e:  # noqa: BLE001
            log(f"agents: no bars for {sym}: {type(e).__name__}")
            continue
        near = df[df.index <= pd.Timestamp(plan["created_utc"], unit="s", tz="UTC")]
        if len(near) and abs(near["Close"].iloc[-1] / plan["entry"] - 1) > 0.03:  # the setup's prices are on another basis (e.g. a CFD)
            _finish(path, r["key"], None, None, "price basis differs from the feed: not settled")
            done += 1
            continue
        res = settle_plan(plan, df[["Open", "High", "Low", "Close"]])
        if res is None:
            continue
        _finish(path, r["key"], res.get("triggered", 0), res.get("realised_r"), res.get("exit_reason"))
        done += 1
    return done


def _finish(path, key, triggered, r, reason) -> None:
    with connect(path) as c:
        c.execute("UPDATE agent_reviews SET settled_utc = ?, triggered = ?, result_r = ?, exit_reason = ? WHERE key = ?",
                  (int(time.time()), triggered, r, reason, key))


def record_outcome(key: str, r: float, path=None) -> bool:
    """The user's real result on a setup they took (R after costs), by review key or its tracking-code prefix."""
    with connect(path) as c:
        cur = c.execute("UPDATE agent_reviews SET mine_r = ? WHERE key = ?", (float(r), key))
        return (cur.rowcount or 0) > 0


def load(path=None) -> pd.DataFrame:
    with connect(path) as c:
        rows = [_row(r) for r in c.execute("SELECT key, created_utc, market, strategy, side, status, rr, score, verdict, gate_pass, shadow, "
                                           "model, calls, settled_utc, triggered, result_r, exit_reason, mine_r FROM agent_reviews").fetchall()]
    return pd.DataFrame(rows)


def gates(keys: list, path=None) -> dict:
    """{key: stored review summary} for setups reviewed in an earlier run (so the gate holds across the 15-minute runs)."""
    if not keys:
        return {}
    out = {}
    with connect(path) as c:
        for k in keys:
            r = c.execute("SELECT score, verdict, gate_pass FROM agent_reviews WHERE key = ?", (k,)).fetchone()
            if r:
                r = _row(r)
                gp = r["gate_pass"]
                out[k] = {"status": "reviewed" if r["verdict"] != "UNREVIEWED" else "unreviewed", "score": r["score"],
                          "verdict": r["verdict"], "gate": {"pass": None if gp is None else bool(gp),
                                                             "label": "unreviewed" if gp is None else "passed" if gp else "held back"}}
    return out

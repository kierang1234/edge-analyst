"""What's working: every settled system virtual trade, split by strategy and by type of trade (user's request, 10 Dec 2026: "keep track
of what strategies and types of trades are working").

Sources: the live scanner and forward tests (journal source 'paper'), scan cards ('scan'), trade-dashboard plans ('dashboard'), quality
alerts ('alert') and the old forward plans ('forward'). The user's own trades are counted apart. Filled trades only, R after costs.

Groups: family, strategy, side, market, entry type, New York time of the fill, and the last 30 days. Each group's interval is clustered by
exit day. Labels, fixed here before any figure was seen:
  under 30 trades            TOO FEW TO JUDGE
  strict lower bound > 0     WORKING          (the lower bound at 1 - 0.05/N, N = groups with 30+ trades: allows for how many we checked)
  95% lower bound > 0        POSITIVE, COULD BE LUCK
  average > 0                POSITIVE, NOT CLEAR
  95% upper bound < 0        NOT WORKING
  otherwise                  LOSING, NOT CLEAR
WORKING here is a live-results flag, never a proof or a trade call: each strategy is judged by its own registered rules.

Built by the 15-minute GitHub job once an hour (live_scan.every_15) and saved to the online journal (live_scan ids 'working' and
'working_history', one row a day), so the website only reads it."""
from __future__ import annotations

import json
import time

import numpy as np
import pandas as pd
from statistics import NormalDist

SYSTEM = ("paper", "scan", "dashboard", "alert", "forward")
MINE = ("manual", "import")
FAMILIES = {"fwd": "Forward tests (strategy book, frozen)", "live": "Live scanner setups", "rb": "Your rulebook (U17, H1)",
            "res": "Research strategies", "cal": "Calendar strategies", "best": "Best strategies (daily)", "short": "Short-term daily trial",
            "uict": "Your ICT model (live test)", "scan": "Scan cards", "dash": "Trade-dashboard plans", "alert": "Quality alerts (e-mailed)",
            "forward": "Older forward plans"}
MIN_N = 30
LABELS = ("WORKING", "POSITIVE, COULD BE LUCK", "POSITIVE, NOT CLEAR", "LOSING, NOT CLEAR", "NOT WORKING", "TOO FEW TO JUDGE")
NOTE = ("Every settled virtual trade the system logged (filled only, R after Trading 212 cost estimates), split by strategy and by type of "
        "trade. Past results, not a forecast. WORKING = the average stays above 0R even after allowing for how many groups are checked; it "
        "is a flag to watch, never a proof or a trade call (each strategy is judged by its own registered rules). Under 30 trades: too few.")


def family(p: dict) -> str:
    src = str(p.get("source") or "")
    if src in ("scan", "alert", "forward"):
        return src
    if src == "dashboard":
        return "dash"
    return str(p.get("setup_id") or "").split(".")[0] or src


def ny_slot(ts) -> str:
    if ts is None or pd.isna(ts):
        return "unknown"
    t = pd.Timestamp(int(ts), unit="s", tz="UTC").tz_convert("America/New_York")
    m = t.hour * 60 + t.minute
    if t.dayofweek >= 5:
        return "weekend"
    for lo, hi, name in ((0, 570, "before the US open"), (570, 630, "US open, first hour (09:30-10:30 NY)"),
                         (630, 720, "US morning (10:30-12:00 NY)"), (720, 840, "US midday (12:00-14:00 NY)"),
                         (840, 960, "US afternoon (14:00-16:00 NY)")):
        if lo <= m < hi:
            return name
    return "after the US close"


def stats(r: np.ndarray, days: np.ndarray, z_strict: float) -> dict:
    r = np.asarray(r, float)
    n = len(r)
    if not n:
        return {"n": 0}
    m = float(r.mean())
    out = {"n": n, "won_pct": round(100 * float((r > 0).mean()), 1), "avg_r": round(m, 3), "total_r": round(float(r.sum()), 2)}
    if n >= 2:
        s = pd.Series(r - m).groupby(np.asarray(days)).sum().to_numpy()
        se = float(np.sqrt((s ** 2).sum())) / n
        out.update(ci95=[round(m - 1.96 * se, 3), round(m + 1.96 * se, 3)], strict_lo=round(m - z_strict * se, 3))
    if n < MIN_N:
        lab = LABELS[5]
    elif out.get("strict_lo", -1) > 0:
        lab = LABELS[0]
    elif out["ci95"][0] > 0:
        lab = LABELS[1]
    elif m > 0:
        lab = LABELS[2]
    elif out["ci95"][1] < 0:
        lab = LABELS[4]
    else:
        lab = LABELS[3]
    out["label"] = lab
    return out


def build(plans: list, now: pd.Timestamp | None = None) -> dict:
    now = now or pd.Timestamp.now(tz="UTC")
    rows = [p for p in plans if p.get("status") == "settled" and p.get("triggered") == 1 and p.get("realised_r") is not None]
    sys_ = pd.DataFrame([p for p in rows if p.get("source") in SYSTEM])
    mine = [float(p["realised_r"]) for p in rows if p.get("source") in MINE]
    out = {"built": str(now.tz_convert("Europe/London"))[:16], "note": NOTE, "groups": {}, "your_trades": None}
    if mine:
        out["your_trades"] = {"n": len(mine), "avg_r": round(float(np.mean(mine)), 3), "total_r": round(float(np.sum(mine)), 2),
                              "note": "Your own logged trades, for comparison (far too few to judge under 30)."}
    if sys_.empty:
        out["total"] = {"n": 0}
        return out
    sys_["realised_r"] = sys_["realised_r"].astype(float)
    sys_["fam"] = [family(p) for p in sys_.to_dict("records")]
    exit_ts = sys_["exit_utc"].fillna(sys_["settled_utc"]).fillna(sys_["created_utc"]).astype("int64")
    sys_["day"] = pd.to_datetime(exit_ts, unit="s").dt.date.astype(str)
    sys_["side"] = sys_["direction"].map({"long": "Long", "short": "Short"}).fillna("?")
    sys_["etype"] = sys_["entry_type"].fillna("?").replace({"simulated": "simulated fill (forward test)"})
    sys_["slot"] = [ny_slot(t if t is not None and not pd.isna(t) else c) for t, c in zip(sys_["trigger_utc"], sys_["created_utc"])]
    recent = sys_[exit_ts >= int((now - pd.Timedelta(days=30)).timestamp())]
    dims = {"family": ("fam", sys_), "strategy": ("setup_id", sys_), "side": ("side", sys_), "market": ("market", sys_),
            "entry": ("etype", sys_), "time": ("slot", sys_), "family_30d": ("fam", recent)}
    big = sum(int((d[col].value_counts() >= MIN_N).sum()) for col, d in dims.values())
    z = float(NormalDist().inv_cdf(1 - 0.05 / max(1, big)))
    out["checked_groups"] = big
    out["z_strict"] = round(z, 2)
    out["total"] = stats(sys_["realised_r"].to_numpy(), sys_["day"].to_numpy(), z)
    for name, (col, d) in dims.items():
        g = [{"group": FAMILIES.get(k, k) if col == "fam" else str(k), **stats(x["realised_r"].to_numpy(), x["day"].to_numpy(), z)}
             for k, x in d.groupby(col)]
        out["groups"][name] = sorted(g, key=lambda x: (x["n"] < MIN_N, -(x.get("avg_r") or 0)))
    out["working"] = [{"dimension": k, **x} for k, v in out["groups"].items() for x in v if x.get("label") == LABELS[0]]
    return out


def history_row(out: dict) -> dict:
    """One line a day: overall, each family's figures and every group flagged WORKING."""
    return {"date": out["built"][:10], "total": out.get("total"),
            "families": {x["group"]: [x["n"], x.get("avg_r"), x.get("label")] for x in out["groups"].get("family", [])},
            "working": [f"{x['dimension']}: {x['group']}" for x in out.get("working", [])]}


def _db():
    from .live_scan import _db as db
    return db()


def _put(c, key: str, body: dict) -> None:
    c.execute("INSERT INTO live_scan (id, built_utc, body) VALUES (?, ?, ?) ON CONFLICT (id) DO UPDATE SET built_utc = EXCLUDED.built_utc, "
              "body = EXCLUDED.body", (key, int(time.time()), json.dumps(body, default=str)))


def _get(c, key: str):
    rows = c.execute("SELECT built_utc, body FROM live_scan WHERE id = ?", (key,)).fetchall()
    if not rows:
        return None
    r = rows[0]
    return json.loads(r["body"] if isinstance(r, dict) else r[1])


def refresh(log=print) -> dict | None:
    from ..journal import Journal
    c = _db()
    if c is None:
        return None
    out = build(Journal().plans(limit=200000, light=True))
    with c:
        hist = (_get(c, "working_history") or {}).get("days", [])
        row = history_row(out)
        hist = [h for h in hist if h.get("date") != row["date"]] + [row]
        _put(c, "working", out)
        _put(c, "working_history", {"days": hist[-400:]})
    log(f"what's working: {out['total'].get('n')} settled virtual trades, {len(out.get('working', []))} groups flagged WORKING")
    return out


def load() -> dict:
    try:
        c = _db()
        if c is not None:
            with c:
                out = _get(c, "working")
                hist = _get(c, "working_history")
            if out:
                out["history"] = (hist or {}).get("days", [])[-60:]
                return out
    except Exception:
        pass
    return {"note": NOTE, "groups": {}, "unavailable": True}


if __name__ == "__main__":
    from ..journal import Journal
    o = build(Journal().plans(limit=200000, light=True))
    print("total", o["total"], "checked", o.get("checked_groups"), "z", o.get("z_strict"))
    for dim in ("family", "side", "entry", "time", "family_30d"):
        print("==", dim)
        for x in o["groups"].get(dim, []):
            print(f"  {x['group'][:45]:45} n={x['n']:5} avg={x.get('avg_r')} won={x.get('won_pct')} ci={x.get('ci95')} {x.get('label')}")
    print("== strategies with 30+")
    for x in o["groups"]["strategy"]:
        if x["n"] >= MIN_N:
            print(f"  {x['group'][:45]:45} n={x['n']:5} avg={x.get('avg_r')} ci={x.get('ci95')} {x.get('label')}")
    print("WORKING:", o.get("working"))

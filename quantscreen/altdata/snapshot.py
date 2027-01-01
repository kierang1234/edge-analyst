"""A compact, committed copy of the alt data for the website (Render has no data/altdata.db).

`python -m quantscreen.altdata snapshot` writes backtests/altdata/snapshot.json: upcoming scheduled events,
recent insider / congress filings and contracts (by PUBLIC date), and the event-study results. The site
shows its as-of time; refresh it on the Mac, commit, push and deploy."""
from __future__ import annotations

import json
import time
from pathlib import Path

import pandas as pd

from .store import AltStore

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "backtests" / "altdata" / "snapshot.json"
RUNS = ROOT / "backtests" / "runs"
EVENT_SETUPS = ("insider_buy_follow", "congress_buy_follow", "pelosi_follow", "gov_contract_follow")


def _clean(df: pd.DataFrame) -> list:
    return json.loads(df.to_json(orient="records", date_format="iso")) if len(df) else []


def _insider_rows(ins: pd.DataFrame, lo: str) -> pd.DataFrame:
    """Every purchase, and sales of $1M+ (routine plan sales are many and small), newest first."""
    from .insider_live import without_covered
    ins = without_covered(ins)
    ins = ins[(ins["filing_date"] >= lo) & ((ins["code"] == "P") | (pd.to_numeric(ins["value"], errors="coerce") >= 1e6))]
    return ins.sort_values(["filing_date", "value"], ascending=[False, False])


def with_live(d: dict, saved: pd.DataFrame, now: pd.Timestamp | None = None) -> dict:
    """The snapshot with the daily Form 4 file merged in: that file is newer than the twice-weekly snapshot."""
    if not len(saved):
        return d
    now = now or pd.Timestamp.now(tz="UTC")
    lo = (now - pd.Timedelta(days=180)).strftime("%Y-%m-%d")
    both = pd.concat([saved, pd.DataFrame(d.get("insider") or [], columns=saved.columns)], ignore_index=True)
    both = both.drop_duplicates(["accession", "trans_sk"], keep="last")
    # a covered filing whose quarterly rows are all small sales isn't in the snapshot, but its live rows are small too: dropped below
    return {**d, "insider": _clean(_insider_rows(both, lo))}


def _studies() -> list:
    out = []
    for s in EVENT_SETUPS:
        runs = sorted((RUNS / s).glob(f"{s}-*/result.json"))
        if not runs:
            continue
        r = json.loads(runs[-1].read_text())
        ns = r.get("net_shares") or {}
        out.append({"setup": s, "hypothesis": r.get("hypothesis"), "trades": r.get("trades", 0),
                    "events": r.get("events"), "win_rate": ns.get("win_rate"), "expectancy": ns.get("expectancy"),
                    "random_mean": (r.get("random") or {}).get("net_shares_mean"),
                    "pctl_vs_random": (r.get("random") or {}).get("pctl_net_shares"), "run_at": r.get("run_at")})
    return out


def build(store: AltStore | None = None, now: pd.Timestamp | None = None, days_back: int = 180, days_ahead: int = 120) -> dict:
    store = store or AltStore()
    now = now or pd.Timestamp.now(tz="UTC")
    lo, lo_c = (now - pd.Timedelta(days=days_back)).strftime("%Y-%m-%d"), (now - pd.Timedelta(days=365)).strftime("%Y-%m-%d")
    ev = store.load("events")
    if len(ev):
        ts = pd.to_datetime(ev["ts_utc"], utc=True)
        ev = ev[(ts >= now - pd.Timedelta(days=2)) & (ts <= now + pd.Timedelta(days=days_ahead))].sort_values("ts_utc")
    ins = store.load("insider", "filing_date >= ?", (lo,))
    ins = _insider_rows(ins, lo) if len(ins) else ins
    cg = store.load("congress", "filing_date >= ?", (lo,))
    cg = cg.sort_values(["filing_date", "doc_id", "line"], ascending=[False, True, True]) if len(cg) else cg
    ct = store.load("contracts", "public_date >= ? AND public_date <= ?", (lo_c, now.strftime("%Y-%m-%d")))
    ct = ct.sort_values("public_date", ascending=False) if len(ct) else ct
    log = store.fetch_log()
    last = {f: (pd.Timestamp(int(g["fetched_at"].max()), unit="s", tz="UTC").isoformat() if len(g) else None)
            for f, g in log.groupby("feed")} if len(log) else {}
    return {"generated_at": now.isoformat(), "fetched": last, "events": _clean(ev.drop(columns=[], errors="ignore")),
            "insider": _clean(ins), "congress": _clean(cg), "contracts": _clean(ct), "studies": _studies(),
            "notes": {"public_date": "Filings are listed by the date they became public. Insider trades are filed within "
                                     "2 business days; members of Congress have up to 45 days.",
                      "not_validated": "None of these filings is a trading signal. The event setups built on them are "
                                       "in-sample only and not approved (EVENTS.md); the answer stays \"no trade\".",
                      "survivorship": "Stocks: today's Nasdaq-100 list.",
                      "gaps": "House: electronic filings only (scanned paper filings skipped). Senate: not fetched. "
                              "Contracts: $10M+ obligations; public date assumed (+90 days Defense, +5 others)."}}


def write(store: AltStore | None = None, path: Path | None = None) -> Path:
    path = path or OUT
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(build(store), separators=(",", ":")) + "\n")
    return path


def load_for_site(store_path: Path | None = None, committed: Path | None = None) -> dict:
    """The live local database when it has data (the Mac) and isn't older than the committed snapshot, else that snapshot (Render).
    The cloud refreshes the snapshot twice a week; the Mac's database can be weeks behind (found 1 Jan 2027: no jobs or CPI dates)."""
    from .insider_live import SAVED, read_saved
    from .store import DB_PATH
    db = Path(store_path or DB_PATH)
    f = Path(committed or OUT)
    if db.exists():
        st = AltStore(db)
        if len(st.load("events")):
            d = build(st)
            theirs = (json.loads(f.read_text()).get("fetched") or {}).get("calendar") if f.exists() else None
            if not theirs or theirs <= ((d.get("fetched") or {}).get("calendar") or ""):
                d = with_live(d, read_saved())
                d["source"] = "local database"
                return d
    if not f.exists():
        return {}
    key = (str(f), f.stat().st_mtime, SAVED.stat().st_mtime if SAVED.exists() else None)
    if _PARSED.get("key") != key:  # 1.3 MB: parse once per file version, not on every page build
        d = with_live(json.loads(f.read_text()), read_saved())
        d["source"] = "snapshot"
        _PARSED.update(key=key, data=d)
    return _PARSED["data"]


_PARSED: dict = {}

"""Stage 6: the scanner page's data. No network."""
import json
from pathlib import Path

import pandas as pd
import pytest

from quantscreen.journal import Journal
from quantscreen.scanner import choices as C
from quantscreen.scanner import status as ST
from quantscreen.scanner.store import AlertStore

ROOT = Path(__file__).resolve().parents[1]
CFG = json.loads((ROOT / "research/live_scanner/prereg.json").read_text())
TESTED = {"n": 132, "avg_r": -.113, "win": .33, "period": "2024-2026"}
T = lambda s: pd.Timestamp(s, tz="America/New_York").tz_convert("UTC")
OPEN = T("2026-12-01 11:00")


def body(at=OPEN, ok=(True, True, True), **k):
    return {"provider": "x", "connected": True, "drops": 0, "emails": True, "errors": 0, "stopped": False, "at_utc": at.isoformat(),
            "markets": [{"market": m, "ok": o, "why": "live" if o else "no fresh price", "price": 1.0, "price_utc": None, "candle_utc": None, "scanned_utc": None} for m, o in zip(("US100", "GOLD", "OIL"), ok)], **k}


def test_states():
    s = lambda b, now=OPEN: ST.state(b, now)[0]
    assert s(body()) == "live" and s(None) == "never" and s(body(stopped=True)) == "offline"
    assert s(body(), OPEN + pd.Timedelta(minutes=2)) == "live" and s(body(), OPEN + pd.Timedelta(minutes=4)) == "offline"
    assert s(body(ok=(True, False, True))) == "warning" and "Gold" in ST.state(body(ok=(True, False, True)), OPEN)[1]
    assert s(body(ok=(False,) * 3)) == "warning" and s(body(connected=False)) == "warning"
    for closed in ("2026-12-01 09:29", "2026-12-01 16:00", "2026-12-05 11:00", "2026-12-24 13:00", "2026-12-25 11:00"):
        assert s(body(), T(closed)) == "closed", closed
    assert ST.next_open(T("2026-12-24 14:00")) == T("2026-12-28 09:30") and ST.next_open(T("2026-12-01 08:00")) == T("2026-12-01 09:30")


def alert(n, **k):
    return {"id": f"US100|long|{n}", "day": "2026-12-01", "market": "US100", "side": 1, "strategy": "sweep", "tf": "15m", "rule": "B", "state": "WATCH", "reason": "", "sent": True,
            "known_utc": T("2026-12-01 10:30").isoformat(), "watch_utc": None, "entry_utc": None, "end_utc": None,
            "payload": {"entry": 99, "stop": 98, "target": 102, "categories": ["sweep"], "r_after_cost": 2.9, "expires_utc": T("2026-12-01 12:30").isoformat()}, **k}


@pytest.fixture
def journal(tmp_path, monkeypatch):
    monkeypatch.setattr(C, "_secret", lambda: b"test-only")
    s, j = AlertStore(tmp_path / "a.db"), Journal(tmp_path / "j.db")
    for a in (alert(1), alert(2, state="ENTRY", outcome="won", r=2.8, exit_utc=OPEN.isoformat(), result={"why": "target reached"}), alert(3, state="NOT SENT", sent=False, reason="news: FOMC"),
              alert(4, state="CANCELLED", reason="expired")):
        s.save(a)
    s.copy_online(j)
    ST.publish(body(), j)
    C.record(C.code("US100|long|1"), "skip", "my private reason", j)
    return j


def test_public_page_never_shows_the_users_choices_or_links(journal):
    d = ST.load(CFG, TESTED, False, journal, OPEN)
    txt = json.dumps(d)
    assert "private" not in txt and "/scanner/" not in txt and "choice" not in txt and "skip" not in txt.lower()
    assert [a["state"] for a in d["active"]] == ["WATCH"] and len(d["recent"]) == 3 and d["held"][0]["reason"] == "news: FOMC"
    assert d["total"]["n"] == 1 and len(d["strategies"]) == 6 and all(x["status"] == "Experimental" for x in d["strategies"])


def test_owner_sees_choices_and_can_answer(journal):
    d = ST.load(CFG, TESTED, True, journal, OPEN)
    assert d["active"][0]["choice"] == {"choice": "skip", "reason": "my private reason"} and d["active"][0]["link"].startswith("/scanner/")
    assert [a["link"] is None for a in d["recent"] if a["state"] != "WATCH"] == [True, True]           # finished or cancelled: nothing to answer


def test_expired_watch_is_not_active_and_nothing_means_nothing(journal, tmp_path):
    assert ST.load(CFG, TESTED, False, journal, T("2026-12-01 12:31"))["active"] == []
    d = ST.load(CFG, TESTED, False, Journal(tmp_path / "empty.db"), OPEN)
    assert d["state"] == "never" and d["active"] == d["recent"] == [] and d["total"] == {"n": 0}


def test_publish_keeps_one_row_and_a_failure_does_not_stop_the_scanner(journal):
    from quantscreen.scanner.__main__ import Runner
    ST.publish(body(stopped=True), journal)
    assert ST._read(journal)["stopped"] is True
    logs = []
    r = Runner.__new__(Runner)
    r.publish, r.log = (lambda b: 1 / 0), logs.append
    r.svc = r.scanned = r.send = r.errors = None
    r.cfg = {"markets": {}}
    r.tell()
    assert logs and "Status waits" in logs[0]

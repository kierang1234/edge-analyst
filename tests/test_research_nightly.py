"""22 Dec 2026: the nightly research step crashed on a date window, and yesterday's triggers stayed on the Scan page."""
import json

import pandas as pd

from quantscreen import setuplist as SL
from research.forward import scheduled_callouts


def test_callouts_never_crash_on_any_date():
    for d in pd.date_range("2026-12-01", "2027-08-31"):
        scheduled_callouts(d)
    c = scheduled_callouts(pd.Timestamp("2026-12-22"))  # crashed: the 70-day window ended on 2 March
    assert c[0]["strategy"] == "E24" and "2026-12-30" in c[0]["entry"]


def test_triggers_of_a_finished_session_are_not_setups(tmp_path, monkeypatch):
    f = tmp_path / "backtests" / "research" / "premarket.json"
    f.parent.mkdir(parents=True)
    f.write_text(json.dumps({"for_session": "2026-12-21", "markets": [{"market": "US100", "setups": [
        {"id": "N3", "name": "Turnaround Tuesday", "timeframe": "daily", "trigger": "t", "entry": "e", "stop": "s", "targets": "x"}]}]}))
    monkeypatch.setattr(SL, "ROOT", tmp_path)
    monkeypatch.setattr(SL, "_daily_plan", lambda s, m: None)
    assert len(SL.research_setups(pd.Timestamp("2026-12-21 20:59", tz="UTC"))) == 1   # before the 16:00 New York close
    assert SL.research_setups(pd.Timestamp("2026-12-21 21:00", tz="UTC")) == []
    assert SL.research_setups(pd.Timestamp("2026-12-22 11:00", tz="UTC")) == []

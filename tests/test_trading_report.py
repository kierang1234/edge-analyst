import json

import pandas as pd

from quantscreen.book import trading_report as T


def test_not_ready_until_every_check_passes():
    row = {"verdict": "CONSISTENT"}
    assert T.readiness(row, None)["passed"] == 1
    assert not T.readiness(row, (29, 5.0, False))["ready"]
    assert not T.readiness(row, (150, 20.0, False))["ready"]
    assert T.readiness(row, (150, 20.0, True))["ready"]
    assert not T.readiness({"verdict": "PROMISING, NOT CONFIRMED"}, (150, 20.0, True))["ready"]


def test_next_pre_holiday_around_new_year():
    assert T.next_pre_holiday(pd.Timestamp("2026-12-24")) == {"entry": "2026-12-30", "exit": "2026-12-31"}


def test_report_builds_without_the_journal():
    s = json.loads((T.ROOT / "backtests" / "book" / "signals.json").read_text())
    d = T.build(s, None, day=pd.Timestamp("2026-12-24"))
    assert d["best"] and d["held"] and d["virtual"] is None
    md = T.markdown(d)
    assert "no trade" in md and "unavailable" in md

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


def test_a_positive_average_alone_never_passes_the_judgement(monkeypatch):
    """The forward tests' 'VALIDATED' means positive and in line with the backtest; the readiness rule also needs the range above 0."""
    def passed(closed, ci):
        monkeypatch.setattr(T, "_j", lambda f: {"cells": [{"id": "N3", "closed": closed, "avg_r": 0.2, "status": "VALIDATED", "ci95": ci}]} if f.startswith("best") else {})
        return T.live_counts({})["N3"][2]
    assert not passed(150, [-0.2, 0.6]) and not passed(150, None) and not passed(35, [0.1, 0.6]) and passed(150, [0.05, 0.6])

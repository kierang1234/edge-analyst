"""Callout timing for the turn-of-month and index-trend emails (quantscreen/notify/research_mail.py). No network, nothing sent."""
import pandas as pd

from quantscreen.notify import research_mail as RM


def setup(monkeypatch, data_to="2026-11-30", entry="2026-12-30"):
    files = {"calendar_forward.json": {"markets": {"US500": {"next_turn_of_month_entry": entry, "data_to": data_to, "trend_condition_now": "above"},
                                                   "DE40": {"next_turn_of_month_entry": entry, "data_to": data_to, "trend_condition_now": "below"}}},
             "replication.json": {"results": {}}}
    sent = []
    monkeypatch.setattr(RM, "_load", lambda n: files.get(n, {}))
    monkeypatch.setattr(RM, "was_sent", lambda k: False)
    monkeypatch.setattr(RM, "_deliver", lambda mail, key, preview, log: sent.append((key, mail["subject"])) or True)
    return sent


def test_turn_of_month_mails_the_trading_day_before_entry_only(monkeypatch):
    sent = setup(monkeypatch)
    assert not RM.turn_of_month(now=pd.Timestamp("2026-12-28 13:00", tz="Europe/London"))
    assert not RM.turn_of_month(now=pd.Timestamp("2026-12-29 09:00", tz="Europe/London"))  # too early in the day
    assert RM.turn_of_month(now=pd.Timestamp("2026-12-29 13:00", tz="Europe/London"))
    assert sent[0][0] == "tom:2026-12-30" and "out Wed 06 Jan" in sent[0][1]  # 1 Jan is a holiday: trading day 3 is 6 Jan


def test_trend_mail_needs_data_to_the_month_end(monkeypatch):
    setup(monkeypatch, data_to="2026-11-27")  # the nightly run hasn't reached the 30 Nov month-end
    assert not RM.trend(now=pd.Timestamp("2026-12-01 08:00", tz="Europe/London"))
    sent = setup(monkeypatch, data_to="2026-11-30")
    assert RM.trend(now=pd.Timestamp("2026-12-01 08:00", tz="Europe/London"))
    assert sent[0][0] == "trend:2026-11" and "1 in, 1 out" in sent[0][1]
    assert not RM.trend(now=pd.Timestamp("2026-12-09 08:00", tz="Europe/London"))  # past the first week: stale, not sent

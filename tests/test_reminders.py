"""Trade reminders (3 Dec 2026): order ticket, follow-up events from completed bars, calendar file."""
import pandas as pd

import quantscreen.setuplist as S
from quantscreen.notify import reminders as R


def _plan(**k):
    p = {"id": 7, "market": "US500", "direction": "short", "entry_type": "market", "entry": 100.0, "stop": 102.0, "tp1": 98.0, "tp2": 96.0,
         "created_utc": int(pd.Timestamp("2026-12-03 11:29", tz="UTC").timestamp()), "trigger_window_bars": 1,
         "exit_by_utc": int(pd.Timestamp("2026-12-03 21:00", tz="UTC").timestamp())}
    p.update(k)
    return p


def _bars(rows, start="2026-12-03 11:15"):
    idx = pd.date_range(start, periods=len(rows), freq="15min", tz="UTC")
    return pd.DataFrame(rows, columns=["Open", "High", "Low", "Close"], index=idx)


def test_t1_then_t2_short_and_signal_bar_ignored():
    df = _bars([(100, 90, 90, 90),  # the 11:15 signal bar: never counts
                (100, 100.5, 99, 99.5), (99.5, 99.6, 97.8, 98), (98, 98.2, 95.9, 96)])
    ev = R.events(_plan(), df)
    assert ev["filled"] == df.index[1] and ev["t1"] == df.index[2] and ev["t2"] == df.index[3] and ev["done"]


def test_stop_first_on_a_bar_touching_both():
    df = _bars([(100, 100, 100, 100), (100, 102.5, 97, 101)])
    ev = R.events(_plan(), df)
    assert ev.get("stop") == df.index[1] and "t1" not in ev


def test_due_sends_each_event_once_and_close_warning():
    df = _bars([(100, 100, 100, 100), (100, 100.4, 97.9, 98.5), (98.5, 99, 98.2, 98.6)])
    sent = set()
    now = pd.Timestamp("2026-12-03 12:10", tz="UTC")
    rows = R.due([_plan()], lambda p: df, now, lambda k: k in sent)
    assert [k for _, _, k, _ in rows] == ["t1"] and "Position 1 (half) should be closed" in rows[0][3]
    sent.update(k for k, *_ in rows)
    assert R.due([_plan()], lambda p: df, now, lambda k: k in sent) == []
    late = R.due([_plan()], lambda p: df, pd.Timestamp("2026-12-03 20:40", tz="UTC"), lambda k: k in sent)
    assert [k for _, _, k, _ in late] == ["close"] and "21:00 UK" in late[0][3]
    assert R.email(rows)["subject"].startswith("TRADE UPDATE: SELL US500 T1 reached")


def test_old_events_are_not_emailed():
    df = _bars([(100, 100, 100, 100), (100, 100.4, 97.9, 98.5), (98.5, 99, 98.2, 98.6)])
    rows = R.due([_plan()], lambda p: df, pd.Timestamp("2026-12-03 15:10", tz="UTC"), lambda k: False)
    assert [k for _, _, k, _ in rows] == ["stale"]  # T1 at 11:30: hours old, recorded as sent but not e-mailed


def test_limit_not_filled_expires():
    df = _bars([(100, 100, 100, 100), (99, 99.5, 98.5, 99), (99, 99.4, 98.6, 99)])
    ev = R.events(_plan(entry_type="limit", entry=100.5, trigger_window_bars=2), df)
    assert "expired" in ev and "filled" not in ev


def test_ticket_steps_and_calendar(monkeypatch):
    from quantscreen import setuplist
    real = setuplist.close_time_uk
    monkeypatch.setattr(setuplist, "close_time_uk", lambda now=None: real(pd.Timestamp("2026-12-03 15:00", tz="UTC")))  # an ordinary day
    monkeypatch.setattr(S, "_eur_per", lambda ccy: 1.0)
    s = {"side": "SHORT", "status": "now", "order": "SELL at market", "entry": 7351.42, "stop": 7372.71, "t1": 7332.42, "t2": 7311.13,
         "market": "US500", "symbol": "US500", "source": "engine", "timeframe": "15m", "key": "k1"}
    pl = S.order_plan(s)
    txt = " | ".join(pl["steps"])
    assert pl["half_units"] and abs(pl["half_units"] * 2 - pl["units"]) < 1e-3
    assert "OPEN 2 positions, SELL" in txt and "STOP LOSS on BOTH positions: 7,372.71" in txt
    assert "position 1 at T1 7,332.42" in txt and "position 2 at T2 7,311.13" in txt
    assert "at or above 7,346.10" in txt and "CLOSE anything still open by" in txt and "DISTANCES" in txt
    assert pl["headline"].startswith("SELL US500 · 2 x")
    ics = R.calendar_ics([{**s, "plan": pl}], now=pd.Timestamp("2026-12-03 11:30", tz="UTC")).decode()
    assert "BEGIN:VALARM" in ics and "DTSTART:20261203T204500Z" in ics and "Close SELL US500 by 21:00 UK" in ics
    assert "ORDER TICKET" in S.ticket_html(pl)


def test_tracking_code_is_stable_and_findable():
    s = {"key": "eng:US500:level_break_retest_reentry:short:2026-12-03", "market": "US500"}
    c = S.track_code(s)
    assert c == S.track_code(dict(s)) and c.startswith("US500-") and len(c) == 10
    assert S.track_code({"key": "x", "market": "Oil (WTI)"}).startswith("OIL-")
    p = _plan(card_id="alert:" + s["key"])
    assert R.code_of(p) == c

    class J:
        def plans(self, *a, **k):
            return [p, _plan(id=8, card_id="alert:other")]
    assert R._find(J(), c.lower(), pd.Timestamp("2026-12-03 15:00", tz="UTC"))["id"] == 7


def test_hourly_status_and_news_heads_up_while_in():
    df = _bars([(100, 100, 100, 100), (100, 100.4, 99.5, 99.6), (99.6, 99.8, 99.4, 99.5)])
    now = pd.Timestamp("2026-12-03 13:02", tz="UTC")
    rows = R.due([_plan()], lambda p: df, now, lambda k: False,
                 events_for=lambda m, n: ["CPI (Thu 08:30 ET) · SOON", "Fed speech (Thu 14:00 ET)"])
    kinds = [k for _, _, k, _ in rows]
    assert "status13" in kinds and sum(k.startswith("news") for k in kinds) == 1
    st = [t for _, _, k, t in rows if k == "status13"][0]
    assert "STILL OPEN, +0.25R" in st and "hold until a stop, target or the close-out" in st
    assert "news risk" in R.email(rows)["subject"]
    # not in the trade (stopped) -> no status
    df2 = _bars([(100, 100, 100, 100), (100, 102.5, 99.5, 102)])
    assert not [k for _, _, k, _ in R.due([_plan()], lambda p: df2, now, lambda k: False) if k.startswith("status")]

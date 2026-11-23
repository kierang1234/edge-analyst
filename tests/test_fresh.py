"""Phase 1: closed candles, freshness, the session clock and the event window (no network)."""
import pandas as pd

from quantscreen.data import fresh, sessions

T = lambda s: pd.Timestamp(s, tz="UTC")


def bars(start, n, freq):
    idx = pd.date_range(T(start), periods=n, freq=freq)
    return pd.DataFrame({"Open": 1.0, "High": 1.0, "Low": 1.0, "Close": 1.0, "Volume": 1.0}, index=idx)


def test_closed_intraday_drops_the_forming_bar():
    df = bars("2026-11-19 14:30", 4, "15min")             # 14:30, 14:45, 15:00, 15:15
    out = fresh.closed_intraday(df, "15m", T("2026-11-19 15:20"))
    assert list(out.index) == list(df.index[:3])           # 15:15 bar ends 15:30: still forming
    assert len(fresh.closed_intraday(df, "15m", T("2026-11-19 15:30"))) == 4


def test_closed_daily_keeps_today_out_until_the_session_ends():
    idx = pd.DatetimeIndex(pd.to_datetime(["2026-11-17", "2026-11-18", "2026-11-19"])).tz_localize("America/New_York")
    d = pd.DataFrame({"Close": [1.0, 2.0, 3.0]}, index=idx)
    assert len(fresh.closed_daily(d, T("2026-11-19 20:00"))) == 2   # 15:00 ET
    assert len(fresh.closed_daily(d, T("2026-11-19 22:30"))) == 3   # 17:30 ET


def test_closed_period_drops_the_running_week_and_month():
    w = pd.DataFrame({"Close": [1.0, 2.0]}, index=pd.to_datetime(["2026-11-13", "2026-11-20"]))  # W-FRI labels
    assert list(fresh.closed_period(w, T("2026-11-19 12:00")).index) == [pd.Timestamp("2026-11-13")]
    m = pd.DataFrame({"Close": [1.0, 2.0]}, index=pd.to_datetime(["2026-10-31", "2026-11-30"]))
    assert len(fresh.closed_period(m, T("2026-11-19 12:00"))) == 1


def test_freshness_status_and_stale_rule():
    now = T("2026-11-19 15:00")
    live = fresh.freshness(T("2026-11-19 14:57"), "^NDX", "15m", now)
    late = fresh.freshness(T("2026-11-19 14:48"), "NQ=F", "15m", now)
    stale = fresh.freshness(T("2026-11-19 14:35"), "NQ=F", "15m", now)
    shut = fresh.freshness(T("2026-11-19 14:57"), "^NDX", "15m", now, market_open=False)
    assert live["status"] == "live" and not live["stale"]
    assert late["status"] == "delayed" and late["expected_delay_min"] == 10 and not late["stale"]
    assert stale["status"] == "stale" and stale["stale"] and stale["stale_after_min"] == 20
    assert shut["status"] == "closed" and shut["stale"]
    assert fresh.freshness(None, "X", "15m", now)["stale"]


def test_us_phase_and_market_hours():
    assert sessions.us_phase(T("2026-11-19 14:35")) == "opening 15 minutes"
    assert sessions.us_phase(T("2026-11-19 17:00")) == "lunch"
    assert sessions.us_phase(T("2026-11-19 20:30")) == "power hour"
    assert sessions.us_phase(T("2026-11-27 18:30")) == "after hours"     # half-day after Thanksgiving
    assert sessions.us_phase(T("2026-11-21 15:00")) == "closed"          # Saturday
    assert sessions.market_open(T("2026-11-19 15:00"), "us", "stock")
    assert not sessions.market_open(T("2026-11-19 22:00"), "us", "stock")  # after the cash close
    assert sessions.market_open(T("2026-11-19 23:30"), "us", "index")      # futures overnight
    assert not sessions.market_open(T("2026-11-19 22:30"), "us", "index")  # 17:30 ET futures break
    assert not sessions.market_open(T("2026-11-21 12:00"), "fx")
    c = sessions.clock(T("2026-11-19 15:00"))
    assert c["dublin"].endswith("15:00") and c["new_york"] == "Thu 10:00 ET"


def test_event_window_finds_events_inside_the_trade(monkeypatch):
    from quantscreen.altdata import calendar, snapshot
    events = [{"ts_utc": "2026-11-19T15:00:00+00:00", "kind": "economic", "name": "CPI", "source": "bls.gov"},
              {"ts_utc": "2026-11-25T13:30:00+00:00", "kind": "economic", "name": "GDP", "source": "bea.gov"},
              {"ts_utc": "2026-11-19T21:05:00+00:00", "kind": "earnings", "name": "NVDA earnings", "symbol": "NVDA", "source": "yahoo"}]
    monkeypatch.setattr(snapshot, "load_for_site", lambda: {"events": events, "generated_at": "2026-11-19T07:00:00+00:00", "source": "snapshot"})
    from quantscreen.altdata import forexfactory
    monkeypatch.setattr(forexfactory, "fetch", lambda *a, **k: None)
    w = calendar.event_window("NVDA", T("2026-11-19 14:45"), T("2026-11-19 21:00"), now=T("2026-11-19 14:45"))
    assert [e["event"] for e in w["events"]] == ["CPI"] and w["in_window"]
    assert [e["event"] for e in w["soon"]] == ["CPI"] and not w["stale"]
    w2 = calendar.event_window("NVDA", T("2026-11-19 14:45"), T("2026-11-20 00:00"), now=T("2026-11-19 14:45"))
    assert "NVDA earnings" in [e["event"] for e in w2["events"]]


def test_forming_bar_is_flagged_on_charts_and_never_reaches_the_scan():
    from quantscreen.daytrade import _series
    from quantscreen.scan import _frame
    df = bars("2026-11-19 14:30", 40, "15min")
    closed = fresh.closed_intraday(df, "15m", T("2026-11-20 00:20"))
    df.iloc[-1, df.columns.get_loc("Close")] = 999.0          # a wild forming bar
    s = _series(df, 400, closed)
    assert s[-1].get("forming") and not any(b.get("forming") for b in s[:-1])
    f = _frame(s)
    assert len(f) == 39 and f["Close"].max() == 1.0          # the scan never sees it


def test_freshness_waits_for_the_first_closed_bar_of_the_session():
    """23 Nov 2026: NVDA gapped +26% at the open; the 5m feed was live but the newest CLOSED 15m bar was Friday's, so the card
    showed Friday's close as Live. A live feed whose last closed trigger bar is older than the limit is 'waiting'."""
    now = T("2026-11-23 14:34")
    w = fresh.freshness(T("2026-11-23 14:30"), "NVDA", "15m", now, last_closed_end=T("2026-11-20 21:00"))
    assert w["status"] == "waiting" and w["stale"] and "first closed 15m bar" in w["badge"] and "65.6 h" in w["badge"]
    assert w["last_closed_utc"].startswith("2026-11-20T21:00")
    ok = fresh.freshness(T("2026-11-23 14:57"), "NVDA", "15m", T("2026-11-23 15:00"), last_closed_end=T("2026-11-23 14:45"))
    assert ok["status"] == "live" and not ok["stale"]
    # a closed market still reads closed, and a dead feed still reads stale
    assert fresh.freshness(T("2026-11-23 14:30"), "NVDA", "15m", now, market_open=False, last_closed_end=T("2026-11-20 21:00"))["status"] == "closed"
    assert fresh.freshness(T("2026-11-23 13:00"), "NVDA", "15m", now, last_closed_end=T("2026-11-20 21:00"))["status"] == "stale"
    # without the new argument nothing changes for old callers
    assert fresh.freshness(T("2026-11-23 14:30"), "NVDA", "15m", now)["status"] == "live"

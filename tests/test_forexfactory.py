import json
from datetime import datetime, timezone

from quantscreen.altdata import forexfactory as ff
from quantscreen.notify import emails

ROWS = [{"title": "CPI m/m", "country": "USD", "date": "2026-11-12T08:30:00-05:00", "impact": "High", "forecast": "0.3%", "previous": "0.4%"},
        {"title": "German ZEW", "country": "EUR", "date": "2026-11-12T05:00:00-05:00", "impact": "Medium", "forecast": "", "previous": ""},
        {"title": "Bank Holiday", "country": "USD", "date": "2026-11-12T00:00:00-05:00", "impact": "Holiday", "forecast": "", "previous": ""},
        {"title": "BoJ talk", "country": "JPY", "date": "2026-11-12T01:00:00-05:00", "impact": "Low", "forecast": "", "previous": ""}]


def test_currencies_per_market():
    assert ff.currencies_for("US100") == ("USD",) and ff.currencies_for("GOLD") == ("USD",) and ff.currencies_for("DE40") == ("EUR",)
    assert ff.currencies_for("EURUSD") == ("EUR", "USD") and ff.currencies_for("UK100") == ("GBP",)


def test_events_filtered_by_currency_impact_and_window():
    a, b = datetime(2026, 11, 12, tzinfo=timezone.utc), datetime(2026, 11, 13, tzinfo=timezone.utc)
    got = ff.events_for("US500", a, b, ROWS)
    assert [e[3] for e in got] == ["CPI m/m"] and got[0][0] == datetime(2026, 11, 12, 13, 30, tzinfo=timezone.utc)
    assert [e[3] for e in ff.events_for("EURUSD", a, b, ROWS)] == ["German ZEW", "CPI m/m"]


def test_fetch_caches_and_falls_back(tmp_path):
    cache = tmp_path / "ff.json"
    assert ff.fetch(cache, get=lambda u: json.dumps(ROWS)) == ROWS and cache.exists()
    assert ff.fetch(cache, ttl_s=0, get=lambda u: (_ for _ in ()).throw(OSError("down"))) == ROWS  # stale cache when the feed fails
    assert ff.fetch(tmp_path / "none.json", get=lambda u: "not json") is None


def test_high_impact_before_the_close_out_is_flagged():
    now = datetime(2026, 11, 12, 9, 0, tzinfo=timezone.utc)
    ev = emails.ff_events("US100", rows=ROWS, now=now)
    assert [e[3] for e in emails.ff_before_close(ev, now)] == ["CPI m/m"]
    assert emails.ff_before_close(ev, datetime(2026, 11, 12, 14, 0, tzinfo=timezone.utc)) == []


def test_a_failure_pauses_requests(tmp_path):
    cache = tmp_path / "ff.json"
    calls = []
    def boom(u):
        calls.append(u)
        raise OSError("429")
    assert ff.fetch(cache, get=boom) is None and len(calls) == 1
    assert ff.fetch(cache, get=boom) is None and len(calls) == 1  # paused: not asked again

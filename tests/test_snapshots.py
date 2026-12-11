import time

from quantscreen.journal import Journal
from quantscreen.journal import snapshots as S


def _plan(j, **kw):
    base = dict(created_utc=int(time.time()) - 3600, source="paper", setup_id="live.S43.bias", market="QQQ", price_feed="QQQ",
                timeframe="15m", horizon="day", settle_tf="15m", direction="long", entry_type="limit", entry=100.0, stop=99.0,
                tp1=101.0, tp2=102.0, trigger_window_bars=4, max_hold_bars=40, verdict="TRIAL", status="settled", triggered=1, trigger_utc=int(time.time()) - 3000,
                exit_utc=int(time.time()) - 1800, settled_utc=int(time.time()) - 1700, realised_r=1.4, exit_reason="tp2", taken=0)
    base.update(kw)
    return j.insert_plan(**base)


def test_capture_and_gallery(tmp_path):
    j = Journal(tmp_path / "j.db")
    a = _plan(j)
    _plan(j, setup_id="fwd.X1701.cfd_proxies", realised_r=-1.0, exit_reason="stop")
    _plan(j, source="manual", taken=1)                 # your own trade: never captured
    _plan(j, triggered=0, realised_r=0.0)              # never filled
    _plan(j, settled_utc=int(time.time()) - 90 * 86400, exit_utc=int(time.time()) - 90 * 86400)  # too old to draw
    fake = lambda p: {"bars": [{"t": 1, "o": 1, "h": 2, "l": 0.5, "c": 1.5}], "lines": [], "markers": [], "tf": "15m", "id": p["id"]}
    out = S.capture(j, chart=fake, log=lambda *_: None)
    assert out["drawn"] == 2 and out["failed"] == 0
    assert S.capture(j, chart=fake, log=lambda *_: None)["drawn"] == 0   # once only
    g = S.gallery(j)
    assert g["total"] == 2 and {s["strategy"] for s in g["strategies"]} == {"S43", "X1701"}
    assert S.gallery(j, outcome="win")["items"][0]["plan_id"] == a
    assert S.gallery(j, strategy="X1701")["items"][0]["chart"]["bars"][0]["h"] == 2


def test_failed_chart_is_recorded_not_retried(tmp_path):
    j = Journal(tmp_path / "j.db")
    _plan(j)
    out = S.capture(j, chart=lambda p: {"error": "no bars"}, log=lambda *_: None)
    assert out == {"drawn": 0, "failed": 1, "pruned": 0}
    assert S.due(j) == [] and S.gallery(j)["total"] == 0


def test_pack_roundtrip_and_strategy_name():
    ch = {"bars": [{"t": 1, "c": 2.5}], "note": "x"}
    assert S.unpack(S.pack(ch)) == ch
    assert S.strategy_of("live.S43.bias") == "S43" and S.strategy_of("discretionary") == "discretionary"


def test_to_pg_escapes_literal_percent():
    from quantscreen.journal.db import to_pg
    assert to_pg("SELECT * FROM plans WHERE setup_id LIKE 'live.%' AND id = ?") == "SELECT * FROM plans WHERE setup_id LIKE 'live.%%' AND id = %s"

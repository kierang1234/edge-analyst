"""The monthly shortlist e-mail (quantscreen/notify/shortlist.py). No network, nothing sent."""
import pandas as pd

from quantscreen.notify import shortlist as S

ROW = {"year_ago": 80.0, "stop_if_bought_now": 90.0, "last_close": 100.0}


def _data(levels=True):
    sig = {"etf_trend": {"month_end": "2026-12-31", "record": {"locked_years": {"trades": 410, "from": "2024-01-01", "to": "2026-11-20", "net_r": 0.92, "won_pct": 42.9, "ci95": [0.32, 1.5]}},
                         "rows": [{"market": "AAA", "action": "BUY", **ROW}, {"market": "BBB", "action": "SELL", **ROW}, {"market": "CCC", "action": "HOLD", **ROW}]}}
    best = {"cells": [{"id": "B3", "closed": 0}], "open": [{"strategy": "B3", "market": m, "fill_time": "2026-12-01"} for m in ("US30", "DE40", "UK100")],
            "rotation": {"month_end": "2026-12-31", "hold_cfd": ["UK100", "EU50", "DE40"], "levels": {"EU50": {"close": 5000.0, "stop": 4600.0, "gain_1y": 4.7}} if levels else {}}}
    return sig, best


NOW = pd.Timestamp("2027-01-04 06:05", tz="Europe/London")


def test_every_plan_has_the_required_fields_and_only_new_positions():
    sig, best = _data()
    m = S.build(sig, best, NOW, events=lambda s, n: "none listed")
    h = m["html"]
    assert "2 new paper plans" in m["subject"] and "EU50 · BUY · B3" in h and "AAA · BUY · ETF-TREND" in h
    assert "UK100 · BUY" not in h and "CCC · BUY" not in h
    for f in ("How", "Trigger", "Entry", "Stop", "Target 1 and 2", "Reward to risk after costs", "Past record", "What ends it", "Events in the next 14 days"):
        assert h.count(f"<b>{f}</b>") == 2, f
    assert "410 trades" in h and "<b>Index rotation</b>: US30" in h
    assert "0.03R" in h  # 0.34% of 100 over a 10-point stop


def test_rotation_already_swapped_still_counts_as_new():
    _, best = _data()
    best["open"] = [{"strategy": "B3", "market": "EU50", "fill_time": "2027-01-04"}, {"strategy": "B3", "market": "DE40", "fill_time": "2026-12-01"}, {"strategy": "B3", "market": "UK100", "fill_time": "2026-12-01"}]
    assert S.rotation_changes(best) == (["EU50"], [], ["UK100", "DE40"])


def test_missing_levels_are_said_not_filled():
    sig, best = _data(levels=False)
    h = S.build(sig, best, NOW, events=lambda s, n: "-")["html"]
    assert "No plan shown" in h and "EU50 · BUY" not in h


def test_sends_once_in_the_first_week_with_both_month_ends(monkeypatch):
    sig, best = _data()
    sent = []
    import quantscreen.book.live as L
    import quantscreen.book.trading_report as T
    monkeypatch.setattr(L, "cached_signals", lambda: sig)
    monkeypatch.setattr(T, "positions", lambda *a, **k: ([], [], {}))
    monkeypatch.setattr(S, "_load", lambda n: best if n == "best_forward.json" else {})
    monkeypatch.setattr(S, "was_sent", lambda k: k in sent)
    monkeypatch.setattr(S, "build", lambda *a, **k: {"subject": "x", "html": ""})
    monkeypatch.setattr(S, "_deliver", lambda mail, key, preview, log: sent.append(key) or True)
    assert S.maybe_send(NOW) and sent == ["shortlist:2026-12"]
    assert not S.maybe_send(NOW)
    sent.clear()
    assert not S.maybe_send(pd.Timestamp("2027-01-08 08:00", tz="Europe/London"))
    assert not S.maybe_send(pd.Timestamp("2026-12-30 08:00", tz="Europe/London"))
    best["rotation"]["month_end"] = "2026-11-30"  # the index data hasn't reached the month-end yet
    assert not S.maybe_send(NOW)

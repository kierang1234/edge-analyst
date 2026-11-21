"""Freshness gate, live price check at sending time, and the sent-card tracker (no network)."""
import pandas as pd

from quantscreen.notify import emails, track

NOW = 1_763_050_000  # any fixed time


def card(entry_note="Limit order at the FVG edge", side="long"):
    bars = [{"t": NOW - 3600 * 2, "o": 100, "h": 101, "l": 99, "c": 100, "v": 1}]
    plan = {"side": side, "entry": 100.0, "stop": 98.0 if side == "long" else 102.0, "tp1": 104.0 if side == "long" else 96.0, "tp2": None,
            "rr_tp1": 2.0, "rr_tp2": None, "risk_points": 2.0, "entry_note": entry_note}
    return {"symbol": "TEST", "plan": plan, "bars": bars}


def q(price, hi=None, lo=None, age=60):
    return lambda c, since: {"price": price, "t": NOW - age, "hi": hi, "lo": lo}


def test_stale_bars_are_flagged():
    fresh = [{"t": NOW - 3600 - 600}]          # ended 10 minutes ago
    old = [{"t": NOW - 3600 * 18}]             # yesterday's last bar
    assert emails.stale(fresh, NOW) is None
    assert "ended" in emails.stale(old, NOW)
    assert emails.stale(None, NOW) == "no bars"


def test_live_check_drops_stop_already_hit():
    ok, why, _ = emails.live_check(card(), NOW, q(99, hi=100.5, lo=97.9))
    assert not ok and "stop" in why


def test_live_check_drops_target_already_reached():
    ok, why, _ = emails.live_check(card(), NOW, q(103, hi=104.2, lo=99.5))
    assert not ok and "Target 1" in why


def test_live_check_drops_move_against():
    ok, why, _ = emails.live_check(card(), NOW, q(98.9, hi=100.2, lo=98.8))  # 0.55R against a long
    assert not ok and "against" in why
    ok, why, _ = emails.live_check(card(side="short"), NOW, q(101.2, hi=101.3, lo=99.9))
    assert not ok and "against" in why


def test_live_check_needs_a_recent_price():
    assert not emails.live_check(card(), NOW, q(100, age=3600))[0]
    assert not emails.live_check(card(), NOW, lambda c, s: None)[0]


def test_live_check_reprices_a_now_entry():
    ok, why, p = emails.live_check(card("Now: price is inside the zone"), NOW, q(100.5, hi=100.6, lo=99.8))
    assert ok and p["entry"] == 100.5 and p["risk_points"] == 2.5 and p["rr_tp1"] == 1.4 and p["live"] == 100.5
    ok, why, _ = emails.live_check(card("Now: price is inside the zone"), NOW, q(102.5, hi=102.6, lo=99.8))  # only 0.3R left
    assert not ok and "left to Target 1" in why


def test_live_check_keeps_a_limit_entry():
    ok, _, p = emails.live_check(card(), NOW, q(100.3, hi=100.4, lo=99.6))
    assert ok and p["entry"] == 100.0 and p["live"] == 100.3


def bars15(prices, start):
    idx = pd.date_range(pd.Timestamp(start, unit="s", tz="UTC"), periods=len(prices), freq="15min")
    return pd.DataFrame({"Open": [p[0] for p in prices], "High": [p[1] for p in prices], "Low": [p[2] for p in prices],
                         "Close": [p[3] for p in prices], "Volume": 1.0}, index=idx)


def test_tracker_records_settles_and_reports(tmp_path):
    f = tmp_path / "sent.jsonl"
    base = {"symbol": "US100", "name": "US100", "side": "long", "entry": 100.0, "stop": 98.0, "tp1": 104.0, "tp2": None, "risk_points": 2.0,
            "entry_type": "market", "rules": "v3", "kind": "full", "levels_from": "rules", "same_day": True, "hold_bars": 20, "src": "NQ=F", "shift": 0.0}
    track.record([{**base, "id": "a", "sent_utc": NOW}, {**base, "id": "b", "sent_utc": NOW, "stop": 99.0, "risk_points": 1.0}], f)
    track.record([{**base, "id": "a", "sent_utc": NOW}], f)  # no duplicates
    assert len(track.load(f)) == 2
    df = bars15([(100, 100.5, 99.5, 100), (100, 101, 98.5, 99), (99, 105, 99, 104.5)], NOW)
    assert track.settle(f, bars=lambda src, shift: df) == 2
    rows = track.load(f)
    a, b = (r["result"] for r in rows)
    assert a["filled"] and a["net_r"] > 0.5      # target first for the 2-point stop (costs in R are large on this toy price)
    assert b["filled"] and b["net_r"] < -0.9     # the 1-point stop was hit on the second bar
    s = track.stats(rows)
    assert s["n"] == 2 and s["won_pct"] == 50
    assert "Too few to judge" in track.record_line(f)


def _res(rules="v3", ok=True):
    return {"rules": rules, "ok": ok, "plan": {"side": "long"}, "required": [("x", True)] * 6, "preferred": []}


def test_evidence_only_needs_a_positive_measured_group(monkeypatch):
    study = {"groups": {"agricultural": {"from": "a", "to": "b", "full": {"n": 45, "won_pct": 58, "avg_r": 0.3}},
                        "index futures": {"from": "a", "to": "b", "full": {"n": 57, "won_pct": 28, "avg_r": -0.3}},
                        "metals and energy": {"from": "a", "to": "b", "full": {"n": 12, "won_pct": 60, "avg_r": 0.5}}},
             "symbols": {"CORN": {"group": "agricultural"}, "US100": {"group": "index futures"}, "GOLD": {"group": "metals and energy"}}}
    monkeypatch.setattr(emails, "_insample", lambda rules="v3": study)
    from quantscreen import proof
    ok, why = emails.evidence({"symbol": "CORN", "check": _res()})  # proven only (21 Nov 2026): in-sample gains are not proof
    assert not ok and "no proven out-of-sample" in why and "not proof" in why
    monkeypatch.setattr(proof, "PROVEN_ONLY", False)  # the older in-sample rule, kept for when a rule set is proven
    assert emails.evidence({"symbol": "CORN", "check": _res()})[0]
    ok, why = emails.evidence({"symbol": "US100", "check": _res()})
    assert not ok and "lost money" in why
    ok, why = emails.evidence({"symbol": "GOLD", "check": _res()})
    assert not ok and "only 12" in why
    ok, why = emails.evidence({"symbol": "CORN", "check": _res(ok=False)})  # 5 of 6 / POTENTIAL: untested
    assert not ok and "no measured" in why

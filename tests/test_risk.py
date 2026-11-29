"""Phase 5: risk limits are enforced server-side on the Decision Card."""
from quantscreen.engine.risk import apply_risk, settings_from

CARD = {"ticker": "NVDA", "action": "LONG", "side": "long", "price": 180.0, "risk_points": 2.0, "wait_reasons": [], "plain_english": "Buy"}


def test_risk_pct_is_capped_at_one_percent():
    assert settings_from({"risk_pct": 5})["risk_pct"] == 1.0


def test_daily_loss_locks_out():
    c = apply_risk(CARD, {"max_daily_loss_r": 2}, {"day_r": -2.1, "day_trades": 1, "open": []})
    assert c["action"] == "WAIT" and c["risk"]["lockout"] and "daily loss" in c["wait_reasons"][0]


def test_trade_count_locks_out():
    c = apply_risk(CARD, {"max_trades": 3}, {"day_r": 1, "day_trades": 3, "open": []})
    assert c["risk"]["lockout"] and c["action"] == "WAIT"


def test_correlated_tech_longs_are_capped():
    opens = [{"symbol": "AAPL", "side": "long"}, {"symbol": "MSFT", "side": "long"}]
    c = apply_risk(CARD, {"max_correlated": 2, "max_open": 5}, {"open": opens})
    assert c["action"] == "WAIT" and not c["risk"]["lockout"] and any("move together" in r for r in c["risk"]["reasons"])
    short_ok = apply_risk({**CARD, "side": "short", "action": "SHORT"}, {"max_correlated": 2, "max_open": 5}, {"open": opens})
    assert short_ok["action"] == "SHORT"


def test_size_and_margin_warning():
    c = apply_risk(CARD, {"account": 1000, "risk_pct": 1, "currency": "USD"}, {}, "stock")
    ps = c["position_size"]
    assert ps["units"] == 5.0 and ps["leverage"] == 5 and ps["margin_estimate"] == 180.0 and "margin_warning" not in ps
    big = apply_risk({**CARD, "risk_points": 0.1}, {"account": 1000, "risk_pct": 1, "currency": "USD"}, {}, "stock")
    assert "margin_warning" in big["position_size"]


def test_scanner_ranks_by_expected_value_and_alerts_only_a_grades():
    from quantscreen.engine.scanner import alerts, expected_value
    a = {"action": "LONG", "conviction": "A", "edge": {"avg_R": 0.3}}
    b = {"action": "LONG", "conviction": "C", "edge": {"avg_R": 0.5}}
    assert expected_value(a) > expected_value(b)                  # 0.24 vs 0.20
    assert alerts([a, b, {"action": "WAIT", "conviction": "A+"}]) == [a]


def test_alert_email_carries_the_plan():
    from quantscreen.notify.__main__ import engine_alert
    c = {"action": "LONG", "ticker": "QQQ", "setup": "VWAP reclaim", "conviction": "A", "entry": {"type": "stop", "zone": [1, 2], "valid_until": "15:30 ET"},
         "stop": {"price": 0.5, "reason": "below"}, "targets": [{"price": 3, "R": 1.5}, {"price": 4}], "edge": {"backtest_trades": 200, "avg_R": 0.2}}
    m = engine_alert([c])
    assert "LONG QQQ" in m["subject"] and "15:30 ET" in m["html"] and "200 out-of-sample" in m["html"]


def test_part_a_defaults_and_weekly_stop():
    from quantscreen.engine.risk import DEFAULTS
    assert DEFAULTS["max_trades"] == 2 and DEFAULTS["max_daily_loss_r"] == 2 and DEFAULTS["max_weekly_loss_r"] == 5 and DEFAULTS["risk_pct"] == 0.5
    c = apply_risk(CARD, {}, {"day_r": 0, "week_r": -5.2, "day_trades": 0, "open": []})
    assert c["risk"]["lockout"] and "weekly" in c["risk"]["reasons"][0]


def test_third_trade_only_after_two_winners():
    ok = apply_risk(CARD, {}, {"day_r": 2, "day_trades": 2, "day_wins": 2, "open": []})
    no = apply_risk(CARD, {}, {"day_r": 0, "day_trades": 2, "day_wins": 1, "open": []})
    assert not ok["risk"]["lockout"] and no["risk"]["lockout"]

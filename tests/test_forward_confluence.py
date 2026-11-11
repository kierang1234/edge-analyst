import json
from pathlib import Path

import pandas as pd
import pytest

from quantscreen.bt import forward_confluence as fc

RULES = {"fill_window_bars": 4, "max_hold_bars": 14}


def frame(rows):
    idx = pd.date_range("2026-11-10 14:30", periods=len(rows), freq="1h", tz="UTC")
    return pd.DataFrame(rows, columns=["Open", "High", "Low", "Close"], index=idx)


PLAN = {"side": "long", "entry": 100.0, "stop": 90.0, "tp1": 110.0, "tp2": 130.0, "risk_points": 10.0}


def created(df):
    return int(df.index[0].timestamp())


def test_limit_cancelled_if_target_first():
    df = frame([[105, 111, 104, 110]] * 6)
    assert fc.settle_legs("QQQ", PLAN, "limit", created(df), df, RULES) == {"filled": False}


def test_half_at_each_target():
    df = frame([[101, 102, 99, 101], [101, 112, 100, 111], [111, 131, 110, 130]] + [[130, 131, 129, 130]] * 12)
    got = fc.settle_legs("QQQ", PLAN, "limit", created(df), df, RULES)
    assert got["filled"] and 1.9 < got["net_r"] < 2.0  # (1R + 3R) / 2, less a small cost


def test_stop_first_on_a_bar_touching_both():
    df = frame([[101, 102, 99, 101], [101, 131, 89, 100]] + [[100, 101, 99, 100]] * 13)
    assert fc.settle_legs("QQQ", PLAN, "limit", created(df), df, RULES)["net_r"] < -1


def test_running_trade_waits():
    df = frame([[101, 102, 99, 101], [101, 102, 100, 101]])
    assert fc.settle_legs("QQQ", PLAN, "limit", created(df), df, RULES) is None


def test_prereg_is_pinned_to_todays_rules():
    pr = json.loads(Path("validation/forward_confluence.json").read_text())
    assert [h["min_checks"] for h in pr["hypotheses"]] == [6, 4]
    for h in pr["hypotheses"]:
        assert fc.code_hash(h["code"]) == h["code_hash"]


def test_changed_code_is_refused(monkeypatch):
    pr = json.loads(Path("validation/forward_confluence.json").read_text())
    monkeypatch.setattr(fc, "code_hash", lambda p: "different")
    with pytest.raises(RuntimeError):
        fc.rows(pr, None)


def test_v2_prereg_is_pinned_and_replays_the_email_code():
    pr = json.loads(Path("validation/forward_confluence_v2.json").read_text())
    h = pr["hypotheses"][0]
    assert h["version"] == 2 and fc.code_hash(h["code"]) == h["code_hash"]
    assert "quantscreen/notify/confluence_v2.py" in h["code"]


def test_v2_signal_uses_only_bars_up_to_i():
    bars = [{"t": 1_700_006_400 + i * 3600, "o": 100, "h": 101, "l": 99, "c": 100, "v": 1000} for i in range(400)]
    h = {"version": 2}
    assert fc.signals_at(bars, 300, h) == fc.signals_at(bars[:301], 300, h)


def test_v2_close_hypothesis_is_registered_with_the_same_code():
    pr = json.loads(Path("validation/forward_confluence_v2.json").read_text())
    a, b = pr["hypotheses"]
    assert b["min_total"] == 5 and a["code_hash"] == b["code_hash"] and "min_total" not in a


def test_v3_prereg_is_pinned():
    pr = json.loads(Path("validation/forward_confluence_v3.json").read_text())
    h = pr["hypotheses"][0]
    assert h["version"] == 3 and fc.code_hash(h["code"]) == h["code_hash"] and "quantscreen/notify/confluence_v3.py" in h["code"]


def test_v4_prereg_is_pinned_with_both_variants():
    pr = json.loads(Path("validation/forward_confluence_v4.json").read_text())
    assert [h["setup"] for h in pr["hypotheses"]] == ["email_v4c", "email_v4g"]
    for h in pr["hypotheses"]:
        assert h["version"] == 4 and fc.code_hash(h["code"]) == h["code_hash"] and h["filters"]


def test_futures_prereg_covers_the_favourites_without_bonds():
    pr = json.loads(Path("validation/forward_futures.json").read_text())
    assert [h["setup"] for h in pr["hypotheses"]] == ["futures_v2", "futures_v3", "futures_v4c", "futures_v4g", "futures_v3_5of6"]
    for h in pr["hypotheses"]:
        assert {"US100", "US500", "GOLD", "OIL", "DE40"} <= set(h["symbols"]) and not {"US10YR", "USBOND"} & set(h["symbols"])
        assert set(h["symbols"]) <= set(fc.FUTURES_FEEDS) and fc.code_hash(h["code"]) == h["code_hash"]


def test_any_direction_5of6_is_a_separate_later_test():
    pr = json.loads(Path("validation/forward_futures_5of6.json").read_text())
    h = pr["hypotheses"][0]
    assert pr["evaluation_data"]["start_utc"].startswith("2026-11-12") and h["min_direction"] == 0 and h["min_core_steps"] == 4
    assert fc.code_hash(h["code"]) == h["code_hash"]

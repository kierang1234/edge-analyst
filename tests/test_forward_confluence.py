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

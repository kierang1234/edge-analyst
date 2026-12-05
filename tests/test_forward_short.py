"""Short-term daily trial: checkpoints only, the first verdict is final, day-clustered interval."""
import numpy as np
import pandas as pd

from research.forward_short import clustered, judge


def _t(r, per_day=1):
    days = pd.date_range("2026-12-07", periods=len(r) // per_day + 1, freq="B", tz="UTC").repeat(per_day)[:len(r)]
    return pd.DataFrame({"net_r": r, "signal_time": days.astype(str)})


def test_progress_only_before_the_first_checkpoint():
    j = judge(_t(np.full(99, 1.0)), [100, 200], 3.3)
    assert j == {"status": "TESTING", "looks": [], "next_checkpoint": 100}


def test_significant_and_dropped_are_final():
    rng = np.random.default_rng(1)
    good = rng.normal(0.5, 1.0, 400)
    j = judge(_t(good), [100, 200, 400], 3.3)
    assert j["status"] == "SIGNIFICANT" and j["next_checkpoint"] is None and len(j["looks"]) <= 3
    bad = rng.normal(-0.6, 1.0, 200)
    assert judge(_t(bad), [100, 200], 3.3)["status"] == "DROPPED"
    flat = rng.normal(0.0, 1.0, 150)
    j = judge(_t(flat), [100, 200], 3.3)
    assert j["status"] == "TESTING" and j["next_checkpoint"] == 200 and len(j["looks"]) == 1
    # a slightly negative average at 400+ trades is dropped even if the interval still includes 0
    slight = np.r_[np.full(200, 0.05), np.full(200, -0.12)]
    rng.shuffle(slight)
    assert judge(_t(slight), [400], 3.3)["status"] == "DROPPED"


def test_same_day_trades_widen_the_interval():
    r = np.random.default_rng(2).normal(0.1, 1.0, 400)
    _, lo1, hi1 = clustered(r, _t(r, 1)["signal_time"].to_numpy(), 2.0)
    same = np.repeat(r[:40], 10)  # 10 markets moving together on each day
    _, lo10, hi10 = clustered(same, _t(same, 10)["signal_time"].to_numpy(), 2.0)
    assert (hi10 - lo10) > (hi1 - lo1)

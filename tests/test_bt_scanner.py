import numpy as np
import pandas as pd

from quantscreen.bt.rules import daily_pullback, tight_base
from quantscreen.bt.run import load_config
from quantscreen.bt.scanner import base_state, downgrade_only, pullback_state, scan


def daily(n=300, seed=0, drift=0.002):
    rng = np.random.default_rng(seed)
    c = 100 * np.exp(np.cumsum(rng.normal(drift, 0.015, n)))
    o = c * (1 + rng.normal(0, 0.004, n))
    h = np.maximum(o, c) * (1 + rng.uniform(0, 0.01, n))
    l = np.minimum(o, c) * (1 - rng.uniform(0, 0.01, n))
    v = rng.uniform(1e6, 2e6, n)
    return pd.DataFrame({"Open": o, "High": h, "Low": l, "Close": c, "Volume": v},
                        index=pd.bdate_range("2025-01-01", periods=n, tz="UTC"))


def test_scanner_signal_matches_the_backtest_rule():
    cfg_p, cfg_b = load_config("setups/daily_pullback_uptrend.json"), load_config("setups/tight_base_breakout.json")
    hits_p = hits_b = 0
    for seed in range(60):
        df = daily(seed=seed)
        for k in range(230, 300, 7):
            part = df.iloc[:k]
            last = len(part) - 1
            p_rule = any(o["i"] == last for o in daily_pullback(pd.concat([part, part.iloc[-1:]]), cfg_p))  # rules skip the final bar
            assert pullback_state(part, cfg_p)["signal"] == p_rule
            b_rule = any(o["i"] == last for o in tight_base(pd.concat([part, part.iloc[-1:]]), cfg_b))
            assert base_state(part, cfg_b)["signal"] == b_rule
            hits_p += p_rule
            hits_b += b_rule
    assert hits_p > 0  # the comparison isn't vacuous


def test_review_can_only_lower_a_label():
    assert downgrade_only("Watch", "Approved") == "Watch"
    assert downgrade_only("Approved", "Watch") == "Watch"
    assert downgrade_only("Watch", "Rejected") == "Rejected"
    assert downgrade_only("Rejected", "Approved") == "Rejected"
    assert downgrade_only("Watch", None) == "Watch"


def test_no_trade_when_nothing_is_approved(monkeypatch):
    import quantscreen.bt.scanner as sc
    monkeypatch.setattr(sc, "NASDAQ100_LIQUID", [])
    out = scan()
    assert out["approved"] == [] and out["verdict"] == "No trade"
    assert {n["setup"] for n in out["near_misses"]} <= {"daily_pullback_uptrend", "tight_base_breakout", "weekly_momentum_rotation"}

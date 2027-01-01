import numpy as np
import pandas as pd

from research.account_level import slot_returns, stats, verdict


def _df():
    i = pd.date_range("2020-01-01", periods=6, tz="UTC")
    return pd.DataFrame({"Close": [10, 11, 12, 11, 13, 14.]}, index=i)


def test_slot_matches_trade_return():
    df = _df()
    t = pd.DataFrame([{"fill_time": df.index[1], "exit_time": df.index[4], "fill": 10.5, "exit_price": 12.6}])
    r, held = slot_returns(df, t, 0.0)
    assert abs(np.prod(1 + r) - 12.6 / 10.5) < 1e-12 and held.tolist() == [False, True, True, True, True, False] and r[0] == r[5] == 0
    r2, _ = slot_returns(df, t, 0.01)
    assert abs(np.prod(1 + r2) - 12.6 / 10.5 * 0.995 ** 2) < 1e-12


def test_same_day_trade():
    df = _df()
    t = pd.DataFrame([{"fill_time": df.index[2], "exit_time": df.index[2], "fill": 12.0, "exit_price": 11.4}])
    assert abs(slot_returns(df, t, 0.0)[0][2] + 0.05) < 1e-12


def test_drawdown_counts_from_the_start_and_verdicts():
    r = pd.Series([-0.1, 0.05], index=pd.date_range("2020-01-01", periods=2, tz="UTC"))
    assert stats(r)["max_drawdown_pct"] == -10.0
    a = {"sharpe": 0.5, "max_drawdown_pct": -15, "growth_pct_yr": 4}
    s = {"sharpe": 0.6, "max_drawdown_pct": -55, "growth_pct_yr": 10}
    assert verdict(a, a, s, s, [-0.3, 0.2]) == "SAFER, NOT RICHER"
    assert verdict({**a, "max_drawdown_pct": -40}, a, s, s, [-0.3, 0.2]) == "NO BETTER"
    assert verdict({**a, "sharpe": 1}, {**a, "sharpe": 1}, s, s, [0.1, 0.5]) == "BETTER"

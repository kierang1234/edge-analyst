import numpy as np
import pandas as pd

from research.sizing_vol import vol_weights


def _bars(seed=1, n=600):
    rng = np.random.default_rng(seed)
    idx = pd.bdate_range("2000-01-03", periods=n, tz="UTC")
    return pd.DataFrame({"Close": 100 * np.exp(np.cumsum(rng.normal(0, 0.01, n)))}, index=idx)


def test_weight_uses_bars_up_to_the_signal_only():
    df = _bars()
    t = pd.DataFrame({"symbol": ["X"], "signal_time": [str(df.index[400])]})
    w0 = vol_weights(t, {"X": df})[0]
    later = df.copy()
    later.iloc[401:, 0] = later.iloc[401:, 0] * np.linspace(1, 3, len(later) - 401)  # wild moves after the signal
    assert vol_weights(t, {"X": later})[0] == w0
    assert 0.5 <= w0 <= 2.0


def test_short_history_and_missing_market_get_weight_one():
    df = _bars(n=200)
    t = pd.DataFrame({"symbol": ["X", "Y"], "signal_time": [str(df.index[150]), str(df.index[150])]})
    assert list(vol_weights(t, {"X": df})) == [1.0, 1.0]


def test_calm_market_gets_bigger_weight():
    rng = np.random.default_rng(3)
    r = np.r_[rng.normal(0, 0.02, 400), rng.normal(0, 0.005, 40)]
    df = pd.DataFrame({"Close": 100 * np.exp(np.cumsum(r))}, index=pd.bdate_range("2000-01-03", periods=440, tz="UTC"))
    t = pd.DataFrame({"symbol": ["X"], "signal_time": [str(df.index[-1])]})
    assert vol_weights(t, {"X": df})[0] == 2.0

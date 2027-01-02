"""Strategy search round 55: E20's dip-buy with the Halloween-season flag. The flag comes from the signal bar's own date only, never
from later bars, and adding it changes none of the orders' levels or exits (earlier users of the rule are unchanged)."""
import numpy as np
import pandas as pd

from quantscreen.bt.wide import _dip_buy_e20

CFG = {"entry": {"rule": "dip_buy_e20", "rsi2_below": 10, "stop_atr": 2.5, "max_days": 5}}


def _df(n=1500, seed=3):
    rng = np.random.default_rng(seed)
    idx = pd.bdate_range("2010-01-04", periods=n, tz="UTC")
    c = 100 * np.exp(np.cumsum(rng.normal(0.0006, 0.012, n)))
    return pd.DataFrame({"Open": c * 1.001, "High": c * 1.01, "Low": c * 0.99, "Close": c, "Volume": 1e6}, index=idx)


def test_winter_flag_is_signal_month():
    df = _df()
    od = _dip_buy_e20(df, CFG)
    assert len(od) > 20
    for o in od:
        m = df.index[o["i"]].month
        assert o["flags"]["winter"] == (m in (11, 12, 1, 2, 3, 4))
    assert {o["flags"]["winter"] for o in od} == {True, False}


def test_no_look_ahead():
    df = _df()
    full = _dip_buy_e20(df, CFG)
    cut = 1100
    part = _dip_buy_e20(df.iloc[:cut], CFG)
    done = [o for o in full if o["i"] + 6 < cut]  # orders whose whole hold ends inside the cut
    got = {o["i"]: o for o in part}
    for o in done:
        p = got[o["i"]]
        assert p["flags"] == o["flags"] and p["stop_dist"] == o["stop_dist"] and p.get("exit_open") == o.get("exit_open")

import numpy as np
import pandas as pd

from quantscreen import outlook as O


def _close(n=900, seed=1, start="2020-01-01"):
    i = pd.bdate_range(start, periods=n)
    return pd.Series(100 * np.exp(np.cumsum(np.random.default_rng(seed).normal(0, .01, n))), index=i)


def test_features_do_not_look_ahead():
    c = _close()
    full = O.features(c)
    for k in (300, 555, 800):
        cut = O.features(c.iloc[:k + 1])
        np.testing.assert_allclose(cut.iloc[-1].to_numpy(float), full.iloc[k].to_numpy(float), rtol=1e-9)


def test_fit_recovers_signal_and_base_rate():
    r = np.random.default_rng(0)
    X = r.normal(size=(20000, 2))
    y = (r.random(20000) < 1 / (1 + np.exp(-(0.3 + X[:, 0])))).astype(float)
    m = O.fit(X, y)
    assert abs(m["w"][0] - .3) < .06 and abs(m["w"][1] - 1) < .06 and abs(m["w"][2]) < .06
    assert abs(O.predict(m, X).mean() - y.mean()) < 1e-3


def test_walk_forward_trains_only_on_finished_outcomes(monkeypatch):
    from research.direction import run as R
    monkeypatch.setattr(R.D, "daily", lambda s: pd.DataFrame({"Close": _close(2600, 3, "2016-06-01")}))
    p = R.panel(["A"])
    seen = []
    real = O.fit
    monkeypatch.setattr(R.O, "fit", lambda X, y: seen.append(len(y)) or real(X, y))
    x = R.walk(p, 63, [2025])
    assert seen == [int((p["e63"] < pd.Timestamp("2025-01-01")).sum())] and (x["date"] >= "2025-01-01").all()


def test_running_bar_is_dropped():
    c = pd.Series([1.0, 2.0], index=pd.to_datetime(["2026-12-23", "2026-12-24"]))
    assert len(O.completed(c, pd.Timestamp("2026-12-24 18:00", tz="UTC"))) == 1
    assert len(O.completed(c, pd.Timestamp("2026-12-24 22:30", tz="UTC"))) == 2

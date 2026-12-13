"""Strategy search round 39: pead_hold. The reaction session is the first close after the report's public time; fills come the
session after; nothing after the signal bar changes an order."""
import numpy as np
import pandas as pd

from quantscreen.bt.wide import _pead_hold


def _df(n=400, seed=3):
    rng = np.random.default_rng(seed)
    idx = pd.bdate_range("2015-01-01", periods=n, tz="UTC")
    c = pd.Series(100 * np.exp(np.cumsum(rng.normal(0, 0.01, n))), index=idx)
    df = pd.DataFrame({"Open": c.shift(1).fillna(c.iloc[0]), "High": c * 1.01, "Low": c * 0.99, "Close": c}, index=idx)
    df.attrs.update(symbol="TEST")
    return df


def _jump(df, k, size=0.08):
    df = df.copy()
    f = np.ones(len(df))
    f[k:] = 1 + size
    for col in ("Open", "High", "Low", "Close"):
        df[col] = df[col] * f
    df.iloc[k, df.columns.get_loc("Open")] = df["Close"].iloc[k - 1] * 1.001
    return df


def _cfg(events):
    return {"entry": {"rule": "pead_hold", "min_move_atr": 1.0, "stop_atr": 5, "hold": 60, "trend_sma": 50}, "_earn": events}


def _ev(day, hhmm, surprise=5.0):
    t = pd.Timestamp(f"{day.date()} {hhmm}").tz_localize("America/New_York").tz_convert("UTC")
    return {"symbol": "TEST", "public_utc": t, "surprise_pct": surprise}


def test_after_close_report_signals_next_session():
    df = _df()
    k = 250
    df = _jump(df, k)
    ev = pd.DataFrame([_ev(df.index[k - 1], "16:05")])
    od = _pead_hold(df, _cfg(ev))
    assert len(od) == 1 and od[0]["i"] == k and od[0]["valid_until"] == k + 1
    assert od[0]["exit_open"] == k + 61 and od[0]["flags"]["beat"]


def test_before_open_report_signals_same_session():
    df = _jump(_df(), 250)
    ev = pd.DataFrame([_ev(df.index[250], "07:00", surprise=-2.0)])
    od = _pead_hold(df, _cfg(ev))
    assert len(od) == 1 and od[0]["i"] == 250 and not od[0]["flags"]["beat"]


def test_small_move_or_report_after_jump_gives_nothing():
    df = _jump(_df(), 250)
    assert _pead_hold(df, _cfg(pd.DataFrame([_ev(df.index[200], "07:00")]))) == []
    # a report published after the jump session's close can't claim that jump
    assert all(o["i"] != 250 for o in _pead_hold(df, _cfg(pd.DataFrame([_ev(df.index[250], "16:00")]))))


def test_no_look_ahead_truncation():
    df = _jump(_df(), 250)
    ev = pd.DataFrame([_ev(df.index[249], "16:05")])
    full = _pead_hold(df, _cfg(ev))
    cut = _pead_hold(df.iloc[:252], _cfg(ev))  # data ends the session after the signal
    assert [(o["i"], o["stop_dist"], o["flags"]) for o in full] == [(o["i"], o["stop_dist"], o["flags"]) for o in cut]
    # changing bars after the signal never changes the signal, stop or flags
    later = df.copy()
    later.iloc[251:, :] = later.iloc[251:, :] * 0.5
    alt = _pead_hold(later, _cfg(ev))
    assert [(o["i"], o["stop_dist"], o["flags"]) for o in full] == [(o["i"], o["stop_dist"], o["flags"]) for o in alt]


def test_one_position_at_a_time():
    df = _jump(_jump(_df(), 250), 270)
    ev = pd.DataFrame([_ev(df.index[249], "16:05"), _ev(df.index[269], "16:05")])
    od = _pead_hold(df, _cfg(ev))
    assert [o["i"] for o in od] == [250]

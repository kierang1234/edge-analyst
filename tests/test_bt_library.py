import numpy as np
import pandas as pd

from quantscreen.bt.library import _fvg, _sweep, confluences_at, explain, study


def frame(n=80, seed=1):
    rng = np.random.default_rng(seed)
    idx = pd.date_range("2025-03-03 14:30", periods=n, freq="1h", tz="UTC")
    c = 100 + np.cumsum(rng.normal(0, 0.5, n))
    o = np.r_[c[0], c[:-1]]
    df = pd.DataFrame({"Open": o, "High": np.maximum(o, c) + 0.3, "Low": np.minimum(o, c) - 0.3, "Close": c, "Volume": 1000.0}, index=idx)
    for k, n_ in (("e8", 8), ("e21", 21), ("e50", 50)):
        df[k] = df["Close"].ewm(span=n_, adjust=False).mean()
    df["atr"] = 1.0
    df["vwap"], df["pdh"], df["pdl"], df["or_hi"], df["or_lo"] = c - 0.1, c + 2, c - 2, c + 5, c - 5
    df["htf_close"], df["htf_ema"], df["rvol"] = c, c - 1, 1.6
    return df


def test_confluences_ignore_future_bars():
    df = frame()
    a = confluences_at(df, 60, "long", float(df.Close.iloc[60]), "1h")
    fut = df.copy()
    fut.iloc[61:, :4] = fut.iloc[61:, :4] * 3  # wildly different future
    assert confluences_at(fut, 60, "long", float(df.Close.iloc[60]), "1h") == a


def test_fvg_and_sweep_detection():
    df = frame()
    df.iloc[58, df.columns.get_loc("Low")] = df.High.iloc[56] + 1  # a bullish gap: bar 58's low above bar 56's high
    df.iloc[59:61, df.columns.get_loc("Low")] = df.High.iloc[56] + 1.1
    assert _fvg(df, 60, True) is not None
    lo = df.Low.iloc[40:60].min()
    df.iloc[60, df.columns.get_loc("Low")] = lo - 1
    df.iloc[60, df.columns.get_loc("Close")] = lo + 0.5
    assert _sweep(df, 60, True)


def test_explain_and_study_numbers():
    cfg = {"targets": [{"r": 1, "size": 0.5}, {"r": 2, "size": 0.5}]}
    t = {"net_r": -1.05, "gross_r": -1.0, "mfe_r": 0.1, "mae_r": 1.0, "exit_reason": "stop", "legs": [], "conf": {"vwap": True, "rvol": False}}
    text = " ".join(explain(t, cfg))
    assert "almost immediately" in text and "Present at the signal: VWAP" in text and "Missing: Volume / RVOL" in text
    trades = [{"setup": "s", "net_r": r, "conf": {"vwap": r > 0}} for r in [1, 1, 1, 1, 1, 1, -1, -1, -1, -1, -1, -1]]
    st = study(trades)
    row = st["all"]["rows"][0]
    assert row["win_with"] == 100 and row["win_without"] == 0 and row["clear"] and not row["enough"]

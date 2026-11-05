"""Part B forward test: start-date exclusion, progress maths, and no holdout claim. Synthetic data only."""
import json
import zlib

import numpy as np
import pandas as pd
import pytest

from quantscreen.bt import forward, split, validate
from quantscreen.data.sessions import label_sessions

START = pd.Timestamp("2026-11-06", tz="UTC")


def _bars(index, tf, seed=0):
    rng = np.random.default_rng(seed)
    c = 100 * np.exp(np.cumsum(rng.normal(0.0005, 0.01, len(index))))
    o = np.r_[c[0], c[:-1]] * (1 + rng.normal(0, 0.002, len(index)))
    h = np.maximum(o, c) * (1 + rng.uniform(0, 0.006, len(index)))
    lo = np.minimum(o, c) * (1 - rng.uniform(0, 0.006, len(index)))
    return pd.DataFrame({"Open": o, "High": h, "Low": lo, "Close": c, "Volume": rng.integers(1e5, 1e6, len(index)),
                         "Session": label_sessions(index, tf)}, index=index)


def _index(tf, start="2025-01-01", end="2026-12-31"):
    if tf == "1d":
        return pd.bdate_range(start, end, tz="UTC")
    if tf == "1w":
        return pd.date_range(start, end, freq="W-MON", tz="UTC")
    days = pd.bdate_range("2026-09-01", end, tz="UTC")
    return pd.DatetimeIndex([d + pd.Timedelta(hours=h, minutes=30) for d in days for h in range(13, 21)])


class FakeStore:
    def __init__(self):
        self.calls = []

    def load(self, symbol, tf, provider="yahoo", start=None, end=None, sessions=None):
        self.calls.append((symbol, tf, start, end))
        df = _bars(_index(tf), tf, zlib.crc32(f"{symbol}{tf}".encode()))
        if start is not None:
            df = df[df.index >= start]
        if end is not None:
            df = df[df.index <= end]
        return df


# ---------------------------------------------------------------- exclusion
@pytest.mark.parametrize("tf", ["1d", "1h"])
def test_signals_on_or_before_start_are_excluded(monkeypatch, tf):
    idx = pd.bdate_range("2026-10-01", "2026-12-31", tz="UTC") if tf == "1d" else _index("1h")
    df = _bars(idx, tf)
    if tf == "1h":
        df = df[df["Session"] == "regular"]
    idx = df.index
    before = [i for i, t in enumerate(idx) if t < START]
    after = [i for i, t in enumerate(idx) if t >= START]
    sig = [before[-20], before[-1], after[0], after[20], len(idx) - 3]  # last one is still open at the end
    assert idx[before[-1]].date() == pd.Timestamp("2026-11-05").date()  # the start date's own bars count as "before"

    def fake_orders(_df, _cfg):
        return [{"i": i, "side": 1, "type": "market", "stop_dist": 1000.0, "valid_until": i + 1,
                 "exit_by": None, "max_bars": 5} for i in sig]
    monkeypatch.setattr(validate, "orders_for", fake_orders)
    cfg = {"id": "synthetic", "targets": [{"r": 50, "size": 1.0}], "costs": ["shares"]}
    t = forward.closed_forward_trades(cfg, {"QQQ": df}, START)
    assert list(pd.to_datetime(t["signal_time"], utc=True)) == [idx[after[0]], idx[after[20]]]
    assert (pd.to_datetime(t["signal_time"], utc=True) >= START).all()
    assert not t["exit_reason"].str.contains("end_of_data").any()


def test_rotation_weeks_before_start_are_excluded():
    cfg = forward.load_config(forward.ROOT / "setups" / "weekly_momentum_rotation.json")
    t = forward.forward_rotation(cfg, FakeStore(), START)
    assert len(t) > 0
    assert (pd.to_datetime(t["week"], utc=True) >= START).all()


# ---------------------------------------------------------------- progress maths
def test_progress_maths():
    as_of = pd.Timestamp("2026-11-10", tz="UTC")
    p = forward.progress(25, 100, 0.5, as_of)
    assert (p["remaining"], p["pct"], p["days_left"], p["eta"]) == (75, 25.0, 150.0, "2027-04-09")
    assert forward.progress(0, 100, 2.0, as_of)["eta"] == "2026-12-30"  # 50 days
    assert forward.progress(120, 100, 0.5, as_of) == {"n": 120, "trigger": 100, "remaining": 0, "pct": 100.0,
                                                      "days_left": 0, "eta": "2026-11-10"}
    assert forward.progress(3, 100, None, as_of)["eta"] is None


def test_dev_rate_window():
    hold = pd.Timestamp("2018-07-18", tz="UTC")
    # one trade every 10 days for 20 years before the holdout, and some after it (must be ignored)
    times = pd.date_range(end=hold - pd.Timedelta(days=1), periods=730, freq="10D", tz="UTC").append(
        pd.date_range(hold, periods=50, freq="D", tz="UTC"))
    r = forward.dev_rate(times, hold, window_days=1000)
    assert r["days"] == 1000.0 and r["n"] == 100 and r["per_day"] == pytest.approx(0.1)
    short = forward.dev_rate(times[-60:-50], hold, window_days=5000)  # shorter than the window: all of it
    assert short["n"] == 10 and short["from"] == str(times[-60].date())
    assert forward.dev_rate([], hold)["per_day"] is None


# ---------------------------------------------------------------- never claims the holdout
def test_forward_never_claims_holdout(monkeypatch, tmp_path):
    def boom(*a, **k):
        raise AssertionError("claim_holdout called by the forward test")
    for mod in (split, validate, forward):
        monkeypatch.setattr(mod, "claim_holdout", boom, raising=False)
    holdout_before = split.HOLDOUT_FILE.read_text()
    prereg = forward.load_prereg()
    runs = tmp_path / "runs"
    for h in prereg["hypotheses"]:  # a synthetic development run per setup, two trades a week
        d = runs / h["setup"] / f"{h['setup']}-20260101-000000"
        d.mkdir(parents=True, exist_ok=True)
        tf = forward.load_config(forward.ROOT / h["config"])["timeframe"]
        times = pd.date_range(end=split.holdout_start(tf) - pd.Timedelta(days=1), periods=400, freq="3D", tz="UTC")
        col = "week" if h["unit"] == "weeks" else "signal_time"
        pd.DataFrame({col: times, "symbol": ["QQQ", "AAPL"] * (len(times) // 2) + ["QQQ"] * (len(times) % 2)}
                     ).to_csv(d / "trades.csv", index=False)
        (d / "result.json").write_text(json.dumps({"config_hash": h["config_hash"]}))
    out = tmp_path / "FORWARD.md"
    store = FakeStore()
    rows = forward.run_forward(store=store, runs=runs, out_md=out)
    assert split.HOLDOUT_FILE.read_text() == holdout_before
    assert [r["id"] for r in rows] == [h["id"] for h in prereg["hypotheses"]]
    for r in rows:
        assert r["progress"]["trigger"] == 100 and r["progress"]["eta"], r
    orb = next(r for r in rows if r["setup"] == "orb_1h")
    assert orb["progress"]["n"] > 0  # the plumbing does count forward trades when there are some
    # every load asked only for bars from the warm-up start on
    assert all(s is not None and s >= START - pd.Timedelta(days=max(forward.WARM_UP_DAYS.values())) for _, _, s, _ in store.calls)
    text = out.read_text()
    assert "too early to judge" in text and "progress, not evidence" in text

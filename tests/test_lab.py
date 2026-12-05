"""Backtest lab (research/lab): no strategy looks past its signal bar, the multiple-testing corrections, the neighbour rule, the
anchored walk-forward and the status rules. Synthetic bars only (no network, no bar store)."""
import numpy as np
import pandas as pd
import pytest

from research.harness import data as D
from research.lab import run as R
from research.lab import strategies as L


def _intraday(days=70, seed=1):
    rng = np.random.default_rng(seed)
    rows = []
    px = 100.0
    for d in pd.bdate_range("2024-01-02", periods=days):
        for k in range(26):
            ts = pd.Timestamp(d.date()).tz_localize("America/New_York") + pd.Timedelta(minutes=570 + 15 * k)
            o = px
            c = o * (1 + rng.normal(0, 0.004))
            h, l = max(o, c) * (1 + abs(rng.normal(0, 0.002))), min(o, c) * (1 - abs(rng.normal(0, 0.002)))
            rows.append((ts.tz_convert("UTC"), o, h, l, c, rng.integers(1000, 5000)))
            px = c
        px *= 1 + rng.normal(0, 0.006)  # overnight gap
    df = pd.DataFrame(rows, columns=["ts", "Open", "High", "Low", "Close", "Volume"]).set_index("ts")
    ny = df.index.tz_convert("America/New_York")
    df["date"] = pd.to_datetime(ny.date)
    df["tod"] = ny.hour * 60 + ny.minute
    g = df.groupby("date")
    df["day_open"] = g["Open"].transform("first")
    df["prev_close"] = df["date"].map(g["Close"].last().shift(1))
    tp = (df["High"] + df["Low"] + df["Close"]) / 3
    df["vwap"] = (tp * df["Volume"]).groupby(df["date"]).cumsum() / df["Volume"].groupby(df["date"]).cumsum()
    df["atr_bar"] = D.atr(*(df[k].to_numpy(float) for k in ("High", "Low", "Close")))
    df["rvol"] = rng.uniform(0.3, 5, len(df))
    dd = _daily_from(df)
    prev = dd[["atr", "sma200", "Close", "High", "Low"]].shift(1)
    prev.columns = ["datr", "dsma200", "dprev_close", "pdh", "pdl"]
    df = df.join(prev, on="date")
    df["dsma200"] = df["dsma200"].fillna(df["dprev_close"] * 0.98)
    return df


def _daily_from(intra):
    g = intra.groupby("date")
    d = pd.DataFrame({"Open": g["Open"].first(), "High": g["High"].max(), "Low": g["Low"].min(), "Close": g["Close"].last(),
                      "Volume": g["Volume"].sum()})
    return _daily_cols(d)


def _daily_cols(d):
    h, l, c = (d[k].to_numpy(float) for k in ("High", "Low", "Close"))
    d["atr"] = D.atr(h, l, c)
    for n in (5, 20, 100, 200):
        d[f"sma{n}"] = d["Close"].rolling(n, min_periods=min(n, 20)).mean()
    d["ema20"] = d["Close"].ewm(span=20, adjust=False).mean()
    d["rsi2"], d["rsi3"] = D.rsi(c, 2), D.rsi(c, 3)
    return d


def _daily(n=900, seed=2):
    rng = np.random.default_rng(seed)
    c = 100 * np.exp(np.cumsum(rng.normal(0.0003, 0.012, n)))
    o = c * (1 + rng.normal(0, 0.004, n))
    h, l = np.maximum(o, c) * (1 + abs(rng.normal(0, 0.006, n))), np.minimum(o, c) * (1 - abs(rng.normal(0, 0.006, n)))
    d = pd.DataFrame({"Open": o, "High": h, "Low": l, "Close": c, "Volume": rng.integers(1e5, 1e6, n).astype(float)},
                     index=pd.bdate_range("2019-01-01", periods=n))
    return _daily_cols(d)


@pytest.fixture
def fake_daily(monkeypatch):
    base = _daily()
    monkeypatch.setattr(D, "daily", lambda s: base.copy())
    return base


KEYS = ("i", "side", "stop", "stop_dist", "entry_long", "entry_short", "target_px")


def _sig(orders, upto, margin=0):
    out = []
    for od in orders:
        if od["i"] < upto - margin:
            out.append(tuple(round(float(od[k]), 8) if isinstance(od.get(k), (int, float, np.floating)) else od.get(k) for k in KEYS))
    return sorted(out)


@pytest.mark.parametrize("st", [s for s in L.STRATS if s["fn"] and s["tf"] != "1d" and s["id"] not in ("L32",)], ids=lambda s: s["id"])
def test_intraday_signals_never_use_later_bars(st, fake_daily):
    df = _intraday()
    for v in L.variants(st)[:2]:
        full = st["fn"](df, v, "QQQ")
        for k in (len(df) // 2, len(df) - 40):
            cut = st["fn"](df.iloc[:k + 1].copy(), v, "QQQ")
            assert _sig(full, k) == _sig(cut, k), (st["id"], v, k)


@pytest.mark.parametrize("st", [s for s in L.STRATS if s["fn"] and s["tf"] == "1d"], ids=lambda s: s["id"])
def test_daily_signals_never_use_later_bars(st, fake_daily):
    df = fake_daily.copy()
    margin = 1 if st["id"] == "L26" else 0  # L26's stop order is placed at the next day's open (known then), signal bar = the day before
    for v in L.variants(st)[:3]:
        full = st["fn"](df, v, "GLD")
        for k in (500, 800):
            cut = st["fn"](df.iloc[:k + 1].copy(), v, "GLD")
            assert _sig(full, k, margin) == _sig(cut, k, margin), (st["id"], v, k)


@pytest.mark.parametrize("sid", ["L23", "L57"])
def test_cross_sectional_signals_never_use_later_bars(sid, fake_daily):
    st = next(s for s in L.STRATS if s["id"] == sid)
    frames = {f"S{k}": _daily(seed=10 + k) for k in range(8)}
    v = L.variants(st)[0]
    full = st["cross"](frames, v)
    cut = st["cross"]({s: f.iloc[:601].copy() for s, f in frames.items()}, v)
    for s in frames:
        assert _sig(full[s], 600) == _sig(cut[s], 600), s


def test_pre_fomc_buys_the_day_before_a_decision(monkeypatch, fake_daily):
    df = _intraday(days=30)
    d = sorted(df["date"].unique())[20].date()
    monkeypatch.setattr("research.lab.fomc.load", lambda: [d])
    od = L.L32(df, {"s": 1}, "QQQ")
    assert len(od) == 1
    i, x = od[0]["i"], od[0]["exit_close_at"]
    assert df["tod"].iloc[i] == 825 and df["date"].iloc[i].date() < d and df["date"].iloc[x].date() == d and df["tod"].iloc[x] == 810


def test_benjamini_hochberg_and_holm():
    p = np.array([0.001, 0.008, 0.039, 0.041, 0.042, 0.06, 0.074, 0.205, 0.212, 0.216])
    assert R.bh(p, 0.05).sum() == 2  # 0.039 > 0.05 * 3 / 10
    assert R.holm(p, 0.05).sum() == 1  # 0.008 > 0.05 / 9
    assert not R.bh(np.ones(5), 0.05).any()


def test_neighbours_are_one_step_on_one_parameter():
    st = next(s for s in L.STRATS if s["id"] == "L06")
    nb = {L.vid(w) for w in L.neighbours(st, {"w": 0.75, "exit": "2R"})}
    assert nb == {"w=0.5|exit=2R", "w=none|exit=2R", "w=0.75|exit=1R", "w=0.75|exit=eod"}
    l97 = next(s for s in L.STRATS if s["id"] == "L97")
    assert len(L.variants(l97)) == 5


def test_walk_forward_picks_from_earlier_trades_only():
    rows = []
    for y in (2020, 2021, 2022):
        for k in range(40):
            t = pd.Timestamp(f"{y}-03-01", tz="UTC") + pd.Timedelta(days=k)
            rows.append({"variant": "a", "signal_time": t, "exit_time": t + pd.Timedelta(days=1), "net_r": 1.0 if y < 2022 else -1.0})
            rows.append({"variant": "b", "signal_time": t, "exit_time": t + pd.Timedelta(days=1), "net_r": -0.5 if y < 2022 else 2.0})
    wf = R.walk_forward(pd.DataFrame(rows), [2021, 2022])
    assert set(wf["variant"]) == {"a"}  # b's great 2022 is never visible when 2022's pick is made
    assert wf["net_r"].mean() == 0.0


def test_status_rules():
    ok = {k: True for k in ("1_trades", "2_avg", "3_ci", "4_fdr", "5_dsr", "6_pf", "7_walk", "8_neighbours", "9_years", "10_costx2")}
    assert R.status(ok)[0] == "VALIDATED"
    assert R.status({**ok, "5_dsr": False})[0] == "PROMISING"
    assert R.status({**ok, "1_trades": False})[0] == "INSUFFICIENT SAMPLE"
    assert R.status({**ok, "3_ci": False})[0] == "REJECTED"

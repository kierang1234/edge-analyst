"""Backtest lab batch 2 (research/lab/batch2.py): no strategy looks past its signal bar; events are dated by their acceptance time;
the FINRA thresholds use earlier sessions only; the simulator's opt-in back-to-back flag. Synthetic data only (no network, no stores)."""
import numpy as np
import pandas as pd
import pytest

from research.harness import data as D
from research.harness import sim as SIM
from research.lab import batch2 as B
from research.lab import strategies as L
from tests.test_lab import _daily, _intraday, _sig


def _acc(dates, minutes):
    """Acceptance times (UTC) at the given New York minutes of the day."""
    out = [pd.Timestamp(d.date()).tz_localize("America/New_York") + pd.Timedelta(minutes=int(m)) for d, m in zip(dates, minutes)]
    return pd.Series([t.tz_convert("UTC") for t in out])


@pytest.fixture
def synth(monkeypatch):
    rng = np.random.default_rng(7)
    intra = _intraday(days=90)
    intra["buy"], intra["sell"] = rng.uniform(1e5, 3e5, len(intra)), rng.uniform(1e5, 3e5, len(intra))
    intra["large_buy"], intra["large_sell"] = rng.uniform(0, 5e4, len(intra)), rng.uniform(0, 5e4, len(intra))
    daily = _daily()
    daily.index = daily.index.tz_localize("UTC")
    monkeypatch.setattr(D, "daily", lambda s: daily.copy())
    idays = pd.to_datetime(sorted(intra["date"].unique()))
    ddays = daily.index.tz_localize(None)

    ev_d = _acc(ddays[::23], rng.choice([480, 600, 700, 800, 1000], len(ddays[::23])))
    ev_i = _acc(idays[::4], rng.choice([480, 600, 700, 800, 1000], len(idays[::4])))
    monkeypatch.setattr(B, "events_for", lambda sym, kind: ev_d if sym == "DAILY" else ev_i)
    monkeypatch.setattr(B, "quality", lambda: pd.DataFrame({"symbol": ["DAILY"], "end": ["2019-12-31"], "filed": [pd.Timestamp("2020-02-20")],
                                                            "gp_assets": [0.4], "fcf": [1.0]}))
    fr = pd.DataFrame({"date": ddays, "symbol": "DAILY", "short": rng.uniform(3e5, 6e5, len(ddays)), "total": 1e6})
    monkeypatch.setattr(B, "finra", lambda: fr)
    F = {k: pd.DataFrame(rng.normal(0, 0.01, (len(idays), 6)), index=idays, columns=["QQQ", "A", "B", "C", "D", "SYM"]) for k in ("ret1045",)}
    F["ret1045"]["QQQ"] = np.where(np.arange(len(idays)) % 3 == 0, -0.02, 0.003)
    F["rvol1045"] = F["ret1045"].abs() * 200
    monkeypatch.setattr(B, "feats", lambda: F)
    br = pd.Series(rng.uniform(0, 1, len(idays)), index=idays)
    lr = pd.Series(rng.normal(0, 0.003, len(intra)), index=intra.index)
    monkeypatch.setattr(B, "breadth", lambda: br)
    monkeypatch.setattr(B, "leaders_ret", lambda: lr)
    import research.lab.fomc as fomc
    monkeypatch.setattr(fomc, "load", lambda: [d.date() for d in idays[::9]])
    bs = pd.Series(rng.uniform(0, 1, len(ddays)), index=ddays)
    monkeypatch.setattr(B, "blackout_share", lambda: bs)
    return intra, daily


KEYS = ("i", "side", "stop", "stop_dist", "entry_long", "entry_short", "target_px", "exit_close_at")


def _sig_entry(orders, upto, margin=0):
    """Like test_lab._sig but ignores exit positions (they lie past the cut by design)."""
    return _sig([{k: v for k, v in od.items() if k != "exit_close_at"} for od in orders], upto, margin)


@pytest.mark.parametrize("st", [s for s in B.STRATS if s["tf"] != "1d"], ids=lambda s: s["id"])
def test_intraday_batch2_never_uses_later_bars(st, synth):
    intra, _ = synth
    sym = "SYM"
    for v in L.variants(st)[:4]:
        full = st["fn"](intra, v, sym)
        for k in (len(intra) // 2, len(intra) - 60):
            cut = st["fn"](intra.iloc[:k + 1].copy(), v, sym)
            assert _sig_entry(full, k) == _sig_entry(cut, k), (st["id"], v, k)


@pytest.mark.parametrize("st", [s for s in B.STRATS if s["tf"] == "1d"], ids=lambda s: s["id"])
def test_daily_batch2_never_uses_later_bars(st, synth):
    _, daily = synth
    margin = 1 if st["id"] in ("M76", "M101") else 0  # their signal bar is the session before a pre-open fact (filing / calendar)
    for v in L.variants(st)[:4]:
        full = st["fn"](daily, v, "DAILY")
        for k in (500, 800):
            cut = st["fn"](daily.iloc[:k + 1].copy(), v, "DAILY")
            assert _sig_entry(full, k, margin) == _sig_entry(cut, k, margin), (st["id"], v, k)


def test_some_batch2_strategies_fire_on_synthetic_data(synth):
    intra, daily = synth
    fired = {s["id"] for s in B.STRATS for v in L.variants(s)
             if s["fn"](daily if s["tf"] == "1d" else intra, v, "DAILY" if s["tf"] == "1d" else "SYM")}
    assert {"M76", "M101", "M68", "M71", "M89", "M90", "M74", "M61", "M62"} <= fired


def test_reaction_session_follows_the_acceptance_time():
    acc = _acc([pd.Timestamp("2020-03-05")] * 2, [9 * 60 + 29, 9 * 60 + 30])
    assert B.reaction_dates(acc) == [pd.Timestamp("2020-03-05"), pd.Timestamp("2020-03-06")]
    fri = _acc([pd.Timestamp("2020-03-06")], [16 * 60 + 5])  # Friday after the close -> Monday's session
    d = _daily()
    assert d.index[B.session_index(d, B.reaction_dates(fri))[0]] == pd.Timestamp("2020-03-09")


def test_m71_trades_the_first_bar_that_starts_after_the_filing(monkeypatch):
    intra = _intraday(days=30)
    day = pd.Timestamp(sorted(intra["date"].unique())[25])
    monkeypatch.setattr(B, "events_for", lambda s, k: _acc([day], [10 * 60 + 7]))  # 10:07 -> the 10:15 bar
    od = B.M71(intra, {"item": "8.01", "hold": "eod"}, "X")
    if od:
        t = intra.index[od[0]["i"]].tz_convert("America/New_York")
        assert (t.hour, t.minute) == (10, 15)


def test_finra_threshold_uses_earlier_sessions_only(monkeypatch):
    d = _daily()
    d.index = d.index.tz_localize("UTC")
    days_ = d.index.tz_localize(None)
    base = pd.DataFrame({"date": days_, "symbol": "X", "short": 4e5 + 1e4 * np.sin(np.arange(len(days_))), "total": 1e6})
    monkeypatch.setattr(B, "finra", lambda: base)
    a = B.M68(d, {"mode": "contrarian", "hold": 1}, "X")
    later = base.copy()
    later.loc[later.index > 700, "short"] = 9e5  # change only sessions after 700
    monkeypatch.setattr(B, "finra", lambda: later)
    b = B.M68(d, {"mode": "contrarian", "hold": 1}, "X")
    assert [o for o in a if o["i"] <= 700] == [o for o in b if o["i"] <= 700]


def test_back_to_back_flag_is_opt_in():
    d = _daily(n=60)
    d.index = d.index.tz_localize("UTC")
    orders = [{"i": k, "side": 1, "stop_dist": 5.0, "exit_close_at": k + 1} for k in range(10, 20)]
    old = SIM.run(d, orders, "X", atr_col="atr")
    new = SIM.run(d, [dict(o, after_exit_ok=True) for o in orders], "X", atr_col="atr")
    assert len(old) == 5 and len(new) == 10

"""Phase 3 factor audit: the statistics, the purged folds, the side signing and the one-use holdout. No network."""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).parent))
from test_engine import P, rth_15m, snap_for  # noqa: E402

from quantscreen.edge import factorlab as fl  # noqa: E402


def test_spearman_and_bonferroni_z():
    x = np.arange(100.0)
    assert abs(fl.spearman(x, x ** 3) - 1) < 1e-12
    assert abs(fl.spearman(x, -x) + 1) < 1e-12
    assert fl.spearman(x[:10], x[:10]) is None  # under 30 pairs: no number
    assert abs(fl._z(0.05) - 1.96) < 0.01 and fl._z(0.05 / 50) > 3.2


def test_logit_recovers_a_planted_effect_and_none_without_one():
    rng = np.random.default_rng(0)
    X = rng.normal(size=(4000, 2))
    y = (rng.random(4000) < 1 / (1 + np.exp(-(0.2 + 1.5 * X[:, 0])))).astype(float)
    w = fl.fit_logit(X, y, lam=0.0)
    assert abs(w[1] - 1.5) < 0.15 and abs(w[2]) < 0.1
    assert fl.auc(fl.predict(w, X), y) > 0.75
    noise = (rng.random(4000) < 0.4).astype(float)
    assert abs(fl.auc(fl.predict(fl.fit_logit(X, noise), X), noise) - 0.5) < 0.05


def test_clusters_merge_duplicates_only():
    rng = np.random.default_rng(1)
    a = rng.normal(size=500)
    df = pd.DataFrame({"a": a, "a2": a + rng.normal(0, 0.1, 500), "b": rng.normal(size=500)})
    cl = fl.clusters(list(df.columns), df.rank().corr())
    assert sorted(map(sorted, cl)) == [["a", "a2"], ["b"]]
    v = fl.vif(df)
    assert v["a"] > 5 and v["b"] < 2


def _trades(n_days=500):
    days = pd.bdate_range("2024-01-02", periods=n_days, tz="America/New_York") + pd.Timedelta(hours=11)
    fill = days.tz_convert("UTC")
    return pd.DataFrame({"fill_utc": fill.astype(str), "exit_utc": (fill + pd.Timedelta(hours=2)).astype(str), "net_r": np.zeros(n_days)})


def test_folds_are_purged_and_expanding():
    dev = _trades()
    fs = fl.folds(dev)
    assert fs and all(len(a) < len(b) for (_, a, _), (_, b, _) in zip(fs, fs[1:]))
    for q, tr, te in fs:
        start = pd.Period(q).start_time.tz_localize("America/New_York").tz_convert("UTC")
        assert pd.to_datetime(dev["exit_utc"].iloc[tr], utc=True).max() < start - fl.EMBARGO
        assert set(tr).isdisjoint(te)


def test_readings_are_signed_by_the_side():
    t = rth_15m(70, 100, 0.03, seed=2)
    snap = snap_for(t, t.index[-1] + pd.Timedelta(minutes=15))
    px = float(t["Close"].iloc[-1])
    lo = fl.readings(snap, P, "long", px, px - 1, px + 2, "QQQ")
    sh = fl.readings(snap, P, "short", px, px + 1, px - 2, "QQQ")
    for k, v in lo.items():
        if v is None or sh[k] is None:
            continue
        if fl.directional(k) and k != "group/groups aligned":
            assert abs(v + sh[k]) < 1e-9, k
        elif not fl.directional(k) and not k.startswith(("trade/", "new/nearest level")):  # these depend on the side by design
            assert abs(v - sh[k]) < 1e-9, k


def test_holdout_is_read_once_per_release(tmp_path, monkeypatch):
    led = tmp_path / "ledger.json"
    led.write_text(json.dumps({"start": "2026-05-20", "release": "engine_params v2",
                               "uses": [{"date": "2026-11-21", "release": "engine_params v2"}]}))
    site = tmp_path / "audit.json"
    site.write_text(json.dumps({"run_id": "x", "meta": {"features": []}, "features": [], "holdout": {}}))
    monkeypatch.setattr(fl, "LEDGER", led)
    monkeypatch.setattr(fl, "SITE", site)
    with pytest.raises(SystemExit, match="already used"):
        fl.holdout("x")


def test_development_split_never_includes_holdout_trades(tmp_path, monkeypatch):
    led = tmp_path / "ledger.json"
    led.write_text(json.dumps({"start": "2025-01-01", "release": "v", "uses": []}))
    monkeypatch.setattr(fl, "LEDGER", led)
    dev, hold, hs = fl.split(_trades())
    assert pd.to_datetime(dev["exit_utc"], utc=True).max() < hs <= pd.to_datetime(hold["fill_utc"], utc=True).min()

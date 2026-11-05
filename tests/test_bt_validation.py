import json

import numpy as np
import pandas as pd
import pytest

from quantscreen.bt import split
from quantscreen.bt.engine import run_orders
from quantscreen.bt.stats import bootstrap_ci, deflated_sharpe, expected_max_sharpe, pbo_cscv


def test_bootstrap_covers_true_mean_about_95_percent():
    rng = np.random.default_rng(0)
    hits = 0
    for k in range(200):
        r = rng.normal(0.1, 1.0, 150)
        lo, hi = bootstrap_ci(r, reps=2000, seed=k)
        hits += lo <= 0.1 <= hi
    assert 0.90 <= hits / 200 <= 0.99


def test_pbo_noise_vs_real_edge():
    # one noise matrix gives a noisy PBO (anywhere 0.05-0.9); the average over many is ~0.5
    avg = np.mean([pbo_cscv(np.random.default_rng(s).normal(0, 1, (160, 10)))["pbo"] for s in range(30)])
    assert 0.4 <= avg <= 0.6
    noise = np.random.default_rng(1).normal(0, 1, (160, 10))
    edge = noise.copy()
    edge[:, 3] += 1.0  # one variant is genuinely better in every period
    assert pbo_cscv(edge)["pbo"] < 0.05


def test_deflated_sharpe_falls_with_more_trials_and_hand_value():
    rng = np.random.default_rng(2)
    r = rng.normal(0.1, 1.0, 400)
    a = deflated_sharpe(r, 1, 0.01)["dsr"]
    b = deflated_sharpe(r, 100, 0.01)["dsr"]
    assert a > b
    # SR0 by hand for N=100, V=0.01: 0.1 * ((1-0.5772)*z(0.99) + 0.5772*z(1-1/(100e)))
    from statistics import NormalDist
    z = NormalDist().inv_cdf
    assert expected_max_sharpe(100, 0.01) == pytest.approx(0.1 * ((1 - 0.5772156649) * z(0.99) + 0.5772156649 * z(1 - 1 / (100 * np.e))))
    assert expected_max_sharpe(1, 0.01) == 0.0


def test_holdout_claim_once(tmp_path):
    p = tmp_path / "h.json"
    p.write_text(json.dumps({"1d": {"holdout_start": "2018-07-18T00:00:00+00:00", "used": []}}))
    split.claim_holdout("s", "abc", "1d", path=p)
    with pytest.raises(split.HoldoutError):
        split.claim_holdout("s", "abc", "1d", path=p)
    split.claim_holdout("s", "abc", "1d", force=True, path=p)
    used = json.loads(p.read_text())["1d"]["used"]
    assert len(used) == 2 and used[1]["forced_repeat"] is True and used[0]["forced_repeat"] is False
    split.claim_holdout("s", "other-config", "1d", path=p)  # a different config is a different hypothesis


def test_delay_moves_the_fill_one_bar_later():
    idx = pd.date_range("2026-03-03 14:30", periods=8, freq="15min", tz="UTC")
    df = pd.DataFrame({"Open": np.arange(100, 108.0), "High": np.arange(100, 108.0) + 0.5, "Low": np.arange(100, 108.0) - 0.5,
                       "Close": np.arange(100, 108.0) + 0.2, "Volume": 1.0}, index=idx)
    od = [{"i": 1, "side": 1, "type": "market", "stop_dist": 5, "valid_until": 2, "max_bars": 3}]
    a = run_orders(df, od, [{"r": 9, "size": 1}])[0]
    b = run_orders(df, od, [{"r": 9, "size": 1}], delay=1)[0]
    assert a["fill_i"] == 2 and a["fill"] == 102 and b["fill_i"] == 3 and b["fill"] == 103


def test_labels_edge_cases():
    from quantscreen.bt.validate import label_group
    cfg = {"entry": {"rule": "orb"}}
    dev = {"pbo": {"QQQ": {"pbo": 0.2}, "stocks": {"pbo": 0.2}}}
    good = {"n": 100, "expectancy": 0.1, "ci": [0.001, 0.2], "dsr": {"dsr": 0.96}, "costs_doubled": 0.05, "cfd_est_expectancy": 0.02}
    assert label_group(cfg, "QQQ", good, dev)[0] == "Approved"
    assert label_group(cfg, "QQQ", {**good, "n": 99}, dev)[0] == "Watch"
    assert label_group(cfg, "QQQ", {**good, "ci": [-0.001, 0.2]}, dev)[0] == "Watch"
    assert label_group(cfg, "stocks", good, dev)[0] == "Watch"          # survivorship cap
    assert label_group(cfg, "QQQ", good, {"pbo": {"QQQ": {"pbo": 0.5}}})[0] == "Watch"
    assert label_group(cfg, "QQQ", {**good, "cfd_est_expectancy": -0.01}, dev)[0] == "Watch"   # must pay with CFD costs
    assert label_group(cfg, "QQQ", {**good, "expectancy": -0.01, "ci": [-0.1, 0.05]}, dev)[0] == "Rejected"
    assert label_group(cfg, "QQQ", {"n": 0}, dev)[0] == "Rejected"


def test_nearby_varies_each_parameter_once():
    from quantscreen.bt.validate import nearby
    cfg = {"entry": {"rule": "x", "a": 20, "low": 20}, "stop": {"atr_mult": 2.0}, "targets": [{"r": 2, "size": 1.0}], "exit": {"max_bars": 16}}
    v = sorted(c["version"] for c in nearby(cfg))
    assert v == sorted(["nearby entry.a=15", "nearby entry.a=25", "nearby entry.low=15", "nearby entry.low=25",
                        "nearby stop.atr_mult=1.5", "nearby stop.atr_mult=2.5", "nearby targets.0.r=1.5", "nearby targets.0.r=2.5",
                        "nearby exit.max_bars=12", "nearby exit.max_bars=20"])


def test_cluster_bootstrap_is_wider_when_trades_move_together():
    from quantscreen.bt.stats import cluster_bootstrap_ci
    rng = np.random.default_rng(3)
    day_effect = rng.normal(0, 1, 100)
    r = np.repeat(day_effect, 10) + rng.normal(0, 0.1, 1000)  # 10 near-identical trades a day
    days = np.repeat(np.arange(100), 10)
    a = bootstrap_ci(r, 3000)
    b = cluster_bootstrap_ci(r, days, 3000)
    assert (b[1] - b[0]) > 2.5 * (a[1] - a[0])

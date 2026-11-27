"""The wide forward test (validation/forward_wide.json): every menu variant, strict multiple-testing bar, judged once."""
import json

import numpy as np
import pandas as pd

from quantscreen.book import wideboard as W


def trades(n, days, r=0.5, variant="base"):
    t0 = pd.Timestamp("2026-11-30", tz="UTC")
    st = [t0 + pd.Timedelta(days=i % days) for i in range(n)]
    return pd.DataFrame({"variant": variant, "signal_time": st, "exit_time": [s + pd.Timedelta(hours=6) for s in st],
                         "net_r": r + np.random.default_rng(1).normal(0, 0.3, n)})


def test_preregistration_lists_every_menu_variant():
    pre = json.loads(W.WIDE.read_text())
    assert pre["forward_start"] == "2026-11-30" and pre["n_tests"] == sum(len(c["variants"]) for c in pre["cells"]) > 2000
    assert len(pre["cells"]) == 107


def test_strict_bar_is_wider_than_95():
    t = trades(200, 40, r=0.1)
    d = t["signal_time"].dt.floor("D").to_numpy()
    lo1, _ = W.strict_ci(t["net_r"].to_numpy(), d, 1)
    lo2, _ = W.strict_ci(t["net_r"].to_numpy(), d, 2178)
    assert lo2 < lo1
    assert W.strict_ci(np.array([1.0, 2.0]), np.array(["a", "a"]), 10) == (None, None)


def test_judged_only_at_100_trades_and_20_days_and_once():
    cell = {"strategy": "S1", "group": "g", "variants": ["base", "x"]}
    rows = W.variant_rows(cell, trades(150, 5), 2178)  # 150 trades but 5 days: not judged
    base = next(r for r in rows if r["variant"] == "base")
    assert base["status"] == "STILL IN" and next(r for r in rows if r["variant"] == "x")["status"] == "TESTING"
    t = trades(300, 60, r=1.0)
    assert len(W.due_slice(t)) == 100  # 100 trades already span 20+ days
    rows = W.variant_rows(cell, t, 2178)
    assert next(r for r in rows if r["variant"] == "base")["status"] == "KEPT"


def test_before_the_start_everything_is_testing(tmp_path):
    rows = W.run(now=pd.Timestamp("2026-11-28", tz="UTC"), log=lambda *_: None)
    assert rows["counts"]["TESTING"] == rows["n_tests"] and rows["trades"] == 0

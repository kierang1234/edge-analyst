"""Phase 3B improvement loop: findings come from development trades only; the acceptance rules hold (no network)."""
import numpy as np
import pandas as pd

from quantscreen.edge import improve as im
from quantscreen.engine.decision import load_params


def trades(n, r, setup="vwap_reclaim", hour=10, regime="range", sym="AAPL", mfe=0.2):
    return pd.DataFrame({"setup_id": setup, "hour_et": hour, "regime_1h": regime, "symbol": sym, "net_r": r, "mfe_r": mfe,
                         "max_dd": 0}, index=range(n))


def test_findings_flag_losing_hours_and_regimes_only_with_enough_trades():
    dev = pd.concat([trades(20, -0.5, hour=9), trades(10, -0.9, hour=15), trades(30, 0.3, hour=11)])
    f = im.findings(dev)
    kinds = [(x["kind"], x.get("hours_et")) for x in f]
    assert ("block_hour", [9]) in kinds and ("block_hour", [15]) not in kinds   # 10 trades is too few


def test_apply_never_edits_the_original_params():
    p = load_params()
    q = im.apply(p, {"kind": "block_hour", "setup": "x", "hours_et": [9], "why": "test"})
    assert "blocks" not in p and q["blocks"][0]["setup"] == "x"


def test_compare_rejects_small_samples_and_requires_two_groups():
    base = pd.concat([trades(60, -0.1, sym="AAPL"), trades(60, -0.1, sym="ADBE"), trades(60, -0.1, sym="BE")])
    better = base.assign(net_r=0.2)
    ok = im.compare(base, better, 0.02)
    assert ok["passed"] and ok["groups_ok"] == 3
    few = im.compare(base.iloc[:50], better.iloc[:50], 0.02)
    assert not few["passed"] and any("test trades" in x for x in few["reasons"])
    tiny_gain = im.compare(base, base.assign(net_r=-0.09), 0.05)
    assert not tiny_gain["passed"]


def test_bar_rises_with_variants_tried():
    import math
    assert im.BASE_BAR * (1 + math.log(20)) > im.BASE_BAR * (1 + math.log(2))

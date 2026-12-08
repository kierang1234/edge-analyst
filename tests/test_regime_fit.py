"""Which strategies suit today's market (quantscreen/regime_fit.py): labels, the multiple-testing bar, ordering. No network."""
import numpy as np

from quantscreen import regime_fit as R


def _row(sid, n, avg, sd=1.0, regime="downtrend, stressed"):
    se = sd / np.sqrt(n) if n > 1 else None
    rec = {"trades": n, "won_pct": 50.0, "avg_r": avg, "se": se,
           "ci95": None if se is None else [avg - 1.96 * se, avg + 1.96 * se]}
    return {"id": sid, "all": {"trades": 1000, "avg_r": 0.0}, "by_regime": {regime: rec}}


def test_regime_of():
    assert R.regime_of(1.0, 15) == "uptrend, calm"
    assert R.regime_of(0.0, 25) == "downtrend, stressed"
    assert R.regime_of(None, 25) is None and R.regime_of(float("nan"), 15) is None


def test_labels_and_bar():
    reg = "downtrend, stressed"
    assert R.fit_of(_row("a", 400, 0.33), reg, 3.26)["label"] == "suits today"          # 0.33 - 3.26 * 0.05 > 0
    assert R.fit_of(_row("b", 400, 0.12), reg, 3.26)["label"] == "positive, could be luck"  # 95% above 0, not at the strict bar
    assert R.fit_of(_row("c", 400, -0.05), reg, 3.26)["label"] == "loses here"
    assert R.fit_of(_row("d", 20, 0.9), reg, 3.26)["label"] == "too few"
    assert R.fit_of(_row("e", 400, 0.3), None)["label"] == "unknown"
    assert "not a forecast" in R.fit_of(_row("a", 400, 0.33), reg, 3.26)["text"]


def test_ranked_lists_every_strategy_best_first(monkeypatch):
    rows = [_row("loser", 400, -0.1), _row("thin", 10, 1.0), _row("star", 400, 0.33), _row("maybe", 400, 0.12)]
    monkeypatch.setattr(R, "table", lambda: {"strategies": rows, "z_bar": 3.26})
    out = R.ranked("downtrend, stressed", {"maybe"})
    assert [x["id"] for x in out] == ["star", "maybe", "loser", "thin"]
    assert out[1]["live_now"] and not out[0]["live_now"]

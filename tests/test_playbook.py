"""Phase 5: regime rule order, expected R shrinkage, size by edge (validation/playbook.json). No network."""
from quantscreen.edge import playbook as pb


def test_regime_rule_order():
    assert pb.regime_of(30, "trending up", 10) == "high volatility"
    assert pb.regime_of(15, "high-volatility chop", 10) == "chop"
    assert pb.regime_of(15, "trending up", 10) == "trend up"
    assert pb.regime_of(15, "trending down", 50) == "trend down"
    assert pb.regime_of(15, "range", 15) == "quiet / squeeze"
    assert pb.regime_of(None, "range", None) == "range"


def test_shrink_pulls_small_samples_toward_zero():
    assert pb.shrunk(0.5, 10) < 0.1 and abs(pb.shrunk(0.5, 5000) - 0.5) < 0.01


def test_size_by_edge(monkeypatch):
    cells = {"orb": {"all": {"n": 200, "expected_r": 0.1, "p_t1": 0.4}, "trend up": {"n": 80, "expected_r": 0.12, "p_t1": 0.45},
                     "range": {"n": 90, "expected_r": -0.05, "p_t1": 0.3}}}
    monkeypatch.setattr(pb, "expected_table", lambda: cells)
    assert pb.for_card("orb", "trend up", "A+", True)["size_factor"] == 1.0
    assert pb.for_card("orb", "trend up", "B", True)["size_factor"] == 0.5
    assert pb.for_card("orb", "trend up", "A+", False)["size_factor"] == 0.0  # not proven: paper only
    r = pb.for_card("orb", "range", "A+", True)
    assert r["size_factor"] == 0.0 and "<= 0" in r["why"]  # expected R <= 0: zero size even when proven
    assert pb.for_card("orb", "chop", "A", True)["source"].startswith("no trades in this regime")
    assert pb.for_card("other", "range", "A", True)["why"].startswith("untested")

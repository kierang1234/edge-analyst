"""Test ladder: grading each rung and the verdict rules."""
from quantscreen.book.ladder import build, grade, verdict


def T(kind, g):
    return {"kind": kind, "grade": g}


def test_grade():
    assert grade(None) == "MISSING"
    assert grade({"avg_r": -0.01, "ci95": [-0.1, 0.05]}) == "FAIL"
    assert grade({"avg_r": 0.05, "ci95": [-0.01, 0.1]}) == "POSITIVE"
    assert grade({"avg_r": 0.05, "ci95": [0.01, 0.1]}) == "PASS"


def test_verdicts():
    assert verdict([T("dev", "PASS"), T("unseen", "PASS")], {"avg_r": 0.05}) == "CONSISTENT"
    assert verdict([T("dev", "PASS"), T("unseen", "FAIL")], None) == "FAILED ON UNSEEN DATA"
    assert verdict([T("dev", "PASS"), T("locked", "FAIL")], None) == "FAILED ON UNSEEN DATA"
    assert verdict([T("dev", "PASS"), T("unseen", "PASS")], {"avg_r": -0.01}) == "HELD UP, FADED SINCE 2010"
    assert verdict([T("dev", "PASS"), T("dev", "PASS")], None) == "PROMISING, NOT CONFIRMED"  # no unseen data
    assert verdict([T("unseen", "PASS")], None) == "PROMISING, NOT CONFIRMED"  # one rung only
    assert verdict([T("dev", "FAIL"), T("unseen", "PASS"), T("unseen", "PASS")], {"avg_r": 0.1}) == "PROMISING, NOT CONFIRMED"


def test_builds_from_repo_files():
    d = build({}, {})
    assert d["rows"] and all(r["verdict"] for r in d["rows"])
    assert set(d["core"]) <= {r["id"] for r in d["rows"] if r["verdict"] == "CONSISTENT"}

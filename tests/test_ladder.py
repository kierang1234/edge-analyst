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


def test_best_ranks_cautiously():
    from quantscreen.book.ladder import best

    def R(i, v, tests):
        return {"id": i, "name": i, "verdict": v, "hold": "d", "markets": "m", "cost": "CFD", "tests": tests, "since_2010": None, "live": None}

    def U(g, lo, n=100, avg=0.1):
        return {"kind": "unseen", "grade": g, "ci95": [lo, 1], "trades": n, "avg_r": avg}
    rows = [R("A", "CONSISTENT", [U("PASS", 0.05), U("POSITIVE", -0.02)]),
            R("B", "PROMISING, NOT CONFIRMED", [U("PASS", 0.03)]),
            R("C", "FAILED ON UNSEEN DATA", [U("PASS", 0.5), U("FAIL", -0.3)]),
            R("D", "PROMISING, NOT CONFIRMED", [U("POSITIVE", -0.01)]),
            R("E", "CONSISTENT", [{"kind": "dev", "grade": "PASS", "ci95": [0.9, 1], "trades": 10, "avg_r": 1}, U("PASS", 0.04, 50)])]
    b = best(rows)
    assert [x["id"] for x in b] == ["E", "B", "A"]  # C failed unseen data, D has no unseen PASS; dev results don't count
    assert b[2]["worst_lower_95"] == -0.02 and b[0]["rank"] == 1 and b[2]["unseen_trades"] == 200


def test_live_reads_lab_forward_files():
    from quantscreen.book.ladder import _live
    sig = {"scoreboard": {"lab": {"forward_lab_r25": {"cells": [
        {"strategy": "X2501", "group": "etfs_wide", "score": {"trades": 3, "total_r": 1.5, "status": "TESTING"}}]}}}}
    assert _live(("lab", ("forward_lab_r25", "X2501", "etfs_wide")), sig, None) == {"trades": 3, "total_r": 1.5, "status": "TESTING"}
    assert _live(("lab", ("forward_lab_r25", "X2501", "etfs")), sig, None) is None


def test_x2501_since_2010_is_pooled_from_unseen_markets():
    from quantscreen.book.ladder import build
    r = next(r for r in build()["rows"] if r["id"] == "X2501")
    assert r["since_2010"]["trades"] > 0 and r["caveat"]


def test_x4401_reads_its_results_files():
    from quantscreen.book.ladder import build
    r = next(r for r in build()["rows"] if r["id"] == "X4401")
    assert [t["grade"] for t in r["tests"]] == ["PASS", "PASS", "POSITIVE"] and r["verdict"] == "PROMISING, NOT CONFIRMED"


def test_b3_has_its_round46_replication_rung():
    d = build({}, {})
    b3 = next(r for r in d["rows"] if r["id"] == "B3")
    assert len(b3["tests"]) == 2 and all(t["kind"] == "unseen" for t in b3["tests"])
    assert b3["tests"][1]["grade"] != "MISSING"

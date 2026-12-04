"""The +R leaderboard: ranks every virtually traded strategy, labels small samples, never double-counts journal copies."""
from quantscreen.book.plus_r import build, label


def test_rank_labels_and_no_double_count():
    signals = {"scoreboard": {"built": "2026-12-04 12:11", "rows": [
        {"strategy": "S20", "group": "stocks", "name": "a", "trades": 29, "total_r": 2.88, "won": 19, "status": "TESTING"},
        {"strategy": "S1", "group": "stocks", "name": "b", "trades": 40, "total_r": -10.8, "won": 10, "status": "DROPPED"},
        {"strategy": "S9", "group": "etfs", "name": "c", "trades": 0, "total_r": 0, "status": "TESTING"}],
        "x1701": {"cells": [{"strategy": "X1701", "group": "cfd_proxies", "score": {"trades": 2, "total_r": 0.95, "won": 2, "status": "TESTING"}}]},
        "lab": {"forward_lab_r19": {"cells": [{"strategy": "X1901", "group": "indices", "score": {"trades": 120, "total_r": 6.0, "won": 70}}]}}}}
    tracker = {"built": "x", "rows": [{"id": "H1", "name": "h", "hold": "intraday", "closed": 8, "win_pct": 37.5, "total_r": -1.591, "status": "TESTING"}]}
    paper = {"by_strategy": {"live.S43": {"n": 12, "win_rate": 50.0, "total_r": 1.2}, "fwd.S20.stocks": {"n": 29, "total_r": 2.88}}}
    d = build(signals, tracker, paper)
    assert [r["strategy"] for r in d["plus_r"]] == ["X1901", "S20", "live.S43", "X1701"]
    assert d["plus_r"][0]["label"] == "at its judging point" and d["plus_r"][1]["label"] == "too few to judge"
    assert [r["strategy"] for r in d["minus_r"]] == ["H1", "S1"] and d["minus_r"][1]["label"] == "progress, not evidence"
    assert d["waiting"] == 1 and d["trades_all"] == 29 + 40 + 2 + 120 + 8 + 12  # the fwd.* journal copy isn't counted again
    assert d["plus_r"][1]["avg_r"] == round(2.88 / 29, 3) and d["plus_r"][2]["won_pct"] == 50.0


def test_labels():
    assert label(898, 2) == "only 2 signal days: too few to judge" and label(10, 1) == "too few to judge"
    assert label(0) == "too few to judge" and label(30) == "progress, not evidence" and label(100) == "at its judging point"

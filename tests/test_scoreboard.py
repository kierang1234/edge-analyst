"""Scoreboard rules (validation/forward_all.json, fixed 23 Nov 2026 before any forward data)."""
import json
from pathlib import Path

import pandas as pd

from quantscreen.book.scoreboard import build, dropped_ids, score

ROOT = Path(__file__).resolve().parents[1]


def trades(rs):
    return pd.DataFrame({"net_r": rs, "exit_time": pd.date_range("2026-11-24 15:00", periods=len(rs), freq="D", tz="UTC")})


def test_testing_under_30_whatever_the_result():
    assert score(trades([-1.0] * 29))["status"] == "TESTING"
    assert score(None)["status"] == "TESTING"


def test_dropped_at_the_first_check_below_zero_and_stays_dropped():
    s = score(trades([-1.0] * 30 + [5.0] * 20))  # the late winners don't bring it back
    assert s["status"] == "DROPPED" and s["dropped_at"]["trade"] == 30


def test_still_in_when_never_below_zero_from_30_on():
    assert score(trades([1.0, -0.5] * 20))["status"] == "STILL IN"


def test_judged_once_at_100():
    t = trades([1.0, -0.5] * 50)
    assert score(t, {"pass": True})["status"] == "KEPT"
    assert score(t, {"pass": False, "net_r": 0.25})["status"] == "DROPPED"


def test_order_is_by_exit_time_not_input_order():
    t = trades([-1.0] * 30 + [2.0] * 30)
    t["exit_time"] = t["exit_time"].iloc[::-1].to_numpy()  # the winners closed first
    assert score(t)["status"] == "STILL IN"


def test_build_and_dropped_ids():
    fa = {"built": "x", "forward_start": "2026-11-24", "cells": [{"strategy": "S43", "group": "cfd_proxies", "score": score(trades([-1.0] * 30))},
                                                             {"strategy": "S1", "group": "stocks", "score": score(trades([1.0] * 5))}]}
    fb = {"forward_start": "2026-11-23", "cells": [{"strategy": "S43", "group": "cfd_proxies"}, {"strategy": "X702", "group": "cfd_proxies"}]}
    sb = build(fa, fb)
    assert [r["strategy"] for r in sb["rows"]] == ["S1", "X702", "S43"]  # testing first, dropped last; S43 not twice
    assert dropped_ids(sb, "cfd_proxies") == {"S43"} and dropped_ids(sb, "stocks") == set()


def test_preregistration_covers_the_book_and_is_frozen():
    pre = json.loads((ROOT / "validation" / "forward_all.json").read_text())
    assert pre["forward_start"] == "2026-11-23" and len(pre["cells"]) >= 100
    assert all(c["variant"] and (ROOT / c["spec_file"]).exists() for c in pre["cells"])


def test_lab_endpoint_reads_entries_newest_first(tmp_path, monkeypatch):
    from app import server
    docs = tmp_path / "docs"
    docs.mkdir()
    (docs / "STRATEGY_LAB.md").write_text("# Strategy lab\nintro\n\n## 2026-11-24\n- one\n\n## 2026-11-25\n- two\n")
    monkeypatch.setattr(server, "__file__", str(tmp_path / "app" / "server.py"))
    d = server.strategy_lab()
    assert d["exists"] and d["entries"][0].startswith("## 2026-11-25") and len(d["entries"]) == 2 and "intro" in d["header"]


def test_judge_with_one_signal_day_fails_without_crashing():
    """100+ trades all signalled on one day (a wide stock list on a busy day): the day-blocked interval is undefined, so the
    fixed rule (interval above 0) fails; it used to crash the whole scoreboard with round(None) (25 Nov 2026)."""
    import pandas as pd
    from quantscreen.book.forward import judge
    from quantscreen.book.scoreboard import score
    t = pd.DataFrame({"net_r": [0.5] * 120, "signal_time": ["2026-11-24 14:30+00:00"] * 120,
                      "exit_time": ["2026-11-24 21:00+00:00"] * 120})
    v = judge(t, per_month=50)
    assert v["ci95"] == [None, None] and v["pass"] is False
    assert score(t, v)["status"] == "DROPPED"


def test_judgement_waits_for_20_signal_days_except_cells_judged_before():
    """forward_all amendment 2 (25 Nov 2026): 100 trades AND 20 signal days; S19 keeps its old-rule verdict."""
    import json
    from quantscreen.book.forward import ALL, judge_due
    pre = json.loads(ALL.read_text())
    assert pre["judge_min_signal_days"] == 20 and [a["n"] for a in pre["amendments"]] == [1, 2, 3] and pre["freeze_closed_trades"]
    cell = {"strategy": "S24", "group": "cfd_proxies"}
    assert not judge_due(pre, cell, 99, 40)
    assert not judge_due(pre, cell, 141, 1)
    assert judge_due(pre, cell, 100, 20)
    assert judge_due(pre, {"strategy": "S19", "group": "stocks"}, 141, 1)  # judged under the old rule: stays judged
    assert judge_due({}, cell, 100, 1)  # other pre-registrations (forward_book) keep the plain 100-trade rule


def test_old_rule_cell_keeps_its_recorded_verdict_and_others_are_judged_once():
    """26 Nov 2026: S19 stocks was re-judged nightly on its growing trade list and turned KEPT; amendment 2 says it stays DROPPED.
    Any other cell is judged once, on the trades up to the point the judgement became due."""
    import json
    import numpy as np
    import pandas as pd
    from quantscreen.book.forward import ALL, the_verdict
    from quantscreen.book.scoreboard import score
    pre = json.loads(ALL.read_text())
    days = pd.date_range("2026-11-23", periods=2, tz="UTC")
    t = pd.DataFrame({"signal_time": np.repeat(days, 120), "exit_time": pd.date_range("2026-11-24", periods=240, freq="h", tz="UTC"),
                      "net_r": np.r_[np.full(120, 0.3), np.full(120, 0.5)]})
    v = the_verdict(pre, {"strategy": "S19", "group": "stocks"}, t, 50)
    assert v["pass"] is False and score(t, v)["status"] == "DROPPED"
    # plain 100-trade rule: the first 100 trades lose, later ones win; the verdict uses the first 100 only
    sd = pd.date_range("2026-11-23", periods=200, freq="D", tz="UTC")
    t2 = pd.DataFrame({"signal_time": sd, "exit_time": sd + pd.Timedelta(hours=6),
                       "net_r": np.r_[np.tile([-1.0, 0.5], 50), np.full(100, 2.0)]})
    v2 = the_verdict({}, {"strategy": "S24", "group": "cfd_proxies"}, t2, 50)
    assert v2["trades"] == 100 and v2["pass"] is False


def _t(**k):
    import pandas as pd
    base = {"variant": "v", "symbol": "XLB", "side": -1, "signal_time": "2026-11-25T15:30:00Z", "fill_time": "2026-11-25T16:30:00Z",
            "exit_time": "2026-11-25T20:30:00Z", "fill": 90.0, "stop": 91.0, "exit_reason": "stop", "gross_r": -1.0, "net_r": -1.1}
    return pd.DataFrame([{**base, **k}])


def test_freeze_keeps_counted_trades(tmp_path):
    import pandas as pd
    from quantscreen.book.forward import freeze, write_frozen
    p, cell = tmp_path / "f.csv.gz", {"strategy": "S8", "group": "etfs_1h"}
    store = {}
    a = freeze(_t(), cell, p, pd.Timestamp("2026-11-26", tz="UTC"), store)
    write_frozen(store)
    assert len(a) == 1
    # the next night Yahoo revised the bars: the trade is gone, a moved copy overlaps it, and a later trade is new
    night2 = pd.concat([_t(signal_time="2026-11-25T16:30:00Z", fill_time="2026-11-25T17:30:00Z", net_r=0.5),
                        _t(signal_time="2026-11-27T15:30:00Z", fill_time="2026-11-27T16:30:00Z", exit_time="2026-11-27T19:00:00Z", net_r=2.0)])
    store = {}
    b = freeze(night2, cell, p, pd.Timestamp("2026-11-28", tz="UTC"), store)
    write_frozen(store)
    assert list(b["net_r"]) == [-1.1, 2.0]  # the first count stands, the overlapping copy isn't counted, the new one is
    # a changed exit for a frozen trade doesn't change it; another cell's trades are untouched
    c = freeze(_t(net_r=3.0), cell, p, pd.Timestamp("2026-11-29", tz="UTC"), {})
    assert sorted(c["net_r"]) == [-1.1, 2.0]
    assert len(freeze(_t(), {"strategy": "S9", "group": "etfs_1h"}, p, pd.Timestamp("2026-11-29", tz="UTC"), {})) == 1


def test_freeze_off_without_the_amendment():
    from quantscreen.book.forward import freeze, frozen_path
    assert frozen_path({"id": "x"}) is None
    t = _t()
    assert freeze(t, {"strategy": "S8", "group": "g"}, None, None) is t

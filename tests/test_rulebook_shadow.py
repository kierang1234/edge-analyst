import json

import pandas as pd

from quantscreen.engine.smc import shadow as SH
from quantscreen.journal import Journal

NOW = pd.Timestamp("2026-12-14 15:30", tz="UTC")  # Monday 10:30 New York


def _res(ok_rr=True, plan=True, market="US100", strategy="U3"):
    steps = [{"key": "bias", "ok": True, "required": True}, {"key": "sweep", "ok": True, "required": True},
             {"key": "bos", "ok": True, "required": True}, {"key": "zone", "ok": True, "required": True},
             {"key": "smt", "ok": False, "required": False}, {"key": "rr", "ok": ok_rr, "required": True}]
    return {"market": market, "strategy": strategy, "supported": True, "replay": None, "steps": steps,
            "plan": {"side": "long", "entry": 100.0, "stop": 99.0, "t1": 101.0, "t2": 102.0} if plan else {}}


def _bars(path, start="2026-12-14 15:35"):
    idx = pd.date_range(start, periods=len(path), freq="5min", tz="UTC")
    return pd.DataFrame([{"Open": o, "High": h, "Low": l, "Close": c} for o, h, l, c in path], index=idx)


def test_record_once_and_upgrade_to_pass(tmp_path):
    j = Journal(tmp_path / "j.db")
    assert SH.record(_res(ok_rr=False), NOW, j) == "plan"
    assert SH.record(_res(ok_rr=False), NOW + pd.Timedelta(minutes=15), j) == "plan"
    later = NOW + pd.Timedelta(minutes=30)
    SH.record(_res(ok_rr=True), later, j)
    with j.conn() as c:
        rows = [dict(r) for r in c.execute("SELECT * FROM rulebook_shadow").fetchall()]
    assert len(rows) == 1 and rows[0]["verdict"] == "PASS" and rows[0]["created_utc"] == int(later.timestamp())
    assert json.loads(rows[0]["steps"])["smt"] is False  # optional rules are kept but never make a FAIL


def test_not_live_is_not_recorded_and_funnel_counts(tmp_path):
    j = Journal(tmp_path / "j.db")
    assert SH.record({**_res(), "replay": "market closed"}, NOW, j) is None
    r = _res(plan=False)
    r["steps"][1]["ok"] = False
    assert SH.record(r, NOW, j) == "funnel"
    assert SH.summary(j)["funnel"] == {"U3": {"sweep": 1}}


def test_simulate_rules():
    plan = {"side": "long", "entry": 100.0, "stop": 99.0, "t2": 102.0}
    created = int(pd.Timestamp("2026-12-14 15:30", tz="UTC").timestamp())
    # 15:35 UTC = 10:35 NY: no fill until the 3rd bar, then target
    path = [(101, 101.5, 100.5, 101)] * 2 + [(100.5, 100.6, 99.9, 100.2), (100.2, 102.1, 100.1, 102)]
    tail = [(102, 102, 102, 102)] * 70  # runs past 15:55 NY so the day is complete
    assert SH.simulate(plan, _bars(path + tail), created)["gross_r"] == 2.0
    # a bar touching both stop and target: stop first
    both = [(100.5, 102.5, 98.5, 101)]
    assert SH.simulate(plan, _bars(both + tail), created)["exit_reason"] == "stop"
    # never filled
    assert SH.simulate(plan, _bars([(101, 101.2, 100.5, 101)] + tail), created)["exit_reason"] == "not filled"
    # day not over yet: wait
    assert SH.simulate(plan, _bars(path), created) is None


def test_no_lookahead_bars_before_the_plan_are_ignored():
    plan = {"side": "long", "entry": 100.0, "stop": 99.0, "t2": 102.0}
    created = int(pd.Timestamp("2026-12-14 15:45", tz="UTC").timestamp())
    early = [(100, 102.5, 99.5, 102)] * 2      # 15:35 and 15:40: before the plan existed
    rest = [(101, 101.2, 100.5, 101)] * 72
    assert SH.simulate(plan, _bars(early + rest), created)["exit_reason"] == "not filled"


def test_settle_and_summary(tmp_path):
    j = Journal(tmp_path / "j.db")
    SH.record(_res(ok_rr=False), NOW, j)
    path = [(100.5, 100.6, 99.9, 100.2), (100.2, 102.1, 100.1, 102)] + [(102, 102, 102, 102)] * 72
    assert SH.settle(j, fetch=lambda m: _bars(path), log=lambda *_: None) == 1
    s = SH.summary(j)
    assert s["fail"]["filled"] == 1 and s["fail"]["avg_gross_r"] == 2.0 and s["fail"]["avg_net_r"] < 2.0
    assert s["by_failed_rule"][0]["rule"] == "rr" and s["fail"]["label"] == "far too few to judge"


def test_run_outside_session_does_nothing():
    assert SH.run(pd.Timestamp("2026-12-12 15:30", tz="UTC"), check=lambda m, s: 1 / 0)["skipped"]

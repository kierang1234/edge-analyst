import json

import numpy as np
import pandas as pd

from quantscreen.bt import judge as J


def trades(net, cost=0.1):
    days = pd.date_range("2026-11-23", periods=len(net), freq="6h", tz="UTC")
    return pd.DataFrame({"signal_time": days, "exit_time": days + pd.Timedelta(days=2), "net_r": net, "gross_r": np.asarray(net, float) + cost})


def row(t, hid="h"):
    return {"id": hid, "unit": "trades", "progress": {"trigger": 100, "n": len(t)}, "trades": t}


def test_nothing_is_judged_before_the_trigger():
    assert J.judge(trades([1.0] * 99), 100) is None


def test_verdicts_follow_the_criteria():
    assert J.judge(trades([-1.0, 0.5] * 50), 100)["verdict"] == "Rejected"
    assert J.judge(trades([-1.0, 1.05] * 50), 100)["verdict"] == "Watch"  # positive, but the range includes 0
    assert J.judge(trades([-0.2, 1.0] * 50), 100)["verdict"] == "Passed the first checks"
    assert J.judge(trades([0.05] * 100, cost=0.1), 100)["verdict"] == "Watch"  # gone once costs are doubled


def test_only_the_first_hundred_to_close_count_with_ties():
    t = trades([-1.0] * 100 + [5.0] * 50)
    assert J.judge(t, 100)["trades"] == 100 and J.judge(t, 100)["avg_r"] == -1.0
    t.loc[100, "exit_time"] = t.loc[99, "exit_time"]
    assert J.judge(t.sample(frac=1, random_state=1), 100)["trades"] == 101


def test_a_judgement_is_made_once_and_never_changes(tmp_path):
    p = tmp_path / "j.json"
    first = J.apply([row(trades([-1.0] * 100))], p)[0]["judged"]
    again = J.apply([row(trades([2.0] * 200))], p)[0]["judged"]
    assert first["verdict"] == again["verdict"] == "Rejected" and json.loads(p.read_text())["h"] == first
    assert J.apply([row(trades([1.0] * 5), "new")], p)[0]["judged"] is None

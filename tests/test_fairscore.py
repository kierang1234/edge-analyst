"""The fair score (quantscreen/book/fairscore.py): finished signals only; it never changes a status."""
import json

import pandas as pd

from quantscreen.book import fairscore as F
from quantscreen.book import wideboard as W
from quantscreen.book.forward import ALL
from quantscreen.book.scoreboard import build, score

NOW = pd.Timestamp("2026-12-31 04:00", tz="UTC")


def frame(rows):
    return pd.DataFrame([{"variant": "base", "signal_time": pd.Timestamp(s, tz="UTC"), "exit_time": pd.Timestamp(x, tz="UTC"), "net_r": r} for s, x, r in rows])


def test_cutoff_counts_new_york_sessions_and_ignores_the_unfinished_day():
    assert str(F.cutoff(NOW, 1).date()) == "2026-12-23"  # sessions after it: 24, 28, 29, 30 Dec (25th is a holiday, the 31st isn't over)
    assert F.cutoff(NOW, 15) < F.cutoff(NOW, 5)


def test_only_finished_signals_count_whatever_their_result():
    old, new = "2026-11-24", "2026-12-15"
    t = frame([(old, "2026-11-26", -1.0), (old, "2026-12-15", 3.0), (new, "2026-12-16", -1.0), (new, "2026-12-17", 2.0)])
    f = F.fair(t, 15, NOW)
    assert f["trades"] == 2 and f["avg_r"] == 1.0 and not f["enough"]
    assert F.fair(t, None, NOW) is None and F.fair(None, 15, NOW)["trades"] == 0


def test_every_registered_cell_has_a_known_hold():
    holds = {c["strategy"]: F.max_hold(c) for c in json.loads(ALL.read_text())["cells"]}
    assert holds["S1"] == 15 and holds["S2"] == 20 and holds["S19"] == 1 and holds["S30"] == 60 and holds["S43"] == 1
    assert all(h for h in holds.values())


def test_no_trade_outlives_its_rules_longest_hold():
    """On the real frozen forward trades: every closed trade fits inside hold + MARGIN sessions, or the cut-off would be wrong."""
    from quantscreen.book.forward import FROZEN_DIR
    from research.forward import trading_days
    t = pd.read_csv(FROZEN_DIR / "frozen_forward_all_v1.csv.gz")
    holds = {(c["strategy"], c["group"]): F.max_hold(c) for c in json.loads(ALL.read_text())["cells"]}
    for (s, g), x in t.groupby(["strategy", "group"]):
        a, b = (pd.to_datetime(x[k], utc=True).dt.tz_localize(None).dt.normalize() for k in ("signal_time", "exit_time"))
        worst = max(len(trading_days(p + pd.Timedelta(days=1), q)) for p, q in set(zip(a, b)))
        assert worst <= holds[(s, g)] + F.MARGIN, (s, g, worst)


def test_status_is_untouched_by_a_good_fair_score():
    t = frame([("2026-11-24", "2026-11-25", -1.0)] * 30 + [("2026-11-24", "2026-12-15", 5.0)] * 30)
    cell = {"strategy": "S1", "group": "stocks", "score": score(t), "fair": F.fair(t, 15, NOW)}
    row = build({"cells": [cell]}, None)["rows"][0]
    assert row["status"] == "DROPPED" and row["fair"]["avg_r"] == 2.0


def test_wide_summary_lists_dropped_variants_that_are_positive_when_finished():
    t = frame([("2026-11-30", "2026-12-01", -1.0)] * 30 + [("2026-11-30", "2026-12-21", 5.0)] * 30)
    cell = {"strategy": "S1", "group": "stocks", "variants": ["base"], "spec_file": "setups/book/S1_v1.json"}
    rows = W.variant_rows(cell, t, 2178, pd.Timestamp("2027-01-08 04:00", tz="UTC"))
    s = F.summary(rows)
    assert rows[0]["status"] == "DROPPED" and s["dropped_but_positive"] == 1 and s["list"][0]["fair"]["avg_r"] == 2.0

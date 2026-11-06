import json

import pandas as pd

from app.trade_extract import analysis_part, normalise
from quantscreen.journal.chart import path_stats, plan_chart
from quantscreen.journal.explain import _snapshot, context, explain, is_mine, outcome

BASE = dict(id=1, source="scan", setup_id="s", market="QQQ", price_feed="QQQ", price_shift=0.0, settle_tf="15m", direction="long",
            entry_type="stop", entry=100.0, stop=99.0, tp1=102.0, tp2=None, trigger_window_bars=4, max_hold_bars=8,
            created_utc=int(pd.Timestamp("2026-11-02 14:30", tz="UTC").timestamp()), status="settled", taken=0, off_system=0)


def bars(prices):
    idx = pd.date_range("2026-11-02 14:00", periods=len(prices), freq="15min", tz="UTC")
    return pd.DataFrame({"Open": [p[0] for p in prices], "High": [p[1] for p in prices], "Low": [p[2] for p in prices],
                         "Close": [p[3] for p in prices]}, index=idx)


def test_mine_vs_system():
    assert not is_mine(BASE)
    assert is_mine({**BASE, "taken": 1}) and is_mine({**BASE, "source": "manual"}) and is_mine({**BASE, "source": "import"})


def test_outcome_matches_win_rate_rule():
    assert outcome({**BASE, "exit_reason": "tp1", "realised_r": 0.01}) == "win"
    assert outcome({**BASE, "exit_reason": "stop", "realised_r": -1.0}) == "loss"
    assert outcome({**BASE, "exit_reason": "not_triggered"}) == "not triggered"
    assert outcome({**BASE, "status": "open"}) == "open"


def test_explain_stop_after_nearly_reaching_target():
    p = {**BASE, "triggered": 1, "exit_reason": "stop", "exit_price": 99.0, "mfe_r": 1.8, "mae_r": 1.0, "gross_r": -1.0, "realised_r": -1.05}
    text = " ".join(explain(p, {"bars_held": 3}))
    assert "Stopped out after 45 minutes" in text and "close to the 2.0R target" in text and "costs took 0.05R" in text


def test_explain_gap_through_stop_and_not_triggered():
    gap = {**BASE, "triggered": 1, "exit_reason": "stop", "exit_price": 98.5, "mfe_r": 0.1, "mae_r": 1.5, "realised_r": -1.5}
    assert any("gapped through the stop" in s for s in explain(gap))
    nt = {**BASE, "triggered": 0, "exit_reason": "not_triggered"}
    assert "closest it came was 0.30R" in " ".join(explain(nt, {"closest_r": 0.3}))


def test_path_stats_and_chart_markers():
    b = bars([(99, 99.5, 98.8, 99.2)] * 3 + [(99.2, 100.3, 99.1, 100.2), (100.2, 101.5, 99.6, 101.0), (101, 102.2, 100.8, 102)] + [(102, 102.1, 101.9, 102)] * 3)
    t = lambda k: int(b.index[k].timestamp())
    p = {**BASE, "triggered": 1, "trigger_utc": t(3), "fill_price": 100.0, "exit_utc": t(5), "exit_price": 102.0, "exit_reason": "tp1", "realised_r": 2.0}
    ps = path_stats(p, b)
    assert ps["bars_held"] == 3 and abs(ps["mfe_r"] - 2.2) < 1e-9 and abs(ps["mae_r"] - 0.9) < 1e-9
    ch = plan_chart(p, fetch=lambda feed, tf, shift: b)
    assert [m["text"].split()[0] for m in ch["markers"]] == ["Plan", "Entry", "Exit"]
    assert {l["title"] for l in ch["lines"]} == {"Entry", "Stop", "Target 1"} and len(ch["bars"]) == len(b)


def test_never_filled_closest_approach():
    b = bars([(99, 99.5, 98.8, 99.2)] * 3 + [(99.2, 99.7, 99.0, 99.5)] * 4)
    p = {**BASE, "triggered": 0, "exit_reason": "not_triggered"}
    assert abs(path_stats(p, b)["closest_r"] - 0.3) < 1e-9  # high 99.7 vs a 100 stop entry, 1 point of risk


def test_truncated_snapshot_still_gives_the_reasoning():
    full = json.dumps({"verdict": "WAIT", "trend_label": "1H up", "pros": ["EMA stack up", "RVOL 2x"], "cons": ["Into resistance"],
                       "plan": {"rule": "breakout"}, "filler": "x" * 5000})
    cut = full[:4000]
    s = _snapshot(cut)
    assert s["pros"] == ["EMA stack up", "RVOL 2x"] and s["trend_label"] == "1H up" and s["_truncated"]
    assert context({**BASE, "snapshot": full})["rule"] == "breakout"


def test_screenshot_analysis_keeps_only_known_confluences():
    a = analysis_part({"confluences_seen": ["VWAP", "Made up", "VWAP"], "indicators": ["9 EMA"], "chart_analysis": "Entry at VWAP retest"})
    assert a == {"confluences_seen": ["VWAP"], "indicators": ["9 EMA"], "chart_analysis": "Entry at VWAP retest"}
    n = normalise({"instrument": "US Tech 100", "direction": "long", "entry_price": 1, "stop_loss": 0.5, "confluences_seen": ["Liquidity sweep"]})
    assert n["confluences_seen"] == ["Liquidity sweep"]


def test_hand_entries_settle_and_chart_on_a_real_feed():
    from quantscreen.journal.explain import feed_for
    from quantscreen.journal.settle import settle_open
    assert feed_for("US100") == "^NDX" and feed_for("GOLD") == "GC=F" and feed_for("NVDA") == "NVDA"
    seen = []
    b = bars([(99, 99.5, 98.8, 99.2)] * 3 + [(99.2, 100.3, 99.1, 100.2)] * 12)
    ch = plan_chart({**BASE, "source": "manual", "price_feed": "US100", "triggered": 0, "status": "open"},
                    fetch=lambda feed, tf, shift: (seen.append(feed), b)[1])
    assert seen == ["^NDX"] and ch["bars"]

    class J:
        def plans(self, *a, **k):
            return [{**BASE, "id": 9, "source": "manual", "price_feed": "US100", "status": "open", "price_shift": 0.0}]

        def update_plan(self, *a, **k):
            pass
    got = []
    settle_open(J(), fetch=lambda feed, tf, shift: (got.append(feed), b)[1])
    assert got == ["^NDX"]


def test_trade_outside_the_feeds_hours_is_not_measured_from_the_wrong_bars():
    b = bars([(99, 99.5, 98.8, 99.2)] * 8)  # bars 14:00-15:45 only
    late = int(pd.Timestamp("2026-11-02 20:00", tz="UTC").timestamp())
    p = {**BASE, "source": "manual", "triggered": 1, "trigger_utc": late, "exit_utc": late + 3600, "fill_price": 100.0,
         "exit_price": 101.0, "exit_reason": "manual", "realised_r": 1.0}
    assert path_stats(p, b) == {"no_bars": True}
    ch = plan_chart(p, fetch=lambda feed, tf, shift: b)
    assert [m["text"].split()[0] for m in ch["markers"]] == ["Plan"] and "Entry, Exit" in ch["note"]
    assert any("can't be measured" in s for s in explain(p, ch["path"]))

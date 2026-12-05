"""Research desk memory: views are recorded, settled 5 completed sessions later against US500, and summarised honestly."""
import pandas as pd
import pytest

from quantscreen import deskmemory as M


def _closes(start="2026-11-02", n=12, step=1.0, base=100.0):
    idx = pd.bdate_range(start, periods=n)
    return pd.Series([base + i * step for i in range(n)], index=idx)


def test_settles_from_the_first_close_after_the_view():
    c, b = _closes(step=1.0), _closes(step=0.5)
    made = pd.Timestamp("2026-11-03 22:00").timestamp()  # after Tuesday's close: entry is Wednesday's close
    out = M.settle_one({"created_utc": made, "lean": "short"}, c, b)
    assert out["state"] == "settled" and out["entry_date"] == "2026-11-04" and out["exit_date"] == "2026-11-11"
    assert out["ret"] == pytest.approx(5 / 102, abs=1e-5) and out["signed"] == pytest.approx(-5 / 102, abs=1e-5)


def test_a_view_waits_for_five_sessions():
    c = _closes(n=4)
    assert M.settle_one({"created_utc": pd.Timestamp("2026-11-01").timestamp(), "lean": "long"}, c, c)["state"] == "open"


def test_record_settle_and_summary(tmp_path):
    db = tmp_path / "v.db"
    old = pd.Timestamp("2026-11-02 12:00").timestamp()
    M.record("us100", "Long", "next 5 sessions", "trend up", now=old, path=db)
    M.record("GOLD", "neutral", "this week", "no edge", now=old, path=db)
    with pytest.raises(ValueError):
        M.record("OIL", "buy", "x", "y", path=db)
    df = pd.DataFrame({"US100": _closes(step=1.0), "GOLD": _closes(step=-1.0), "US500": _closes(step=0.2)})
    assert M.settle(db, closes_fn=lambda syms: df) == 2
    vs = M.rows(db)
    s = M.summary(vs)
    assert s["settled_directional"] == 1 and s["right_pct"] == 100.0 and s["neutral"] == 1 and "too few" in s["label"]
    us = next(v for v in vs if v["market"] == "US100")
    assert "went its way" in M.lesson(us) and "US500" in M.lesson(us)
    assert "not scored" in M.lesson(next(v for v in vs if v["market"] == "GOLD"))

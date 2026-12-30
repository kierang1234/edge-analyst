import pandas as pd

from quantscreen.journal import Journal
from quantscreen.news import drift, picks as N

T0 = pd.Timestamp("2026-12-30 19:00:46", tz="UTC")
Q = lambda *_: None  # noqa: E731


def _bars(until="20:55", drop_at=None):
    ix = pd.date_range("2026-12-30 18:30", f"2026-12-30 {until}", freq="5min", tz="UTC", inclusive="left")
    c = pd.Series(100.0, index=ix)
    c[ix >= pd.Timestamp("2026-12-30 19:05", tz="UTC")] = 99.8        # falls 0.2% in the first 15 minutes
    if drop_at:
        c[ix >= pd.Timestamp(f"2026-12-30 {drop_at}", tz="UTC")] = 99.5
    return pd.DataFrame({"Open": c, "High": c + 0.02, "Low": c - 0.02, "Close": c})


def _journal(tmp_path):
    j = Journal(tmp_path / "j.db")
    with j.conn() as c:
        c.execute("CREATE TABLE news_items (id TEXT, first_seen_utc INTEGER, title TEXT, tickers TEXT, markets TEXT, url TEXT)")
        c.execute("INSERT INTO news_items VALUES ('fed', ?, 'Minutes', '', 'DE40,GOLD,US100', 'http://x')", (int(T0.timestamp()),))
    return j


def test_levels_match_the_registered_rule_and_use_no_later_bar():
    assert N.levels(_bars("19:15"), T0)["status"] == "waiting"
    early, full = N.levels(_bars("19:25"), T0), drift.trade(_bars(drop_at="20:00"), T0, "GOLD", "GLD")
    assert early["side"] == full["side"] == -1
    assert (early["entry"], early["stop"], early["entry_utc"]) == (full["entry"], full["stop"], full["entry_utc"])


def test_take_once_then_settle(tmp_path):
    j = _journal(tmp_path)
    ps = N.take("http://x", j, lambda f: _bars("19:25"), log=Q)
    assert [p["market"] for p in ps] == ["GOLD", "US100"] and all(p["direction"] == "short" and p["status"] == "pending" for p in ps)
    assert [p["id"] for p in N.take("fed", j, lambda f: _bars("19:25"), log=Q)] == [p["id"] for p in ps]
    assert N.settle(j, lambda f: _bars("20:30"), log=Q) == 0           # session still running
    assert N.settle(j, lambda f: _bars(drop_at="20:00"), log=Q) == 2
    p = j.get(ps[0]["id"])
    assert p["status"] == "settled" and p["exit_reason"] == "time" and 0 < p["realised_r"] < p["gross_r"]

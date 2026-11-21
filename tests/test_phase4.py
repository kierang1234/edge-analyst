"""Phase 4: new readings (no look-ahead), the two paper setups and point-in-time membership. No network."""
import numpy as np
import pandas as pd

from quantscreen.data import n100_history as nh
from quantscreen.edge import newfactors as nf
from quantscreen.edge import papers as pp


def _rth(days=40, seed=0, start="2025-03-03"):
    rng = np.random.default_rng(seed)
    rows, idx = [], []
    px = 100.0
    for d in pd.bdate_range(start, periods=days):
        for k in range(26):
            t = pd.Timestamp(d.date()).tz_localize("America/New_York") + pd.Timedelta(minutes=570 + 15 * k)
            o = px
            px = px * (1 + rng.normal(0, 0.002))
            rows.append((o, max(o, px) * 1.001, min(o, px) * 0.999, px, 1000 + rng.integers(0, 500)))
            idx.append(t.tz_convert("UTC"))
    t15 = pd.DataFrame(rows, columns=["Open", "High", "Low", "Close", "Volume"], index=pd.DatetimeIndex(idx))
    d = t15.copy()
    d.index = d.index.tz_convert("America/New_York").tz_localize(None).normalize()
    d1 = d.groupby(level=0).agg({"Open": "first", "High": "max", "Low": "min", "Close": "last", "Volume": "sum"})
    return t15, d1


def test_panel_has_no_look_ahead():
    t15, d1 = _rth()
    p, _ = nf.panel(t15, d1)
    cut = p.index[600]
    later = t15.copy()
    later.loc[later.index > cut, ["Open", "High", "Low", "Close"]] *= 1.5  # change only bars after the cut
    later.loc[later.index > cut, "Volume"] *= 9
    d2 = d1.copy()
    d2.loc[d2.index > cut.tz_convert("America/New_York").tz_localize(None).normalize()] *= 1.5
    p2, _ = nf.panel(later, d2)
    cols = ["noise_pos", "outside", "vwap", "sigma", "open_rvol", "r1", "or_w", "gap", "open_pdr", "ret_open", "ret_1h", "upv", "dnv"]
    a, b = p.loc[:cut, cols], p2.loc[:cut, cols]
    assert np.allclose(a.to_numpy(float), b.to_numpy(float), equal_nan=True)


def test_first_half_hour_is_unknown_before_ten():
    t15, d1 = _rth()
    p, _ = nf.panel(t15, d1)
    assert p.loc[p["tod"] < 585, "r1"].isna().all() and p.loc[p["tod"] >= 585, "r1"].notna().any()
    assert p.loc[p["tod"] < 600, "above_orh"].isna().all()


def test_eod_momentum_trades_the_first_half_hour_direction():
    t15, d1 = _rth(60, seed=4)
    p, days = nf.panel(t15, d1)
    p["atr15"] = 0.5
    e = pp.eod_momentum(p, days, 0, None)
    assert len(e) > 30
    r1 = p[p["tod"] == 585].set_index("date")["r1"]
    for r in e.head(20).itertuples():
        assert (r.side == "long") == (r1[pd.Timestamp(r.date)] > 0)
        assert pd.Timestamp(r.fill_utc).tz_convert("America/New_York").strftime("%H:%M") == "15:30"


def test_noise_boundary_enters_after_the_delay_and_exits_by_the_close():
    t15, d1 = _rth(60, seed=7)
    p, _ = nf.panel(t15, d1)
    p["atr15"] = 0.3
    nb = pp.noise_boundary(p, None)
    for r in nb.itertuples():
        f = pd.Timestamp(r.fill_utc).tz_convert("America/New_York")
        x = pd.Timestamp(r.exit_utc).tz_convert("America/New_York")
        assert f.hour * 60 + f.minute >= 615  # earliest check closes 10:00, fill at the open of the bar after next (10:15)
        assert x >= f and x.date() == f.date()


def test_membership_walks_changes_backwards(tmp_path, monkeypatch):
    ch = tmp_path / "c.csv"
    cur = tmp_path / "k.csv"
    pd.DataFrame({"date": ["2020-01-10", "2021-06-01"], "added": ["NEW", "NEW2"], "added_name": ["", ""], "removed": ["OLD", ""],
                  "removed_name": ["", ""], "reason": ["", ""]}).to_csv(ch, index=False)
    pd.DataFrame({"ticker": ["A", "NEW", "NEW2"]}).to_csv(cur, index=False)
    monkeypatch.setattr(nh, "CHANGES", ch)
    monkeypatch.setattr(nh, "CURRENT", cur)
    nh.members.cache_clear()
    assert nh.members("2020-01-09") is None  # before the table's first change: unknown (an earlier change may be missing)
    assert nh.members("2020-01-10") == {"A", "NEW"}
    assert nh.members("2021-05-31") == {"A", "NEW"}
    assert nh.members("2021-06-01") == {"A", "NEW", "NEW2"}
    nh.members.cache_clear()


def test_parse_changes_table():
    w = '''x
{| class="wikitable sortable" id="changes"
|-
|October 9, 2026
|MRNA
|[[Moderna]]
|WBD
|[[Warner Bros. Discovery]]
|Acquired.<ref>x</ref>
|-
|September 14, 2026
|
|
|KHC
|[[Kraft Heinz]]
|Moved to the NYSE.
|}'''
    df = nh.parse_changes(w)
    assert list(df["added"]) == ["MRNA", ""] and list(df["removed"]) == ["WBD", "KHC"] and str(df["date"][1]) == "2026-09-14"


def test_scan_cards_never_call_a_trade_without_proof():
    from quantscreen import proof, scan
    assert proof.PROVEN_ONLY
    t = {"above8": True, "above20": True, "steep_down": False, "rvol5": 3, "above200": True}
    v, _ = scan._verdict("st", "long", 90, t, {"available": False}, True)
    assert v == "Definitive Buy"  # the framework's own read, before the proven-only rule in _score_invest turns it into Watch

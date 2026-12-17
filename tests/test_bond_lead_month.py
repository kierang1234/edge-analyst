"""Strategy search round 43: bond_lead_month (bonds lead stocks). Side from the bond's completed 12 months only; entry after the
month-end; exit fixed by the calendar; no look-ahead."""
import numpy as np
import pandas as pd

from quantscreen.bt.wide import _bond_lead_month

PEERS = ["BOND", "A"]
CFG = {"entry": {"rule": "bond_lead_month", "stop_atr": 5, "lookback_months": 12, "own_bars": 252, "peers": PEERS}}


def _closes(n=1200, seed=7):
    rng = np.random.default_rng(seed)
    idx = pd.bdate_range("2010-01-04", periods=n, tz="UTC")
    return pd.DataFrame({s: 100 * np.exp(np.cumsum(rng.normal(0.0001, 0.012, n))) for s in PEERS}, index=idx)


def _df(closes, sym):
    c = closes[sym]
    df = pd.DataFrame({"Open": c.shift(1).fillna(c.iloc[0]) * 1.001, "High": c * 1.01, "Low": c * 0.99, "Close": c}, index=closes.index)
    df.attrs.update(symbol=sym)
    return df


def test_side_follows_the_bonds_completed_12_months():
    closes = _closes()
    df = _df(closes, "A")
    od = _bond_lead_month(df, {**CFG, "_peer_closes": closes})
    assert len(od) > 20 and {o["side"] for o in od} == {1, -1}
    per = closes.index.tz_convert(None).to_period("M")
    c = df["Close"].to_numpy()
    for o in od:
        i = o["i"]
        assert per[i] != per[i + 1]  # signal on the month's last session, fill in the next month
        now = closes["BOND"][per == per[i]].iloc[-1]
        then = closes["BOND"][per == per[i] - 12].iloc[-1]
        r = now / then - 1
        assert o["side"] == (1 if r > 0 else -1) and abs(o["bond_r"] - r) < 1e-12
        assert o["flags"]["long"] == (o["side"] == 1)
        assert o["flags"]["own"] == bool(i >= 252 and (c[i] / c[i - 252] - 1) * o["side"] > 0)
        assert per[o["exit_by"] + 1] == per[i + 1] and per[o["exit_by"] + 2] != per[i + 1]  # out a session before month-end
    for a, b in zip(od, od[1:]):
        assert b["i"] > a["exit_by"]


def test_no_look_ahead():
    closes = _closes()
    cut = 800
    full = _bond_lead_month(_df(closes, "A"), {**CFG, "_peer_closes": closes})
    changed = closes.copy()
    changed.iloc[cut:] = changed.iloc[cut:] * np.linspace(0.3, 3.0, len(changed) - cut)[:, None]
    alt = _bond_lead_month(_df(changed, "A"), {**CFG, "_peer_closes": changed})
    early = lambda xs: [(o["i"], o["side"], round(o["stop_dist"], 9), o["flags"]) for o in xs if o["i"] < cut - 1]
    assert early(full) == early(alt) and len(early(full)) > 10


def test_running_month_is_never_a_signal():
    closes = _closes(n=700)
    od = _bond_lead_month(_df(closes, "A"), {**CFG, "_peer_closes": closes})
    per = closes.index.tz_convert(None).to_period("M")
    assert all(per[o["i"]] < per[-1] for o in od)

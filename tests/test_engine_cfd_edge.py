"""On the CFD markets the engine judges a setup on its CFD-only record and CFD-only live cards (user's call, 1 Dec 2026)."""
from quantscreen.engine import decision as D


def test_cfd_record_used_on_cfds_only(monkeypatch):
    monkeypatch.setattr(D, "cfd_record", lambda: {"x": {"trades": 70, "won_pct": 48.6, "avg_r": 0.09, "gross_r": 0.12, "cost_r": 0.03,
                                                       "ci95": [-0.17, 0.37], "from": "2023-12-26", "to": "2026-10-27"}})
    edge = {"setups": {"x": {"oos_trades": 2378, "oos_avg_r": -0.13, "status": "avoid", "live_cfd_trades": 10, "live_cfd_avg_r": -0.5,
                             "live_cfd_last_30_r": -0.5}}}
    stock = D.edge_for("x", edge)
    cfd = D.edge_for("x", edge, cfd=True)
    assert stock["status"] == "avoid" and stock["backtest_trades"] == 2378
    assert cfd["backtest_trades"] == 70 and cfd["avg_R"] == 0.09 and cfd["status"] == "untested" and not D.negative(cfd)
    edge["setups"]["x"].update(live_cfd_trades=279, live_cfd_avg_r=-0.407, live_cfd_last_30_r=-0.61)  # losing live on the CFDs
    cfd = D.edge_for("x", edge, cfd=True)
    assert cfd["status"] == "avoid" and D.negative(cfd) and not D.proven(cfd)

"""The setup list describes each setup's history honestly (1 Dec 2026): never 'proven' without an interval above zero, never judged on
under 30 trades, and losing histories are said to lose."""
import pandas as pd

from quantscreen import setuplist as S


def test_verdicts():
    assert S.verdict(None)[0] == 4
    assert "too few" in S.verdict({"trades": 12, "avg_r": 0.5})[1]
    assert S.verdict({"trades": 900, "avg_r": 0.1, "ci95": [0.02, 0.2]})[0] == 0
    assert "not proven" in S.verdict({"trades": 900, "avg_r": 0.1, "ci95": [-0.02, 0.2]})[1]
    assert "break-even" in S.verdict({"trades": 900, "avg_r": -0.01})[1]
    assert "lost money" in S.verdict({"trades": 941, "avg_r": -0.165, "ci95": [-0.26, -0.07]})[1]


def test_history_line_and_book_pooling(monkeypatch):
    line = S.history_line({"trades": 941, "won_pct": 36.3, "avg_r": -0.165, "from": "2023-12-20", "to": "2026-11-20", "sample": "replay"})
    assert "941 past trades" in line and "won 36%" in line and "-0.165R" in line
    led = pd.DataFrame([
        {"strategy": "S43", "group": "cfd_proxies", "variant": "base", "symbol": "QQQ", "trades": 100, "won_pct": 50.0, "net_r": 0.1, "gross_r": 0.12,
         "total_r": 10.0, "first": "2017-01-01", "last": "2026-01-01"},
        {"strategy": "S43", "group": "cfd_proxies", "variant": "base", "symbol": "GLD", "trades": 300, "won_pct": 40.0, "net_r": -0.1, "gross_r": -0.08,
         "total_r": -30.0, "first": "2016-01-01", "last": "2026-02-01"}])
    monkeypatch.setitem(S._LEDGER, "df", led)
    mine, allm = S.book_history("S43", "base", "QQQ")
    assert mine["trades"] == 100 and mine["won_pct"] == 50.0
    assert allm["trades"] == 400 and allm["won_pct"] == 42.5 and allm["avg_r"] == -0.05 and allm["from"] == "2016-01-01"
    assert allm["gross_r"] == -0.03 and allm["cost_r"] == 0.02  # before costs, and the cost per trade
    assert "before costs" in S.history_line(allm)


def test_cfd_record_leaves_out_stocks(tmp_path, monkeypatch):
    """Engine setups on the CFDs are judged on the CFD markets' own record (stocks' 0.27% spread left out), 1 Dec 2026."""
    from quantscreen.edge import cfd_record as C
    run = tmp_path / "reports" / "r1"
    run.mkdir(parents=True)
    rows = [{"symbol": "QQQ", "setup_id": "x", "filled": True, "fill_utc": f"2025-01-{d:02d}T15:00:00Z", "gross_r": 0.2, "cost_r": 0.03,
             "net_r": 0.17} for d in range(1, 21)]
    rows += [{"symbol": "AAPL", "setup_id": "x", "filled": True, "fill_utc": "2025-01-02T15:00:00Z", "gross_r": 0.0, "cost_r": 0.15,
              "net_r": -0.15}] * 50
    pd.DataFrame(rows).to_csv(run / "trades.csv", index=False)
    monkeypatch.setattr(C, "ROOT", tmp_path)
    monkeypatch.setattr(C, "OUT", tmp_path / "out.json")
    o = C.build()
    assert o["setups"]["x"]["trades"] == 20 and o["setups"]["x"]["avg_r"] == 0.17 and o["setups"]["x"]["cost_r"] == 0.03
    assert o["stocks_overall"]["trades"] == 50

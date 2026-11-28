"""The wide forward test (validation/forward_wide.json): every menu variant, strict multiple-testing bar, judged once."""
import json

import numpy as np
import pandas as pd

from quantscreen.book import wideboard as W


def trades(n, days, r=0.5, variant="base"):
    t0 = pd.Timestamp("2026-11-30", tz="UTC")
    st = [t0 + pd.Timedelta(days=i % days) for i in range(n)]
    return pd.DataFrame({"variant": variant, "signal_time": st, "exit_time": [s + pd.Timedelta(hours=6) for s in st],
                         "net_r": r + np.random.default_rng(1).normal(0, 0.3, n)})


def test_preregistration_lists_every_menu_variant():
    pre = json.loads(W.WIDE.read_text())
    assert pre["forward_start"] == "2026-11-30" and pre["n_tests"] == sum(len(c["variants"]) for c in pre["cells"]) > 2000
    assert len(pre["cells"]) == 107


def test_strict_bar_is_wider_than_95():
    t = trades(200, 40, r=0.1)
    d = t["signal_time"].dt.floor("D").to_numpy()
    lo1, _ = W.strict_ci(t["net_r"].to_numpy(), d, 1)
    lo2, _ = W.strict_ci(t["net_r"].to_numpy(), d, 2178)
    assert lo2 < lo1
    assert W.strict_ci(np.array([1.0, 2.0]), np.array(["a", "a"]), 10) == (None, None)


def test_judged_only_at_100_trades_and_20_days_and_once():
    cell = {"strategy": "S1", "group": "g", "variants": ["base", "x"]}
    rows = W.variant_rows(cell, trades(150, 5), 2178)  # 150 trades but 5 days: not judged
    base = next(r for r in rows if r["variant"] == "base")
    assert base["status"] == "STILL IN" and next(r for r in rows if r["variant"] == "x")["status"] == "TESTING"
    t = trades(300, 60, r=1.0)
    assert len(W.due_slice(t)) == 100  # 100 trades already span 20+ days
    rows = W.variant_rows(cell, t, 2178)
    assert next(r for r in rows if r["variant"] == "base")["status"] == "KEPT"


def test_before_the_start_everything_is_testing(tmp_path):
    rows = W.run(now=pd.Timestamp("2026-11-28", tz="UTC"), log=lambda *_: None)
    assert rows["counts"]["TESTING"] == rows["n_tests"] and rows["trades"] == 0


def test_backtest_log_has_every_variant_and_market():
    import pandas as pd
    from quantscreen.book.walkforward import market_rows, variant_stats
    t = pd.DataFrame({"variant": ["base", "base", "x", "x"], "symbol": ["A", "B", "A", "A"],
                      "signal_time": pd.to_datetime(["2020-01-02", "2020-01-03", "2020-01-02", "2020-02-03"], utc=True),
                      "gross_r": [1.0, -1.0, 2.0, 0.5], "net_r": [0.9, -1.1, 1.9, 0.4]})
    v = variant_stats(t)
    assert set(v) == {"base", "x"} and v["x"]["trades"] == 2 and v["x"]["won_pct"] == 100.0 and v["base"]["markets"] == 2
    m = market_rows({"id": "S1"}, "stocks", t)
    assert len(m) == 3 and set(m.columns) >= {"strategy", "group", "variant", "symbol", "trades", "won_pct", "gross_r", "net_r", "first", "last"}


def test_log_endpoint_reads_book_json():
    from fastapi.testclient import TestClient
    from app.server import app
    r = TestClient(app).get("/api/book/log?limit=5")
    assert r.status_code == 200 and "variants_logged" in r.json() and "in-sample" in r.json()["note"]


def test_backtest_log_handles_missing_gross_r():
    import pandas as pd
    from quantscreen.book.walkforward import market_rows, variant_stats
    t = pd.DataFrame({"variant": ["base", "base"], "symbol": ["A", "A"], "signal_time": pd.to_datetime(["2020-01-02", "2020-01-03"], utc=True),
                      "gross_r": [None, 0.5], "net_r": [0.4, None]}).astype({"gross_r": object, "net_r": object})
    assert variant_stats(t)["base"]["trades"] == 1
    assert len(market_rows({"id": "S10"}, "futures_1h", t)) == 1


def test_thin_rerun_keeps_the_earlier_cell():
    from quantscreen.book.report import carry_thin
    old = [{"strategy": "S43", "group": "cfd_proxies", "status": "watch", "all_history": {"a": {"trades": 1000}}},
           {"strategy": "S1", "group": "stocks", "status": "watch", "all_history": {"a": {"trades": 1000}}}]
    new = [{"strategy": "S43", "group": "cfd_proxies", "status": "sits out", "all_history": {"a": {"trades": 60}}},
           {"strategy": "S1", "group": "stocks", "status": "against", "all_history": {"a": {"trades": 990}}}]
    cells, carried = carry_thin(old, new)
    assert carried == {("S43", "cfd_proxies")}
    assert cells[0]["status"] == "watch" and "carried" in cells[0]
    assert cells[1]["status"] == "against"


def test_site_trades_keeps_the_ledger_and_carried_files(tmp_path, monkeypatch):
    import json
    from quantscreen.book import report
    monkeypatch.setattr(report, "OUT_DIR", tmp_path)
    monkeypatch.setattr(report, "SITE_TRADES", tmp_path / "site_trades")
    monkeypatch.setattr(report, "BOOK", tmp_path / "book.json")
    (tmp_path / "site_trades").mkdir()
    (tmp_path / "trades").mkdir()
    for n in ("ledger_markets.csv.gz", "S43_cfd_proxies.csv.gz", "S9_old.csv.gz"):
        (tmp_path / "site_trades" / n).write_bytes(b"x")
    report.BOOK.write_text(json.dumps({"cells": [{"strategy": "S43", "group": "cfd_proxies", "carried": {}}]}))
    report.site_trades()
    left = sorted(p.name for p in (tmp_path / "site_trades").iterdir())
    assert left == ["S43_cfd_proxies.csv.gz", "ledger_markets.csv.gz"]

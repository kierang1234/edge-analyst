"""Early-news pipeline (quantscreen/news): parsing, classification, market matching, reaction. No network."""
import pandas as pd

from quantscreen.news import pipeline as N

WL = {"AAPL": ["US100"], "CRWD": []}

SEC = b"""<?xml version="1.0"?><rss version="2.0" xmlns:edgar="https://www.sec.gov/Archives/edgar"><channel>
<item><title>APPLE INC (0000320193) (Filer)</title><link>https://www.sec.gov/x</link><pubDate>Thu, 26 Nov 2026 16:31:07 EST</pubDate>
<edgar:xbrlFiling><edgar:companyName>APPLE INC</edgar:companyName><edgar:formType>8-K</edgar:formType><edgar:cikNumber>0000320193</edgar:cikNumber>
<edgar:accessionNumber>0000320193-26-000001</edgar:accessionNumber></edgar:xbrlFiling></item>
<item><title>FUND</title><link>https://www.sec.gov/y</link><edgar:xbrlFiling><edgar:formType>N-CSR</edgar:formType></edgar:xbrlFiling></item>
</channel></rss>"""


def test_sec_feed_keeps_material_forms_only():
    items = N.parse("SEC EDGAR", SEC)
    assert len(items) == 1 and items[0]["form"] == "8-K" and items[0]["cik"] == 320193 and items[0]["published_utc"]


def test_classify_macro_and_noise_from_official_sources():
    fomc = N.classify({"source": "Federal Reserve", "title": "Federal Reserve issues FOMC statement", "summary": ""}, WL)
    assert fomc["category"] == "macro" and fomc["impact"] == "high" and "US100" in fomc["markets"] and fomc["relevant"]
    noise = N.classify({"source": "Federal Reserve", "title": "Federal Reserve announces College Fed Challenge winners", "summary": ""}, WL)
    assert not noise["relevant"]


def test_classify_company_release_matches_watchlist_ticker_and_mega_cap_index():
    pr = N.classify({"source": "PR Newswire", "title": "Apple (NASDAQ: AAPL) to acquire XYZ; raises outlook", "summary": ""}, WL)
    assert pr["tickers"] == ["AAPL"] and pr["markets"] == ["US100"] and pr["category"] == "M&A" and pr["impact"] == "high"
    other = N.classify({"source": "PR Newswire", "title": "Small Co (NASDAQ: ZZZZ) announces results", "summary": ""}, WL)
    assert not other["relevant"]


def test_reaction_from_first_seen_price():
    idx = pd.date_range("2026-11-25 15:00", periods=30, freq="5min", tz="UTC")
    s = pd.Series([100.0 + k * 0.1 for k in range(30)], index=idx)
    p0, r = N.reaction(int(pd.Timestamp("2026-11-25 15:12", tz="UTC").timestamp()), "X", s)
    assert p0 == 100.2 and r["5m"] > 0 and r["1h"] > r["15m"] > 0


def test_rows_from_dict_or_tuple_backends():
    class Cur:
        def __init__(self, rows):
            self.r = rows

        def fetchall(self):
            return self.r
    assert N._rows(Cur([{"id": "a", "x": 1}]), ("id", "x")) == [("a", 1)]
    assert N._rows(Cur([("a", 1)]), ("id", "x")) == [("a", 1)]


def test_store_and_read_back_on_sqlite(tmp_path, monkeypatch):
    monkeypatch.setattr(N, "SQLITE", tmp_path / "news.db")
    import quantscreen.journal.db as J
    monkeypatch.setattr(J, "database_url", lambda: None)
    db = N._db()
    with db:
        db.execute("INSERT INTO news_items (id, first_seen_utc, source, title, url, tickers, markets, category, impact, sentiment, reaction, alerted) "
                   "VALUES ('x', 1, 'BLS', 't', 'u', '', 'US100', 'macro', 'high', 'neutral', '{}', 0)")
    assert N.latest(5, "US100")[0]["category"] == "macro"


def _bars(day="2026-12-02", start="14:00", prices=None):
    idx = pd.date_range(f"{day} {start}", periods=len(prices), freq="5min", tz="UTC")
    p = pd.Series(prices, index=idx, dtype=float)
    return pd.DataFrame({"Open": p.shift(1).fillna(p.iloc[0]), "High": p * 1.0002, "Low": p * 0.9998, "Close": p}, index=idx)


def test_drift_trade_follows_the_first_15_minutes_to_the_close():
    from quantscreen.news import drift as R
    # 14:30 UTC = 09:30 New York (Dec, winter time); news at 14:32; price rises 0.3% in 15 min and keeps going to 20:55 UTC (15:55 NY)
    prices = [100.0] * 7 + [100.1 + 0.01 * k for k in range(80)]  # 14:00-14:30 flat, then rising past 20:55 UTC
    s = _bars(prices=prices)
    t = R.trade(s, pd.Timestamp("2026-12-02 14:32", tz="UTC"), "US100", "NQ=F")
    assert t["status"] == "settled" and t["side"] == 1 and t["exit_reason"] == "close" and t["net_r"] > 0 and t["net_r_fade"] < 0


def test_drift_waits_for_the_close_and_skips_small_moves():
    from quantscreen.news import drift as R
    s = _bars(prices=[100.0] * 12)
    assert R.trade(s, pd.Timestamp("2026-12-02 14:32", tz="UTC"), "US100", "NQ=F")["status"] == "skipped"  # no move: under 0.05%
    s2 = _bars(prices=[100.0] * 7 + [100.2] * 20)  # moved, but the session isn't finished yet
    assert R.trade(s2, pd.Timestamp("2026-12-02 14:32", tz="UTC"), "US100", "NQ=F")["status"] == "pending"


def test_drift_settle_end_to_end_on_sqlite(tmp_path, monkeypatch):
    from quantscreen.news import drift as R
    import quantscreen.journal.db as J
    monkeypatch.setattr(N, "SQLITE", tmp_path / "n.db")
    monkeypatch.setattr(J, "database_url", lambda: None)
    db = N._db()
    with db:
        db.execute("INSERT INTO news_items (id, first_seen_utc, source, title, url, tickers, markets, category, impact, sentiment, reaction, alerted) "
                   "VALUES ('a', ?, 'BLS', 'CPI', 'u', '', 'US100', 'macro', 'high', 'neutral', '{}', 0)", (int(pd.Timestamp("2026-12-02 14:32", tz="UTC").timestamp()),))
    s = _bars(prices=[100.0] * 7 + [100.1 + 0.01 * k for k in range(80)])
    assert R.settle(db, series_for=lambda sym: s) == 1
    sm = R.summary(db)
    assert sm["settled"] == 1 and sm["H1_drift"]["trades"] == 1

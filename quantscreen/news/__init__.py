"""Early-news pipeline (user's brief, 5d): free public sources, first-seen timestamps, market matching, classification, price reaction,
alert emails. Public information only; items are information, never instructions. Decision support: it never places an order.

Sources (each checked against its robots.txt, 29 Nov 2026):
- SEC EDGAR filings feed (sec.gov/Archives/edgar/xbrlrss.all.xml, ~10 min refresh; contact email in the User-Agent, sec.gov only).
  The /cgi-bin 'latest filings' feed is disallowed by SEC's robots.txt: not used.
- Federal Reserve press releases (federalreserve.gov/feeds/press_all.xml).
- BLS release feed (bls.gov/feed/bls_latest.rss; contact email in the User-Agent, bls.gov only).
- EIA press releases (eia.gov/rss/press_rss.xml).
- PR Newswire releases (prnewswire.com/rss/news-releases-list.rss; robots.txt allows it).
Not used: GlobeNewswire and Business Wire (they refuse automated readers), paid news APIs (need the user's approval).
"""

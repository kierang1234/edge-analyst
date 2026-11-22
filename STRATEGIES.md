# Strategy book: measured record

Built 2026-11-22 11:45 UTC from bars to 2026-11-21. How each strategy works: `docs/STRATEGIES.md`. Proof rule: walk-forward (user's call, 22 Nov 2026): 100+ out-of-sample trades, strict day-blocked interval above zero, drawdown limit, better than 90% of random entries.
Every number is out-of-sample walk-forward (each year's or quarter's variant picked from earlier data only), after estimated costs (`data/costs.csv`, unconfirmed; CFD financing on index and commodity trades held overnight). Won % is the share of past record trades that made money: a historical rate, not a promise.

| Strategy | Markets | Trades | Dates | Won | Net a trade | 95% interval | Strict interval | Random pctl | Today's variant | Status |
|---|---|---|---|---|---|---|---|---|---|---|
| S1 Trend pullback | commodities (18) | 124 | 2011-01-04 to 2012-12-21 | 40.3% | -0.094R | -0.318 to +0.142 | -0.445 to +0.308 | 15.0 | sits out | **against** |
| S1 Trend pullback | etfs (40) | 3228 | 2010-01-04 to 2026-11-16 | 46.5% | +0.043R | -0.009 to +0.098 | -0.041 to +0.126 | 0.0 | market_trend+rvol_1_5|wide | **watch** |
| S1 Trend pullback | indices (6) | 0 | – to – | – | – | – | – | – | sits out | **sits out** |
| S1 Trend pullback | stocks (1495) | 103447 | 2010-01-04 to 2026-11-18 | 47.4% | +0.082R | +0.059 to +0.107 | +0.043 to +0.120 | 10.0 | market_trend+rel_strength|wide | **watch** |
| S2 Tight-base breakout | commodities (18) | 0 | – to – | – | – | – | – | – | market_trend | **sits out** |
| S2 Tight-base breakout | etfs (40) | 1194 | 2010-01-05 to 2026-11-04 | 48.4% | +0.101R | +0.021 to +0.180 | -0.018 to +0.236 | 49.0 | vix_below_25+rvol_1_5 | **watch** |
| S2 Tight-base breakout | indices (6) | 0 | – to – | – | – | – | – | – | sits out | **sits out** |
| S2 Tight-base breakout | stocks (1459) | 714 | 2014-01-03 to 2026-11-04 | 52.1% | +0.139R | +0.045 to +0.233 | -0.005 to +0.285 | 43.3 | rel_strength+insider_net_buy | **watch** |
| S3 Insider buy follow | stocks_filings (310) | 1252 | 2010-01-06 to 2026-09-21 | 53.7% | +0.163R | +0.099 to +0.229 | +0.047 to +0.266 | 73.3 | market_trend+rel_strength+vix_below_25|wide | **watch** |
| S4 Government contract follow | stocks_filings (84) | 2180 | 2013-01-02 to 2026-10-30 | 47.8% | +0.160R | +0.100 to +0.220 | +0.066 to +0.256 | 80.0 | base|wide | **watch** |
| S5 Congress buy follow | stocks_filings (271) | 83 | 2026-01-09 to 2026-10-20 | 38.6% | +0.082R | -0.195 to +0.391 | -0.407 to +0.672 | 40.0 | base|wide | **watch** |
| S6 Opening-range breakout | commodities_1h (18) | 0 | – to – | – | – | – | – | – | sits out | **sits out** |
| S6 Opening-range breakout | etfs_1h (40) | 0 | – to – | – | – | – | – | – | sits out | **sits out** |
| S6 Opening-range breakout | indices_1h (4) | 0 | – to – | – | – | – | – | – | sits out | **sits out** |
| S7 VWAP pullback | commodities_1h (10) | 0 | – to – | – | – | – | – | – | sits out | **sits out** |
| S7 VWAP pullback | etfs_1h (40) | 0 | – to – | – | – | – | – | – | sits out | **sits out** |
| S7 VWAP pullback | indices_1h (4) | 0 | – to – | – | – | – | – | – | sits out | **sits out** |
| S8 Failed breakout | commodities_1h (18) | 251 | 2025-07-01 to 2026-03-31 | 44.6% | -0.020R | -0.140 to +0.094 | -0.200 to +0.163 | 97.0 | sits out | **against** |
| S8 Failed breakout | etfs_1h (40) | 0 | – to – | – | – | – | – | – | sits out | **sits out** |
| S8 Failed breakout | indices_1h (4) | 0 | – to – | – | – | – | – | – | sits out | **sits out** |
| S9 StochRSI + volume | commodities_1h (18) | 0 | – to – | – | – | – | – | – | sits out | **sits out** |
| S9 StochRSI + volume | etfs_1h (40) | 0 | – to – | – | – | – | – | – | sits out | **sits out** |
| S9 StochRSI + volume | indices_1h (4) | 0 | – to – | – | – | – | – | – | sits out | **sits out** |
| S10 Email check v2 | futures_1h (9) | 0 | – to – | – | – | – | – | – | sits out | **sits out** |
| S11 Email check v3 | futures_1h (9) | 0 | – to – | – | – | – | – | – | sits out | **sits out** |
| S19 Day-trade trend pullback | etfs (40) | 0 | – to – | – | – | – | – | – | sits out | **sits out** |
| S19 Day-trade trend pullback | indices_us (4) | 0 | – to – | – | – | – | – | – | sits out | **sits out** |
| S19 Day-trade trend pullback | stocks (1495) | 0 | – to – | – | – | – | – | – | sits out | **sits out** |
| S20 Day-trade tight-base breakout | etfs (40) | 0 | – to – | – | – | – | – | – | sits out | **sits out** |
| S20 Day-trade tight-base breakout | indices_us (4) | 0 | – to – | – | – | – | – | – | sits out | **sits out** |
| S20 Day-trade tight-base breakout | stocks (1459) | 0 | – to – | – | – | – | – | – | sits out | **sits out** |
| S21 Day-trade insider buy | stocks_filings (310) | 1749 | 2013-01-03 to 2026-09-21 | 54.8% | +0.051R | +0.022 to +0.080 | +0.002 to +0.098 | 100.0 | market_trend | **proven** |
| S22 Day-trade government contract | stocks_filings (84) | 0 | – to – | – | – | – | – | – | sits out | **sits out** |
| S23 Day-trade congress buy | stocks_filings (271) | 0 | – to – | – | – | – | – | – | sits out | **sits out** |

All strategies combined (every record trade, 2010-01-04 to 2026-11-18): 114222 trades, won 47.6%, +0.083R a trade; without S1 on stocks (most of the trades): 10775 trades, +0.092R. a combination's average is the trade-weighted average of its parts: combining adds trades, not edge.

Why each is not proven:

- S1 commodities: strict interval (99.85%) includes zero or less
- S1 etfs: strict interval (99.85%) includes zero or less; 12-month drawdown (95th pct) 14.5% over the 10.0% limit
- S1 indices: no variant had a positive lower 95% bound on earlier data in any fold
- S1 stocks: 12-month drawdown (95th pct) 29.8% over the 10.0% limit
- S2 commodities: no variant had a positive lower 95% bound on earlier data in any fold
- S2 etfs: strict interval (99.85%) includes zero or less
- S2 indices: no variant had a positive lower 95% bound on earlier data in any fold
- S2 stocks: strict interval (99.85%) includes zero or less
- S3 stocks_filings: not better than 90% of random entries (73.3)
- S4 stocks_filings: not better than 90% of random entries (80.0)
- S5 stocks_filings: 83 record trades (needs 100); strict interval (99.85%) includes zero or less
- S6 commodities_1h: no variant had a positive lower 95% bound on earlier data in any fold
- S6 etfs_1h: no variant had a positive lower 95% bound on earlier data in any fold
- S6 indices_1h: no variant had a positive lower 95% bound on earlier data in any fold
- S7 commodities_1h: no variant had a positive lower 95% bound on earlier data in any fold
- S7 etfs_1h: no variant had a positive lower 95% bound on earlier data in any fold
- S7 indices_1h: no variant had a positive lower 95% bound on earlier data in any fold
- S8 commodities_1h: strict interval (99.85%) includes zero or less; 12-month drawdown (95th pct) 13.1% over the 10.0% limit
- S8 etfs_1h: no variant had a positive lower 95% bound on earlier data in any fold
- S8 indices_1h: no variant had a positive lower 95% bound on earlier data in any fold
- S9 commodities_1h: no variant had a positive lower 95% bound on earlier data in any fold
- S9 etfs_1h: no variant had a positive lower 95% bound on earlier data in any fold
- S9 indices_1h: no variant had a positive lower 95% bound on earlier data in any fold
- S10 futures_1h: no variant had a positive lower 95% bound on earlier data in any fold
- S11 futures_1h: no variant had a positive lower 95% bound on earlier data in any fold
- S19 etfs: no variant had a positive lower 95% bound on earlier data in any fold
- S19 indices_us: no variant had a positive lower 95% bound on earlier data in any fold
- S19 stocks: no variant had a positive lower 95% bound on earlier data in any fold
- S20 etfs: no variant had a positive lower 95% bound on earlier data in any fold
- S20 indices_us: no variant had a positive lower 95% bound on earlier data in any fold
- S20 stocks: no variant had a positive lower 95% bound on earlier data in any fold
- S22 stocks_filings: no variant had a positive lower 95% bound on earlier data in any fold
- S23 stocks_filings: no variant had a positive lower 95% bound on earlier data in any fold

Caveats: stock groups are today's index members (survivorship bias flatters them); commodity prices are Yahoo continuous futures (roll gaps); the indices and commodities move together within a group, which the day-blocked interval allows for.

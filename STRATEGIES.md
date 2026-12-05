# Strategy book: measured record

Built 2026-12-05 19:53 UTC from bars to 2026-12-04. How each strategy works: `docs/STRATEGIES.md`. Proof rule: walk-forward (user's call, 22 Nov 2026): 100+ out-of-sample trades, strict day-blocked interval above zero, drawdown limit, better than 90% of random entries.
Every number is out-of-sample walk-forward (each year's or quarter's variant picked from earlier data only), after estimated costs (`data/costs.csv`, unconfirmed; CFD financing on index and commodity trades held overnight). Won % is the share of past record trades that made money: a historical rate, not a promise.

| Strategy | Markets | Trades | Dates | Won | Net a trade | 95% interval | Strict interval | Random pctl | Today's variant | Status |
|---|---|---|---|---|---|---|---|---|---|---|
| S1 Trend pullback | commodities (18) | 58 | 2012-01-04 to 2012-12-21 | 34.5% | -0.350R | -0.612 to -0.059 | -0.797 to +0.162 | 0.0 | sits out | **against** |
| S1 Trend pullback | etfs (40) | 165 | 2010-01-04 to 2010-12-30 | 41.2% | -0.122R | -0.351 to +0.120 | -0.480 to +0.289 | 16.0 | sits out | **against** |
| S1 Trend pullback | indices (6) | 0 | – to – | – | – | – | – | – | sits out | **sits out** |
| S1 Trend pullback | stocks (1494) | 117604 | 2010-01-04 to 2026-11-30 | 46.3% | +0.027R | +0.005 to +0.050 | -0.008 to +0.069 | 0.0 | base|wide | **watch** |
| S2 Tight-base breakout | commodities (18) | 0 | – to – | – | – | – | – | – | market_trend | **sits out** |
| S2 Tight-base breakout | etfs (40) | 0 | – to – | – | – | – | – | – | sits out | **sits out** |
| S2 Tight-base breakout | indices (6) | 19 | 2010-04-23 to 2026-11-04 | 26.3% | -0.477R | -0.855 to +0.013 | -1.030 to +0.470 | 0.0 | sits out | **against** |
| S2 Tight-base breakout | stocks (1458) | 25615 | 2010-01-04 to 2026-11-24 | 47.7% | +0.033R | +0.001 to +0.067 | -0.025 to +0.090 | 0.0 | rel_strength | **watch** |
| S3 Insider buy follow | stocks_filings (311) | 1102 | 2014-01-07 to 2026-11-16 | 49.7% | +0.056R | -0.017 to +0.127 | -0.057 to +0.175 | 56.7 | market_trend|wide | **watch** |
| S4 Government contract follow | stocks_filings (86) | 2281 | 2014-01-06 to 2026-11-11 | 46.2% | +0.091R | +0.029 to +0.153 | -0.009 to +0.196 | 100.0 | base|wide | **watch** |
| S5 Congress buy follow | stocks_filings (271) | 0 | – to – | – | – | – | – | – | sits out | **sits out** |
| S6 Opening-range breakout | commodities_1h (18) | 0 | – to – | – | – | – | – | – | sits out | **sits out** |
| S6 Opening-range breakout | etfs_1h (40) | 0 | – to – | – | – | – | – | – | sits out | **sits out** |
| S6 Opening-range breakout | indices_1h (4) | 0 | – to – | – | – | – | – | – | sits out | **sits out** |
| S7 VWAP pullback | commodities_1h (10) | 0 | – to – | – | – | – | – | – | sits out | **sits out** |
| S7 VWAP pullback | etfs_1h (40) | 0 | – to – | – | – | – | – | – | sits out | **sits out** |
| S7 VWAP pullback | indices_1h (4) | 0 | – to – | – | – | – | – | – | sits out | **sits out** |
| S8 Failed breakout | commodities_1h (18) | 0 | – to – | – | – | – | – | – | sits out | **sits out** |
| S8 Failed breakout | etfs_1h (40) | 0 | – to – | – | – | – | – | – | sits out | **sits out** |
| S8 Failed breakout | indices_1h (4) | 0 | – to – | – | – | – | – | – | sits out | **sits out** |
| S9 StochRSI + volume | commodities_1h (18) | 0 | – to – | – | – | – | – | – | sits out | **sits out** |
| S9 StochRSI + volume | etfs_1h (40) | 0 | – to – | – | – | – | – | – | sits out | **sits out** |
| S9 StochRSI + volume | indices_1h (4) | 0 | – to – | – | – | – | – | – | sits out | **sits out** |
| S10 Email check v2 | futures_1h (9) | 0 | – to – | – | – | – | – | – | sits out | **sits out** |
| S11 Email check v3 | futures_1h (9) | 0 | – to – | – | – | – | – | – | sits out | **sits out** |
| S19 Day-trade trend pullback | etfs (40) | 0 | – to – | – | – | – | – | – | sits out | **sits out** |
| S19 Day-trade trend pullback | indices_us (4) | 0 | – to – | – | – | – | – | – | sits out | **sits out** |
| S19 Day-trade trend pullback | stocks (1494) | 0 | – to – | – | – | – | – | – | sits out | **sits out** |
| S20 Day-trade tight-base breakout | etfs (40) | 0 | – to – | – | – | – | – | – | sits out | **sits out** |
| S20 Day-trade tight-base breakout | indices_us (4) | 0 | – to – | – | – | – | – | – | sits out | **sits out** |
| S20 Day-trade tight-base breakout | stocks (1458) | 0 | – to – | – | – | – | – | – | sits out | **sits out** |
| S21 Day-trade insider buy | stocks_filings (311) | 0 | – to – | – | – | – | – | – | sits out | **sits out** |
| S22 Day-trade government contract | stocks_filings (86) | 0 | – to – | – | – | – | – | – | sits out | **sits out** |
| S23 Day-trade congress buy | stocks_filings (271) | 0 | – to – | – | – | – | – | – | sits out | **sits out** |
| S24 ICT sweep + BOS + FVG (15m) | cfd_proxies (8) | 126 | 2018-01-17 to 2021-09-28 | 51.6% | -0.007R | -0.141 to +0.123 | -0.233 to +0.215 | 77.0 | sits out | **against** |
| S24 ICT sweep + BOS + FVG (15m) | nasdaq_stocks (101) | 0 | – to – | – | – | – | – | – | sits out | **sits out** |
| S25 ICT sweep + BOS + IFVG (15m) | cfd_proxies (8) | 66 | 2017-07-11 to 2026-07-23 | 53.0% | +0.110R | -0.127 to +0.352 | -0.350 to +0.525 | 97.0 | stoch_rsi+volume+order_flow+discount+htf_bias | **watch** |
| S25 ICT sweep + BOS + IFVG (15m) | nasdaq_stocks (101) | 0 | – to – | – | – | – | – | – | sits out | **sits out** |
| S26 ICT sweep + BOS + order block (15m) | cfd_proxies (8) | 133 | 2017-04-10 to 2026-11-06 | 45.1% | +0.050R | -0.105 to +0.205 | -0.192 to +0.340 | 98.0 | stoch_rsi+volume+order_flow+discount | **watch** |
| S26 ICT sweep + BOS + order block (15m) | nasdaq_stocks (101) | 0 | – to – | – | – | – | – | – | sits out | **sits out** |
| S27 ICT sweep + BOS + FVG (1h) | cfd_proxies (8) | 0 | – to – | – | – | – | – | – | sits out | **sits out** |
| S27 ICT sweep + BOS + FVG (1h) | nasdaq_stocks (100) | 0 | – to – | – | – | – | – | – | sits out | **sits out** |
| S28 ICT sweep + BOS + IFVG (1h) | cfd_proxies (8) | 0 | – to – | – | – | – | – | – | sits out | **sits out** |
| S28 ICT sweep + BOS + IFVG (1h) | nasdaq_stocks (101) | 0 | – to – | – | – | – | – | – | sits out | **sits out** |
| S29 ICT sweep + BOS + order block (1h) | cfd_proxies (8) | 0 | – to – | – | – | – | – | – | sits out | **sits out** |
| S29 ICT sweep + BOS + order block (1h) | nasdaq_stocks (101) | 0 | – to – | – | – | – | – | – | sits out | **sits out** |
| S30 Trend following, trailing stop | commodities (18) | 0 | – to – | – | – | – | – | – | sits out | **sits out** |
| S30 Trend following, trailing stop | etfs (40) | 0 | – to – | – | – | – | – | – | sits out | **sits out** |
| S30 Trend following, trailing stop | indices (6) | 0 | – to – | – | – | – | – | – | sits out | **sits out** |
| S30 Trend following, trailing stop | stocks (1496) | 39256 | 2010-01-04 to 2026-12-03 | 29.1% | -0.095R | -0.126 to -0.064 | -0.148 to -0.041 | 0.0 | rvol_1_5 | **against** |
| S31 Squeeze breakout | commodities (18) | 0 | – to – | – | – | – | – | – | sits out | **sits out** |
| S31 Squeeze breakout | etfs (40) | 0 | – to – | – | – | – | – | – | sits out | **sits out** |
| S31 Squeeze breakout | indices (6) | 0 | – to – | – | – | – | – | – | sits out | **sits out** |
| S31 Squeeze breakout | stocks (1496) | 0 | – to – | – | – | – | – | – | sits out | **sits out** |
| S32 Opening-drive momentum pullback (15m) | cfd_proxies (8) | 0 | – to – | – | – | – | – | – | sits out | **sits out** |
| S32 Opening-drive momentum pullback (15m) | nasdaq_stocks (101) | 0 | – to – | – | – | – | – | – | sits out | **sits out** |
| S33 Range mean reversion (daily) | commodities (18) | 0 | – to – | – | – | – | – | – | sits out | **sits out** |
| S33 Range mean reversion (daily) | etfs (40) | 0 | – to – | – | – | – | – | – | sits out | **sits out** |
| S33 Range mean reversion (daily) | indices (6) | 0 | – to – | – | – | – | – | – | sits out | **sits out** |
| S33 Range mean reversion (daily) | stocks (1496) | 0 | – to – | – | – | – | – | – | sits out | **sits out** |
| S34 Range mean reversion (15m) | cfd_proxies (8) | 0 | – to – | – | – | – | – | – | sits out | **sits out** |
| S34 Range mean reversion (15m) | nasdaq_stocks (101) | 0 | – to – | – | – | – | – | – | sits out | **sits out** |
| S35 Spring + insider buying | stocks_filings (248) | 0 | – to – | – | – | – | – | – | sits out | **sits out** |
| S36 RSI-2 snapback + insider buying | stocks_filings (313) | 0 | – to – | – | – | – | – | – | sits out | **sits out** |
| S37 CEO/CFO buy, VWAP reclaim | nasdaq_filings_15m (19) | 0 | – to – | – | – | – | – | – | sits out | **sits out** |
| S38 Gap-down into demand + cluster buy | stocks_filings (23) | 0 | – to – | – | – | – | – | – | sits out | **sits out** |
| S39 Bull-trap short + cluster selling | stocks_filings (157) | 0 | – to – | – | – | – | – | – | sits out | **sits out** |
| S40 ICT Silver Bullet (15m) | cfd_proxies (8) | 0 | – to – | – | – | – | – | – | sits out | **sits out** |
| S40 ICT Silver Bullet (15m) | nasdaq_stocks (100) | 0 | – to – | – | – | – | – | – | sits out | **sits out** |
| S41 ICT Judas swing, previous day's low/high (15m) | cfd_proxies (8) | 29 | 2019-10-14 to 2021-09-09 | 48.3% | -0.028R | -0.286 to +0.259 | -0.454 to +0.426 | 50.0 | sits out | **against** |
| S41 ICT Judas swing, previous day's low/high (15m) | nasdaq_stocks (99) | 0 | – to – | – | – | – | – | – | sits out | **sits out** |
| S42 ICT opening-range sweep (15m) | cfd_proxies (8) | 0 | – to – | – | – | – | – | – | sits out | **sits out** |
| S42 ICT opening-range sweep (15m) | nasdaq_stocks (99) | 0 | – to – | – | – | – | – | – | sits out | **sits out** |
| S43 ICT optimal trade entry (15m) | cfd_proxies (8) | 215 | 2017-01-05 to 2026-09-17 | 47.4% | +0.167R | +0.023 to +0.308 | -0.074 to +0.399 | 100.0 | stoch_rsi+volume+order_flow+htf_bias | **watch** |
| S43 ICT optimal trade entry (15m) | nasdaq_stocks (101) | 0 | – to – | – | – | – | – | – | sits out | **sits out** |
| S44 ICT order block, New York killzone (15m) | cfd_proxies (8) | 0 | – to – | – | – | – | – | – | sits out | **sits out** |
| S44 ICT order block, New York killzone (15m) | nasdaq_stocks (101) | 0 | – to – | – | – | – | – | – | sits out | **sits out** |
| S45 ICT sweep + BOS + FVG (5m) | cfd_proxies (8) | 88 | 2016-10-12 to 2018-03-21 | 52.3% | -0.033R | -0.233 to +0.172 | -0.360 to +0.314 | 56.0 | sits out | **against** |
| S45 ICT sweep + BOS + FVG (5m) | nasdaq_stocks (101) | 0 | – to – | – | – | – | – | – | sits out | **sits out** |
| S46 ICT sweep + BOS + IFVG (5m) | cfd_proxies (8) | 41 | 2016-10-04 to 2018-03-21 | 41.5% | -0.036R | -0.369 to +0.280 | -0.580 to +0.474 | 70.0 | sits out | **against** |
| S46 ICT sweep + BOS + IFVG (5m) | nasdaq_stocks (101) | 0 | – to – | – | – | – | – | – | sits out | **sits out** |
| S47 ICT sweep + BOS + order block (5m) | cfd_proxies (8) | 35 | 2016-10-03 to 2017-06-23 | 40.0% | -0.220R | -0.585 to +0.152 | -0.821 to +0.404 | 30.0 | sits out | **against** |
| S47 ICT sweep + BOS + order block (5m) | nasdaq_stocks (101) | 0 | – to – | – | – | – | – | – | sits out | **sits out** |
| S48 ICT optimal trade entry (5m) | cfd_proxies (8) | 59 | 2016-10-20 to 2018-06-21 | 28.8% | -0.132R | -0.368 to +0.103 | -0.546 to +0.288 | 59.0 | sits out | **against** |
| S48 ICT optimal trade entry (5m) | nasdaq_stocks (101) | 0 | – to – | – | – | – | – | – | sits out | **sits out** |
| S49 ICT Silver Bullet (5m) | cfd_proxies (8) | 0 | – to – | – | – | – | – | – | sits out | **sits out** |
| S49 ICT Silver Bullet (5m) | nasdaq_stocks (101) | 0 | – to – | – | – | – | – | – | sits out | **sits out** |
| S50 ICT Judas swing (5m) | cfd_proxies (8) | 0 | – to – | – | – | – | – | – | sits out | **sits out** |
| S50 ICT Judas swing (5m) | nasdaq_stocks (101) | 0 | – to – | – | – | – | – | – | sits out | **sits out** |
| S51 ICT opening-range sweep (5m) | cfd_proxies (8) | 13 | 2024-03-05 to 2025-06-27 | 38.5% | -0.042R | -0.856 to +0.678 | -1.227 to +1.073 | 55.0 | sits out | **against** |
| S51 ICT opening-range sweep (5m) | nasdaq_stocks (101) | 0 | – to – | – | – | – | – | – | sits out | **sits out** |
| S52 ICT order block, New York killzone (5m) | cfd_proxies (8) | 13 | 2023-01-25 to 2024-08-21 | 30.8% | -0.180R | -0.665 to +0.360 | -0.910 to +0.764 | 51.0 | sits out | **against** |
| S52 ICT order block, New York killzone (5m) | nasdaq_stocks (101) | 0 | – to – | – | – | – | – | – | sits out | **sits out** |
| S53 Range mean reversion (5m) | cfd_proxies (8) | 0 | – to – | – | – | – | – | – | sits out | **sits out** |
| S53 Range mean reversion (5m) | nasdaq_stocks (101) | 0 | – to – | – | – | – | – | – | sits out | **sits out** |
| S54 Opening-drive momentum pullback (5m) | cfd_proxies (8) | 0 | – to – | – | – | – | – | – | sits out | **sits out** |
| S54 Opening-drive momentum pullback (5m) | nasdaq_stocks (101) | 0 | – to – | – | – | – | – | – | sits out | **sits out** |
| S55 ICT optimal trade entry (1h) | cfd_proxies (8) | 5 | 2025-07-18 to 2026-06-25 | 60.0% | +0.132R | -0.631 to +0.920 | -1.139 to +1.446 | 70.0 | base | **watch** |
| S55 ICT optimal trade entry (1h) | nasdaq_stocks (100) | 0 | – to – | – | – | – | – | – | sits out | **sits out** |
| S56 Range mean reversion (1h) | cfd_proxies (8) | 0 | – to – | – | – | – | – | – | sits out | **sits out** |
| S56 Range mean reversion (1h) | nasdaq_stocks (101) | 0 | – to – | – | – | – | – | – | sits out | **sits out** |
| S57 ICT sweep + BOS + FVG (4h) | cfd_proxies (0) | 0 | – to – | – | – | – | – | – | sits out | **no trades** |
| S57 ICT sweep + BOS + FVG (4h) | nasdaq_stocks (0) | 0 | – to – | – | – | – | – | – | sits out | **no trades** |
| S58 ICT sweep + BOS + IFVG (4h) | cfd_proxies (8) | 0 | – to – | – | – | – | – | – | sits out | **sits out** |
| S58 ICT sweep + BOS + IFVG (4h) | nasdaq_stocks (29) | 0 | – to – | – | – | – | – | – | sits out | **sits out** |
| S59 ICT sweep + BOS + order block (4h) | cfd_proxies (2) | 0 | – to – | – | – | – | – | – | sits out | **sits out** |
| S59 ICT sweep + BOS + order block (4h) | nasdaq_stocks (14) | 0 | – to – | – | – | – | – | – | sits out | **sits out** |
| S60 ICT optimal trade entry (4h) | cfd_proxies (6) | 0 | – to – | – | – | – | – | – | sits out | **sits out** |
| S60 ICT optimal trade entry (4h) | nasdaq_stocks (16) | 0 | – to – | – | – | – | – | – | sits out | **sits out** |

All strategies combined (every record trade, 2010-01-04 to 2026-12-03): 185273 trades, won 42.9%, +0.003R a trade; without S1 on stocks (most of the trades): 67669 trades, -0.039R. a combination's average is the trade-weighted average of its parts: combining adds trades, not edge.

Why each is not proven:

- S1 commodities: 58 record trades (needs 100); strict interval (99.95%) includes zero or less
- S1 etfs: strict interval (99.95%) includes zero or less
- S1 indices: no variant had a positive lower 95% bound on earlier data in any fold
- S1 stocks: strict interval (99.95%) includes zero or less; 12-month drawdown (95th pct) 61.0% over the 10.0% limit
- S2 commodities: no variant had a positive lower 95% bound on earlier data in any fold
- S2 etfs: no variant had a positive lower 95% bound on earlier data in any fold
- S2 indices: 19 record trades (needs 100); strict interval (99.95%) includes zero or less
- S2 stocks: strict interval (99.95%) includes zero or less; 12-month drawdown (95th pct) 33.4% over the 10.0% limit
- S3 stocks_filings: strict interval (99.95%) includes zero or less
- S4 stocks_filings: strict interval (99.95%) includes zero or less; 12-month drawdown (95th pct) 12.0% over the 10.0% limit
- S5 stocks_filings: no variant had a positive lower 95% bound on earlier data in any fold
- S6 commodities_1h: no variant had a positive lower 95% bound on earlier data in any fold
- S6 etfs_1h: no variant had a positive lower 95% bound on earlier data in any fold
- S6 indices_1h: no variant had a positive lower 95% bound on earlier data in any fold
- S7 commodities_1h: no variant had a positive lower 95% bound on earlier data in any fold
- S7 etfs_1h: no variant had a positive lower 95% bound on earlier data in any fold
- S7 indices_1h: no variant had a positive lower 95% bound on earlier data in any fold
- S8 commodities_1h: no variant had a positive lower 95% bound on earlier data in any fold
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
- S21 stocks_filings: no variant had a positive lower 95% bound on earlier data in any fold
- S22 stocks_filings: no variant had a positive lower 95% bound on earlier data in any fold
- S23 stocks_filings: no variant had a positive lower 95% bound on earlier data in any fold
- S24 cfd_proxies: strict interval (99.95%) includes zero or less
- S24 nasdaq_stocks: no variant had a positive lower 95% bound on earlier data in any fold
- S25 cfd_proxies: 66 record trades (needs 100); strict interval (99.95%) includes zero or less
- S25 nasdaq_stocks: no variant had a positive lower 95% bound on earlier data in any fold
- S26 cfd_proxies: strict interval (99.95%) includes zero or less
- S26 nasdaq_stocks: no variant had a positive lower 95% bound on earlier data in any fold
- S27 cfd_proxies: no variant had a positive lower 95% bound on earlier data in any fold
- S27 nasdaq_stocks: no variant had a positive lower 95% bound on earlier data in any fold
- S28 cfd_proxies: no variant had a positive lower 95% bound on earlier data in any fold
- S28 nasdaq_stocks: no variant had a positive lower 95% bound on earlier data in any fold
- S29 cfd_proxies: no variant had a positive lower 95% bound on earlier data in any fold
- S29 nasdaq_stocks: no variant had a positive lower 95% bound on earlier data in any fold
- S30 commodities: no variant had a positive lower 95% bound on earlier data in any fold
- S30 etfs: no variant had a positive lower 95% bound on earlier data in any fold
- S30 indices: no variant had a positive lower 95% bound on earlier data in any fold
- S30 stocks: strict interval (99.95%) includes zero or less; 12-month drawdown (95th pct) 210.4% over the 10.0% limit
- S31 commodities: no variant had a positive lower 95% bound on earlier data in any fold
- S31 etfs: no variant had a positive lower 95% bound on earlier data in any fold
- S31 indices: no variant had a positive lower 95% bound on earlier data in any fold
- S31 stocks: no variant had a positive lower 95% bound on earlier data in any fold
- S32 cfd_proxies: no variant had a positive lower 95% bound on earlier data in any fold
- S32 nasdaq_stocks: no variant had a positive lower 95% bound on earlier data in any fold
- S33 commodities: no variant had a positive lower 95% bound on earlier data in any fold
- S33 etfs: no variant had a positive lower 95% bound on earlier data in any fold
- S33 indices: no variant had a positive lower 95% bound on earlier data in any fold
- S33 stocks: no variant had a positive lower 95% bound on earlier data in any fold
- S34 cfd_proxies: no variant had a positive lower 95% bound on earlier data in any fold
- S34 nasdaq_stocks: no variant had a positive lower 95% bound on earlier data in any fold
- S35 stocks_filings: no variant had a positive lower 95% bound on earlier data in any fold
- S36 stocks_filings: no variant had a positive lower 95% bound on earlier data in any fold
- S37 nasdaq_filings_15m: no variant had a positive lower 95% bound on earlier data in any fold
- S38 stocks_filings: no variant had a positive lower 95% bound on earlier data in any fold
- S39 stocks_filings: no variant had a positive lower 95% bound on earlier data in any fold
- S40 cfd_proxies: no variant had a positive lower 95% bound on earlier data in any fold
- S40 nasdaq_stocks: no variant had a positive lower 95% bound on earlier data in any fold
- S41 cfd_proxies: 29 record trades (needs 100); strict interval (99.95%) includes zero or less
- S41 nasdaq_stocks: no variant had a positive lower 95% bound on earlier data in any fold
- S42 cfd_proxies: no variant had a positive lower 95% bound on earlier data in any fold
- S42 nasdaq_stocks: no variant had a positive lower 95% bound on earlier data in any fold
- S43 cfd_proxies: strict interval (99.95%) includes zero or less
- S43 nasdaq_stocks: no variant had a positive lower 95% bound on earlier data in any fold
- S44 cfd_proxies: no variant had a positive lower 95% bound on earlier data in any fold
- S44 nasdaq_stocks: no variant had a positive lower 95% bound on earlier data in any fold
- S45 cfd_proxies: 88 record trades (needs 100); strict interval (99.95%) includes zero or less
- S45 nasdaq_stocks: no variant had a positive lower 95% bound on earlier data in any fold
- S46 cfd_proxies: 41 record trades (needs 100); strict interval (99.95%) includes zero or less
- S46 nasdaq_stocks: no variant had a positive lower 95% bound on earlier data in any fold
- S47 cfd_proxies: 35 record trades (needs 100); strict interval (99.95%) includes zero or less
- S47 nasdaq_stocks: no variant had a positive lower 95% bound on earlier data in any fold
- S48 cfd_proxies: 59 record trades (needs 100); strict interval (99.95%) includes zero or less
- S48 nasdaq_stocks: no variant had a positive lower 95% bound on earlier data in any fold
- S49 cfd_proxies: no variant had a positive lower 95% bound on earlier data in any fold
- S49 nasdaq_stocks: no variant had a positive lower 95% bound on earlier data in any fold
- S50 cfd_proxies: no variant had a positive lower 95% bound on earlier data in any fold
- S50 nasdaq_stocks: no variant had a positive lower 95% bound on earlier data in any fold
- S51 cfd_proxies: 13 record trades (needs 100); strict interval (99.95%) includes zero or less
- S51 nasdaq_stocks: no variant had a positive lower 95% bound on earlier data in any fold
- S52 cfd_proxies: 13 record trades (needs 100); strict interval (99.95%) includes zero or less
- S52 nasdaq_stocks: no variant had a positive lower 95% bound on earlier data in any fold
- S53 cfd_proxies: no variant had a positive lower 95% bound on earlier data in any fold
- S53 nasdaq_stocks: no variant had a positive lower 95% bound on earlier data in any fold
- S54 cfd_proxies: no variant had a positive lower 95% bound on earlier data in any fold
- S54 nasdaq_stocks: no variant had a positive lower 95% bound on earlier data in any fold
- S55 cfd_proxies: 5 record trades (needs 100); strict interval (99.95%) includes zero or less
- S55 nasdaq_stocks: no variant had a positive lower 95% bound on earlier data in any fold
- S56 cfd_proxies: no variant had a positive lower 95% bound on earlier data in any fold
- S56 nasdaq_stocks: no variant had a positive lower 95% bound on earlier data in any fold
- S57 cfd_proxies: no record trades
- S57 nasdaq_stocks: no record trades
- S58 cfd_proxies: no variant had a positive lower 95% bound on earlier data in any fold
- S58 nasdaq_stocks: no variant had a positive lower 95% bound on earlier data in any fold
- S59 cfd_proxies: no variant had a positive lower 95% bound on earlier data in any fold
- S59 nasdaq_stocks: no variant had a positive lower 95% bound on earlier data in any fold
- S60 cfd_proxies: no variant had a positive lower 95% bound on earlier data in any fold
- S60 nasdaq_stocks: no variant had a positive lower 95% bound on earlier data in any fold

Caveats: stock groups are today's index members (survivorship bias flatters them); commodity prices are Yahoo continuous futures (roll gaps); the indices and commodities move together within a group, which the day-blocked interval allows for.

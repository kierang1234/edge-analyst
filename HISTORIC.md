# Historic cross-market study

Pre-registered in `research/historic_cross_market.json` before it was run; run 2026-11-22 10:51 UTC. Every setup unchanged (pinned by hash).
Development data only: no holdout window was read. Bars with no price range are dropped (amendment 1 in the plan). Costs: shares profile, estimates (`data/costs.csv`, confirmed=false).
**Evidence only.** This cannot approve a setup or turn on trade calls; a setup it supports still needs its forward test.
Reading: *supports* = 100+ trades, day-blocked 95% interval above 0 and better than 90% of random entries; *against* = net mean at or below 0; otherwise *unclear*.

## pre_qqq_indices

from 1950-01-03 (first bar with volume) to 1999-03-09, the day before QQQ's first bar: older than any data a setup here was designed or tested on. the strongest test here: unseen by date. The indices move together, so their trades are not independent: read the pooled number with that in mind.

| Setup | tf | Markets | Trades | Dates | Net a trade | 95% interval | Won | Random entries | Percentile vs random | Reading |
|---|---|---|---|---|---|---|---|---|---|---|
| daily_pullback_uptrend | 1d | 7 | 544 | 1962-12-19 to 1999-02-11 | -0.009R | -0.114 to +0.101 | 49.8% | +0.064R | 2.0 | **against** |
| tight_base_breakout | 1d | 7 | 86 | 1962-11-02 to 1998-03-06 | +0.411R | +0.099 to +0.724 | 61.6% | +0.165R | 97.5 | **unclear** |

## same_years_indices

1999-03-10 to 2018-07-17: the development years, on markets other than the Nasdaq-100. the same years the rules were designed in, and these indices move with the Nasdaq: weak evidence, mostly a check that results don't depend on QQQ alone

| Setup | tf | Markets | Trades | Dates | Net a trade | 95% interval | Won | Random entries | Percentile vs random | Reading |
|---|---|---|---|---|---|---|---|---|---|---|
| daily_pullback_uptrend | 1d | 6 | 756 | 1999-03-25 to 2018-06-26 | -0.013R | -0.120 to +0.099 | 48.4% | +0.054R | 1.5 | **against** |
| tight_base_breakout | 1d | 6 | 108 | 1999-04-12 to 2018-01-19 | +0.269R | -0.032 to +0.568 | 58.3% | +0.116R | 93.5 | **unclear** |

## hourly_index_etfs

development part of the hourly history (to 2025-12-20), regular session. about two years; same years as the QQQ hourly design data

| Setup | tf | Markets | Trades | Dates | Net a trade | 95% interval | Won | Random entries | Percentile vs random | Reading |
|---|---|---|---|---|---|---|---|---|---|---|
| orb_1h | 1h | 3 | 1291 | 2023-12-26 to 2025-12-19 | -0.034R | -0.095 to +0.026 | 48.6% | -0.076R | 94.5 | **against** |
| failed_breakout_1h | 1h | 3 | 769 | 2023-12-28 to 2025-12-19 | -0.104R | -0.172 to -0.035 | 42.0% | -0.116R | 65.5 | **against** |
| stochrsi_vol_1h | 1h | 3 | 51 | 2024-02-13 to 2025-12-17 | +0.018R | -0.216 to +0.255 | 54.9% | -0.067R | 84.0 | **unclear** |
| vwap_pullback_1h | 1h | 3 | 208 | 2023-12-29 to 2025-12-19 | -0.206R | -0.313 to -0.096 | 38.0% | -0.151R | 19.0 | **against** |

## non_nasdaq_stocks

development years (to 2018-07-17). today's members only (survivorship bias flatters the result); same years as the design

| Setup | tf | Markets | Trades | Dates | Net a trade | 95% interval | Won | Random entries | Percentile vs random | Reading |
|---|---|---|---|---|---|---|---|---|---|---|
| daily_pullback_uptrend | 1d | 237 | 39923 | 1962-10-15 to 2018-07-09 | +0.090R | +0.074 to +0.106 | 51.2% | +0.087R | 74.0 | **unclear** |
| tight_base_breakout | 1d | 237 | 15248 | 1962-03-21 to 2018-06-26 | +0.173R | +0.148 to +0.198 | 51.0% | +0.140R | 100.0 | **supports** |
| insider_buy_follow | 1d | 237 | 1158 | 2006-01-13 to 2018-06-14 | +0.159R | +0.098 to +0.221 | 55.4% | +0.117R | 90.0 | **unclear** |
| insider_sell_follow | 1d | 237 | 12753 | 2006-01-03 to 2018-07-10 | -0.156R | -0.181 to -0.131 | 39.0% | -0.177R | 100.0 | **against** |
| congress_buy_follow | 1d | 237 | 339 | 2015-01-09 to 2018-06-15 | -0.038R | -0.215 to +0.155 | 43.1% | +0.096R | 0.0 | **against** |
| congress_sell_follow | 1d | 237 | 242 | 2015-01-09 to 2018-06-11 | -0.124R | -0.267 to +0.040 | 38.8% | -0.117R | 52.0 | **against** |
| gov_contract_follow | 1d | 237 | 1538 | 2007-10-05 to 2018-06-18 | +0.152R | +0.089 to +0.218 | 52.5% | +0.135R | 76.0 | **unclear** |
| pelosi_follow | 1d | 237 | 3 | 2015-01-13 to 2016-02-18 | -0.255R | -1.020 to +0.734 | 33.3% | +0.128R | 24.0 | **against** |

Caveats: the indices move together, so pooled index trades are not independent. The stock cell uses today's members (survivorship bias flatters it) in the design years. Won % counts trades with net R above 0 and is not a probability for any future trade.

# Recent years (holdout read once, 22 Nov 2026)

Pre-registered in `research/historic_recent.json`. Markets these setups were never run on in these years; data to 2026-11-20. A pass needs 100+ trades, the 99.81% day-blocked interval (Bonferroni for 26 tests) above 0 and better than 90% of random entries. Evidence only: nothing switches on trade calls by itself.

| Cell | Setup | Trades | Dates | Net a trade | 95% interval | Strict interval | Won | Percentile vs random | Reading |
|---|---|---|---|---|---|---|---|---|---|
| recent_indices | daily_pullback_uptrend | 360 | 2018-07-18 to 2026-10-15 | +0.108R | -0.046 to +0.268 | -0.137 to +0.351 | 51.9% | 61.0 | **unclear** |
| recent_indices | tight_base_breakout | 62 | 2018-09-20 to 2026-11-04 | +0.214R | -0.146 to +0.535 | -0.337 to +0.719 | 56.5% | 76.5 | **unclear** |
| recent_hourly | orb_1h | 581 | 2025-12-22 to 2026-11-20 | -0.089R | -0.166 to -0.007 | -0.213 to +0.038 | 44.4% | 25.0 | **against** |
| recent_hourly | failed_breakout_1h | 333 | 2025-12-23 to 2026-11-19 | -0.134R | -0.232 to -0.039 | -0.287 to +0.017 | 41.4% | 22.0 | **against** |
| recent_hourly | stochrsi_vol_1h | 12 | 2026-02-03 to 2026-11-05 | +0.088R | -0.495 to +0.695 | -0.750 to +0.985 | 50.0% | 81.5 | **unclear** |
| recent_hourly | vwap_pullback_1h | 85 | 2025-12-22 to 2026-10-27 | -0.275R | -0.455 to -0.086 | -0.555 to +0.022 | 38.8% | 16.0 | **against** |
| recent_stocks_broad | daily_pullback_uptrend | 57917 | 2018-07-18 to 2026-11-18 | +0.049R | +0.021 to +0.077 | +0.005 to +0.093 | 49.2% | 0.0 | **unclear** |
| recent_stocks_broad | tight_base_breakout | 13863 | 2018-07-18 to 2026-11-10 | +0.038R | -0.008 to +0.090 | -0.033 to +0.124 | 46.7% | 0.0 | **unclear** |
| recent_stocks_broad | insider_buy_follow | 956 | 2018-07-18 to 2026-09-21 | +0.085R | +0.005 to +0.161 | -0.038 to +0.206 | 51.2% | 16.7 | **unclear** |
| recent_stocks_broad | insider_sell_follow | 10121 | 2018-07-18 to 2026-09-30 | -0.100R | -0.131 to -0.069 | -0.149 to -0.051 | 41.4% | 100.0 | **against** |
| recent_stocks_broad | congress_buy_follow | 579 | 2018-08-09 to 2026-10-20 | +0.012R | -0.113 to +0.146 | -0.175 to +0.219 | 47.0% | 0.0 | **unclear** |
| recent_stocks_broad | congress_sell_follow | 896 | 2018-07-27 to 2026-10-28 | -0.115R | -0.245 to +0.030 | -0.308 to +0.103 | 39.8% | 60.0 | **against** |
| recent_stocks_broad | gov_contract_follow | 1310 | 2018-07-18 to 2026-10-30 | +0.118R | +0.052 to +0.185 | +0.009 to +0.224 | 49.2% | 83.3 | **unclear** |
| recent_stocks_broad | pelosi_follow | 8 | 2018-11-09 to 2026-08-21 | -0.332R | -0.899 to +0.341 | -1.009 to +0.765 | 25.0% | 13.3 | **against** |
| recent_nasdaq_stocks | daily_pullback_uptrend | 4272 | 2018-07-18 to 2026-11-18 | +0.130R | +0.083 to +0.178 | +0.053 to +0.205 | 52.3% | 95.0 | **repeat (seen 5 Nov)** |
| recent_nasdaq_stocks | tight_base_breakout | 1051 | 2018-07-18 to 2026-11-06 | +0.042R | -0.039 to +0.124 | -0.080 to +0.173 | 46.6% | 0.0 | **repeat (seen 5 Nov)** |
| recent_nasdaq_stocks | insider_buy_follow | 237 | 2018-07-27 to 2026-08-27 | +0.107R | -0.021 to +0.240 | -0.092 to +0.306 | 54.0% | 60.0 | **unclear** |
| recent_nasdaq_stocks | insider_sell_follow | 4809 | 2018-07-18 to 2026-09-30 | -0.145R | -0.182 to -0.107 | -0.205 to -0.083 | 39.3% | 80.0 | **against** |
| recent_nasdaq_stocks | congress_buy_follow | 415 | 2018-08-07 to 2026-10-20 | +0.224R | +0.089 to +0.361 | +0.010 to +0.434 | 53.7% | 86.7 | **unclear** |
| recent_nasdaq_stocks | congress_sell_follow | 525 | 2018-08-02 to 2026-10-29 | -0.299R | -0.397 to -0.188 | -0.448 to -0.122 | 33.5% | 0.0 | **against** |
| recent_nasdaq_stocks | gov_contract_follow | 135 | 2018-08-17 to 2026-10-12 | +0.132R | -0.064 to +0.330 | -0.174 to +0.448 | 50.4% | 56.7 | **unclear** |
| recent_nasdaq_stocks | pelosi_follow | 40 | 2018-10-26 to 2026-08-21 | +0.058R | -0.335 to +0.481 | -0.547 to +0.743 | 45.0% | 26.7 | **unclear** |
| commodities_daily | daily_pullback_uptrend | 1874 | 1999-03-03 to 2026-10-30 | +0.059R | +0.008 to +0.114 | -0.023 to +0.143 | 48.1% | 24.0 | **unclear** |
| commodities_daily | tight_base_breakout | 712 | 1998-02-04 to 2026-09-15 | +0.172R | +0.070 to +0.274 | +0.015 to +0.330 | 47.1% | 92.0 | **supports** |
| commodities_hourly | orb_1h | 96 | 2024-07-03 to 2025-12-24 | -0.305R | -0.440 to -0.139 | -0.500 to -0.047 | 34.4% | 1.0 | **against** |
| commodities_hourly | failed_breakout_1h | 4335 | 2024-07-03 to 2026-11-20 | -0.067R | -0.095 to -0.041 | -0.110 to -0.026 | 44.9% | 100.0 | **against** |
| commodities_hourly | stochrsi_vol_1h | 317 | 2024-07-15 to 2026-11-19 | +0.035R | -0.049 to +0.119 | -0.094 to +0.174 | 51.1% | 100.0 | **unclear** |
| commodities_hourly | vwap_pullback_1h | 580 | 2024-07-10 to 2026-11-20 | -0.105R | -0.156 to -0.055 | -0.185 to -0.025 | 37.6% | 73.0 | **against** |

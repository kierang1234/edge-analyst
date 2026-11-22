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

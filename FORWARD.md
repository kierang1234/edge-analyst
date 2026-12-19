# Forward test (Part B)

Run 2026-12-19 13:35. Pre-registration: `validation/forward.json` (written 2026-11-05, before this code) and, for the event setups, `validation/forward_events.json`. Criteria: `validation/criteria.json`. Counted: closed trades signalled on or after each row's start date (UTC) only.

**It is too early to judge any of these. Each hypothesis is judged once, when it reaches its trigger (100 trades, or 100 weeks for the rotation); until then the numbers below are progress, not evidence, and the answer for every setup stays "no trade" (see VALIDATION.md).**

| Hypothesis | Market | TF | From | So far | Net expectancy so far (progress only) | Data through | Dev rate (window) | Est. date to trigger |
|---|---|---|---|---|---|---|---|---|
| daily_pullback_uptrend | QQQ | 1d | 2026-11-06 | 0 of 100 trades | none yet | 2026-12-18 00:00 | 0.8 trades/30 days (48 in 2013-07-19 to 2018-07-18) | 2037-05-16 |
| daily_pullback_uptrend | stocks | 1d | 2026-11-06 | 16 of 100 trades | -0.525R | 2026-12-18 00:00 | 16.8 trades/30 days (1019 in 2013-07-19 to 2018-07-18) | 2027-05-17 |
| tight_base_breakout | stocks | 1d | 2026-11-06 | 0 of 100 trades | none yet | 2026-12-18 00:00 | 6.1 trades/30 days (369 in 2013-07-19 to 2018-07-18) | 2028-04-25 |
| orb_1h | QQQ | 1h | 2026-11-06 | 22 of 100 trades | +0.215R | 2026-12-18 20:30 | 17.7 trades/30 days (437 in 2023-12-11 to 2025-12-21) | 2027-04-29 |
| weekly_momentum_rotation | stocks (portfolio) | 1w | 2026-11-06 | 0 of 100 weeks | none yet | no bars | 4.3 weeks/30 days (259 in 2013-07-13 to 2018-07-12) | 2028-10-10 |
| daily_pullback_uptrend_n100_all | stocks | 1d | 2026-11-22 | 31 of 100 trades | -0.616R | 2026-12-18 00:00 | 45.6 trades/30 days (2771 in 2013-07-19 to 2018-07-18) | 2027-02-01 |
| daily_pullback_uptrend_us_large | stocks | 1d | 2026-11-23 | 121 of 100 trades | -0.459R | 2026-12-18 00:00 | 165.9 trades/30 days (10094 in 2013-07-19 to 2018-07-18) | 2026-12-18 |
| congress_buy_follow_us_large | stocks | 1d | 2026-11-23 | 2 of 100 trades | -1.070R | 2026-12-18 00:00 | 10.9 trades/30 days (467 in 2015-01-09 to 2018-07-18) | 2027-09-13 |
| congress_sell_follow_us_large | stocks | 1d | 2026-11-23 | 8 of 100 trades | -1.053R | 2026-12-18 00:00 | 7.6 trades/30 days (327 in 2015-01-09 to 2018-07-18) | 2027-12-14 |
| insider_buy_follow_us_large | stocks | 1d | 2026-11-23 | 0 of 100 trades | none yet | 2026-12-18 00:00 | 9.9 trades/30 days (603 in 2013-07-19 to 2018-07-18) | 2027-10-16 |
| insider_sell_follow_us_large | stocks | 1d | 2026-11-23 | 0 of 100 trades | none yet | 2026-12-18 00:00 | 138.4 trades/30 days (8421 in 2013-07-19 to 2018-07-18) | 2027-01-08 |
| gov_contract_follow_us_large | stocks | 1d | 2026-11-23 | 6 of 100 trades | -0.043R | 2026-12-18 00:00 | 12.6 trades/30 days (768 in 2013-07-19 to 2018-07-18) | 2027-07-29 |
| tight_base_breakout_us_large | stocks | 1d | 2026-11-23 | 6 of 100 trades | -1.057R | 2026-12-18 00:00 | 60.9 trades/30 days (3703 in 2013-07-19 to 2018-07-18) | 2027-02-02 |
| pelosi_follow_us_large | stocks | 1d | 2026-11-23 | 0 of 100 trades | none yet | 2026-12-18 00:00 | 0.2 trades/30 days (8 in 2015-01-13 to 2018-07-18) | 2070-11-02 |
| daily_pullback_uptrend_indices | indices | 1d | 2026-11-23 | 0 of 100 trades | none yet | 2026-12-18 00:00 | 2.1 trades/30 days (125 in 2013-07-19 to 2018-07-18) | 2030-12-17 |
| tight_base_breakout_indices | indices | 1d | 2026-11-23 | 0 of 100 trades | none yet | 2026-12-18 00:00 | 0.4 trades/30 days (27 in 2013-07-19 to 2018-07-18) | 2045-06-20 |
| orb_1h_indices | indices | 1h | 2026-11-23 | 47 of 100 trades | +0.281R | 2026-12-18 20:30 | 53.4 trades/30 days (1291 in 2023-12-26 to 2025-12-21) | 2027-01-16 |
| failed_breakout_1h_indices | indices | 1h | 2026-11-23 | 29 of 100 trades | +0.238R | 2026-12-18 20:30 | 31.9 trades/30 days (769 in 2023-12-28 to 2025-12-21) | 2027-02-22 |
| stochrsi_vol_1h_indices | indices | 1h | 2026-11-23 | 2 of 100 trades | -1.019R | 2026-12-18 20:30 | 2.3 trades/30 days (51 in 2024-02-13 to 2025-12-21) | 2030-07-09 |
| vwap_pullback_1h_indices | indices | 1h | 2026-11-23 | 9 of 100 trades | -0.359R | 2026-12-18 20:30 | 8.6 trades/30 days (208 in 2023-12-29 to 2025-12-21) | 2027-10-29 |
| insider_buy_follow | stocks | 1d | 2026-11-07 | 0 of 100 trades | none yet | 2026-12-18 00:00 | 0.5 trades/30 days (32 in 2013-07-19 to 2018-07-18) | 2042-07-30 |
| congress_buy_follow | stocks | 1d | 2026-11-07 | 1 of 100 trades | -1.069R | 2026-12-18 00:00 | 1.7 trades/30 days (94 in 2014-01-15 to 2018-07-18) | 2031-09-15 |
| pelosi_follow | stocks | 1d | 2026-11-07 | 0 of 100 trades | none yet | 2026-12-18 00:00 | 0.2 trades/30 days (5 in 2016-02-18 to 2018-07-18) | 2075-03-16 |
| gov_contract_follow | stocks | 1d | 2026-11-07 | 1 of 100 trades | -0.339R | 2026-12-18 00:00 | 0.2 trades/30 days (13 in 2013-07-19 to 2018-07-18) | 2065-01-05 |
| email_confluence | QQQ + 14 stocks | 1h | 2026-11-10 | 7 of 100 trades | -0.891R | 2026-12-18 20:30 | 13.3 trades/30 days (40 in 2025-09-22 to 2025-12-21) | 2027-07-15 |
| email_confluence_4of6 | QQQ + 14 stocks | 1h | 2026-11-10 | 84 of 100 trades | -0.619R | 2026-12-18 20:30 | 132.0 trades/30 days (396 in 2025-09-22 to 2025-12-21) | 2026-12-21 |
| email_ordered_v2 | QQQ + 14 stocks | 1h | 2026-11-11 | 12 of 100 trades | -0.201R | 2026-12-18 20:30 | 15.0 trades/30 days (45 in 2025-09-22 to 2025-12-21) | 2027-06-12 |
| email_ordered_v2_close | QQQ + 14 stocks | 1h | 2026-11-11 | 42 of 100 trades | -0.218R | 2026-12-18 20:30 | 48.0 trades/30 days (144 in 2025-09-22 to 2025-12-21) | 2027-01-23 |
| email_v3 | QQQ + 14 stocks | 1h | 2026-11-11 | 3 of 100 trades | -0.363R | 2026-12-18 20:30 | 5.7 trades/30 days (17 in 2025-09-22 to 2025-12-21) | 2028-05-14 |
| email_v4c | QQQ + 14 stocks | 1h | 2026-11-11 | 1 of 100 trades | -1.017R | 2026-12-18 20:30 | 1.7 trades/30 days (5 in 2025-09-22 to 2025-12-21) | 2031-11-04 |
| email_v4g | QQQ + 14 stocks | 1h | 2026-11-11 | 6 of 100 trades | -0.514R | 2026-12-18 20:30 | 9.0 trades/30 days (27 in 2025-09-22 to 2025-12-21) | 2027-10-27 |
| futures_v2 | index futures + commodities | 1h | 2026-11-11 | 33 of 100 trades | +0.110R | 2026-12-18 21:00 | 39.7 trades/30 days (119 in 2025-09-22 to 2025-12-21) | 2027-02-06 |
| futures_v3 | index futures + commodities | 1h | 2026-11-11 | 20 of 100 trades | -0.384R | 2026-12-18 21:00 | 24.7 trades/30 days (74 in 2025-09-22 to 2025-12-21) | 2027-03-25 |
| futures_v4c | index futures + commodities | 1h | 2026-11-11 | 8 of 100 trades | -0.155R | 2026-12-18 21:00 | 5.7 trades/30 days (17 in 2025-09-22 to 2025-12-21) | 2028-04-18 |
| futures_v4g | index futures + commodities | 1h | 2026-11-11 | 22 of 100 trades | -0.083R | 2026-12-18 21:00 | 26.0 trades/30 days (78 in 2025-09-22 to 2025-12-21) | 2027-03-18 |
| futures_v3_5of6 | index futures + commodities | 1h | 2026-11-11 | 79 of 100 trades | -0.114R | 2026-12-18 21:00 | no development trades | unknown |
| futures_v3_5of6_anydir | index futures + commodities | 1h | 2026-11-12 | 125 of 100 trades | +0.015R | 2026-12-18 21:00 | no development trades | 2026-12-18 |

## Notes

- Net expectancy uses the shares cost profile in `data/costs.csv`; every row there is `confirmed=false`, so costs are estimates.
- Estimated dates divide the trades still needed by the setup's trades per calendar day over the last 5 years of development data (all of it for orb_1h, which has about 2 years). They are planning estimates, not forecasts, and the stock rate depends on how often the market is in the setup's regime.
- QQQ is a labelled proxy for the Trading 212 US Tech 100 CFD. Stock results use today's Nasdaq-100 list (survivorship bias) and are capped at Watch by the criteria.
- Bars before the start (including the Prompt 5 holdout window) are loaded only to warm up indicators. The holdout is not claimed and no result from it is used.
- futures_v2 / v3 / v4c / v4g run the same rules on index futures, GER40, metals, energy and agricultural futures (`validation/forward_futures.json`), with Yahoo 1h bars fetched at run time: run it with a network connection.
- email_v4c and email_v4g test two v4 variants (`validation/forward_confluence_v4.json`) that the in-sample split-half study did not accept; they are not emailed.
- email_v3 tests the email check used from 10 Nov 2026 (`validation/forward_confluence_v3.json`): liquidity, 4H bias, structure, IFVG/FVG/OB, same-day target, direction signals; without the Edge Analyst scan filter the emails add. QQQ and stocks only.
- email_ordered_v2 tests the ordered check the emails use from 10 Nov 2026 (`validation/forward_confluence_v2.json`): volume, 4H sweep, structure + zone, targets, confirmations. It covers QQQ and the stocks in the bar store only, not the indices and commodities the emails also send.
- email_confluence rows test the emails' six checks at 6 of 6 and at 4 of 6 (`validation/forward_confluence.json`), on both sides, without the scan's bias filter. Pooled with stocks, so capped at Watch.
- Re-run: `python -m quantscreen.data update` then `python -m quantscreen.bt forward`.

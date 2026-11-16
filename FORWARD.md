# Forward test (Part B)

Run 2026-11-16 22:05. Pre-registration: `validation/forward.json` (written 2026-11-05, before this code) and, for the event setups, `validation/forward_events.json`. Criteria: `validation/criteria.json`. Counted: closed trades signalled on or after each row's start date (UTC) only.

**It is too early to judge any of these. Each hypothesis is judged once, when it reaches its trigger (100 trades, or 100 weeks for the rotation); until then the numbers below are progress, not evidence, and the answer for every setup stays "no trade" (see VALIDATION.md).**

| Hypothesis | Market | TF | From | So far | Net expectancy so far (progress only) | Data through | Dev rate (window) | Est. date to trigger |
|---|---|---|---|---|---|---|---|---|
| daily_pullback_uptrend | QQQ | 1d | 2026-11-06 | 0 of 100 trades | none yet | 2026-11-13 00:00 | 0.8 trades/30 days (48 in 2013-07-19 to 2018-07-18) | 2037-04-11 |
| daily_pullback_uptrend | stocks | 1d | 2026-11-06 | 0 of 100 trades | none yet | 2026-11-13 00:00 | 16.8 trades/30 days (1019 in 2013-07-19 to 2018-07-18) | 2027-05-11 |
| tight_base_breakout | stocks | 1d | 2026-11-06 | 0 of 100 trades | none yet | 2026-11-13 00:00 | 6.1 trades/30 days (369 in 2013-07-19 to 2018-07-18) | 2028-03-21 |
| orb_1h | QQQ | 1h | 2026-11-06 | 5 of 100 trades | -0.006R | 2026-11-16 20:30 | 17.7 trades/30 days (437 in 2023-12-11 to 2025-12-21) | 2027-04-25 |
| weekly_momentum_rotation | stocks (portfolio) | 1w | 2026-11-06 | 0 of 100 weeks | none yet | 2026-11-09 00:00 | 4.3 weeks/30 days (259 in 2013-07-13 to 2018-07-12) | 2028-10-13 |
| insider_buy_follow | stocks | 1d | 2026-11-07 | 0 of 100 trades | none yet | 2026-11-13 00:00 | 0.5 trades/30 days (32 in 2013-07-19 to 2018-07-18) | 2042-06-25 |
| congress_buy_follow | stocks | 1d | 2026-11-07 | 0 of 100 trades | none yet | 2026-11-13 00:00 | 1.7 trades/30 days (94 in 2014-01-15 to 2018-07-18) | 2031-08-29 |
| pelosi_follow | stocks | 1d | 2026-11-07 | 0 of 100 trades | none yet | 2026-11-13 00:00 | 0.2 trades/30 days (5 in 2016-02-18 to 2018-07-18) | 2075-02-09 |
| gov_contract_follow | stocks | 1d | 2026-11-07 | 0 of 100 trades | none yet | 2026-11-13 00:00 | 0.2 trades/30 days (13 in 2013-07-19 to 2018-07-18) | 2065-04-20 |
| email_confluence | QQQ + 14 stocks | 1h | 2026-11-10 | 0 of 100 trades | none yet | 2026-11-16 20:30 | 13.3 trades/30 days (40 in 2025-09-22 to 2025-12-21) | 2027-06-29 |
| email_confluence_4of6 | QQQ + 14 stocks | 1h | 2026-11-10 | 12 of 100 trades | -0.594R | 2026-11-16 20:30 | 132.0 trades/30 days (396 in 2025-09-22 to 2025-12-21) | 2026-12-06 |
| email_ordered_v2 | QQQ + 14 stocks | 1h | 2026-11-11 | 1 of 100 trades | +0.601R | 2026-11-16 20:30 | 15.0 trades/30 days (45 in 2025-09-22 to 2025-12-21) | 2027-06-02 |
| email_ordered_v2_close | QQQ + 14 stocks | 1h | 2026-11-11 | 4 of 100 trades | -0.254R | 2026-11-16 20:30 | 48.0 trades/30 days (144 in 2025-09-22 to 2025-12-21) | 2027-01-15 |
| email_v3 | QQQ + 14 stocks | 1h | 2026-11-11 | 0 of 100 trades | none yet | 2026-11-16 20:30 | 5.7 trades/30 days (17 in 2025-09-22 to 2025-12-21) | 2028-04-28 |
| email_v4c | QQQ + 14 stocks | 1h | 2026-11-11 | 0 of 100 trades | none yet | 2026-11-16 20:30 | 1.7 trades/30 days (5 in 2025-09-22 to 2025-12-21) | 2031-10-21 |
| email_v4g | QQQ + 14 stocks | 1h | 2026-11-11 | 0 of 100 trades | none yet | 2026-11-16 20:30 | 9.0 trades/30 days (27 in 2025-09-22 to 2025-12-21) | 2027-10-15 |
| futures_v2 | index futures + commodities | 1h | 2026-11-11 | 5 of 100 trades | -0.284R | 2026-11-16 21:00 | 39.7 trades/30 days (119 in 2025-09-22 to 2025-12-21) | 2027-01-26 |
| futures_v3 | index futures + commodities | 1h | 2026-11-11 | 2 of 100 trades | -0.209R | 2026-11-16 21:00 | 24.7 trades/30 days (74 in 2025-09-22 to 2025-12-21) | 2027-03-15 |
| futures_v4c | index futures + commodities | 1h | 2026-11-11 | 2 of 100 trades | -0.279R | 2026-11-16 21:00 | 5.7 trades/30 days (17 in 2025-09-22 to 2025-12-21) | 2028-04-17 |
| futures_v4g | index futures + commodities | 1h | 2026-11-11 | 4 of 100 trades | -0.712R | 2026-11-16 21:00 | 26.0 trades/30 days (78 in 2025-09-22 to 2025-12-21) | 2027-03-06 |
| futures_v3_5of6 | index futures + commodities | 1h | 2026-11-11 | 11 of 100 trades | +0.071R | 2026-11-16 21:00 | no development trades | unknown |
| futures_v3_5of6_anydir | index futures + commodities | 1h | 2026-11-12 | 11 of 100 trades | +0.089R | 2026-11-16 21:00 | no development trades | unknown |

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

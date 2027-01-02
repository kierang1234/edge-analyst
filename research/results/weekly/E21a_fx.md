# E21a Daily trend, <=5-day trade — fx

Brief S21, tier 1. Timeframe 1d (end-of-day data). Markets: EURUSD=X. 

**Status: FAIL**. Holding period: Intraday.

Why not PASS: no walk-forward trades (no variant was positive on its training years).

## Walk-forward picks

| fold | variant | train lower bound |
|---|---|---|
| 2008-01-01 to 2009-01-01 | sits out | None |
| 2009-01-01 to 2010-01-01 | sits out | None |
| 2010-01-01 to 2011-01-01 | sits out | None |
| 2011-01-01 to 2012-01-01 | sits out | None |
| 2012-01-01 to 2013-01-01 | sits out | None |
| 2013-01-01 to 2014-01-01 | sits out | None |
| 2014-01-01 to 2015-01-01 | sits out | None |
| 2015-01-01 to 2016-01-01 | sits out | None |
| 2016-01-01 to 2017-01-01 | sits out | None |
| 2017-01-01 to 2018-01-01 | sits out | None |
| 2018-01-01 to 2019-01-01 | sits out | None |
| 2019-01-01 to 2020-01-01 | sits out | None |
| 2020-01-01 to 2021-01-01 | sits out | None |
| 2021-01-01 to 2022-01-01 | sits out | None |
| 2022-01-01 to 2023-01-01 | sits out | None |
| 2023-01-01 to 2024-01-01 | sits out | None |
| 2024-01-01 to 2025-01-01 | sits out | None |
| 2025-01-01 to 2026-01-01 | sits out | None |
| 2026-01-01 to 2027-01-01 | sits out | None |
| 2027-01-01 to 2027-01-01 | sits out | None |

Today's pick (from all trades so far): sits out.

## Parameter plateau (whole history, IN-SAMPLE: for sensitivity only, never for picking)

| variant | rule | hold | trades | avg_r | win_pct |
|---|---|---|---|---|---|
| mom126_daily1 | mom126 | daily1 | 2924 | -0.0096 | 19.1 |
| mom126_week5 | mom126 | week5 | 617 | -0.0181 | 47.8 |
| mom252_daily1 | mom252 | daily1 | 2861 | -0.0199 | 17.0 |
| mom252_week5 | mom252 | week5 | 604 | -0.0579 | 44.2 |
| sma100_daily1 | sma100 | daily1 | 2938 | -0.0141 | 18.7 |
| sma100_week5 | sma100 | week5 | 621 | -0.048 | 46.9 |
| sma200_daily1 | sma200 | daily1 | 2888 | -0.0141 | 18.6 |
| sma200_week5 | sma200 | week5 | 610 | -0.0435 | 47.2 |

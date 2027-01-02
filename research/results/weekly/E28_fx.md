# E28 NR7 breakout — fx

Brief S28, tier 2. Timeframe 1d (end-of-day data). Markets: EURUSD=X. 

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

| variant | exit | trend | trades | avg_r | win_pct |
|---|---|---|---|---|---|
| r2_5d_any | r2_5d | any | 654 | -0.102 | 38.1 |
| r2_5d_with200 | r2_5d | with200 | 470 | -0.2679 | 33.0 |
| same_day_any | same_day | any | 765 | -0.3071 | 14.5 |
| same_day_with200 | same_day | with200 | 519 | -0.4812 | 12.1 |

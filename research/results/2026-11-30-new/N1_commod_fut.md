# N1 IBS mean reversion — commod_fut

Brief new, tier 2. Timeframe 1d (end-of-day data). Markets: GC=F, CL=F. 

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
| 2026-01-01 to 2026-11-07 | sits out | None |

Today's pick (from all trades so far): sits out.

## Parameter plateau (whole history, IN-SAMPLE: for sensitivity only, never for picking)

| variant | t | exit | trades | avg_r | win_pct |
|---|---|---|---|---|---|
| t0.15_ibs_high | 0.15 | ibs_high | 649 | -0.0011 | 58.6 |
| t0.15_next_close | 0.15 | next_close | 834 | -0.0108 | 49.3 |
| t0.25_ibs_high | 0.25 | ibs_high | 961 | 0.0023 | 58.9 |
| t0.25_next_close | 0.25 | next_close | 1345 | -0.0088 | 51.2 |

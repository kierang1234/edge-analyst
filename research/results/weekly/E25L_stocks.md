# E25L Post-gap drift, 10-day hold — stocks

Brief S25, tier 1. Timeframe 1d (end-of-day data). Markets: AAPL, MSFT, NVDA, AMZN, GOOGL, META, AVGO, TSLA, COST, NFLX, AMD, PEP …. Stocks are today's Nasdaq-100 liquid members (survivorship bias). Costs: Trading 212 stock CFD with the nightly fee.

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
| 2026-01-01 to 2026-12-08 | sits out | None |

Today's pick (from all trades so far): sits out.

## Parameter plateau (whole history, IN-SAMPLE: for sensitivity only, never for picking)

| variant | g | dirs | trades | avg_r | win_pct |
|---|---|---|---|---|---|
| g3_h10_both | 0.03 | both | 1743 | -0.0892 | 43.3 |
| g3_h10_long | 0.03 | long | 959 | -0.0423 | 45.2 |
| g5_h10_both | 0.05 | both | 1011 | -0.0918 | 41.9 |
| g5_h10_long | 0.05 | long | 535 | -0.0625 | 43.2 |

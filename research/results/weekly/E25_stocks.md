# E25 Post-gap drift (high volume) — stocks

Brief S25, tier 1. Timeframe 1d (end-of-day data). Markets: AAPL, MSFT, NVDA, AMZN, GOOGL, META, AVGO, TSLA, COST, NFLX, AMD, PEP …. Stocks are today's Nasdaq-100 liquid members (survivorship bias: biased upward). Costs: Trading 212 stock CFD.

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
| 2026-01-01 to 2026-12-11 | sits out | None |

Today's pick (from all trades so far): sits out.

## Parameter plateau (whole history, IN-SAMPLE: for sensitivity only, never for picking)

| variant | g | hold | dirs | trades | avg_r | win_pct |
|---|---|---|---|---|---|---|
| g3_h2_both | 0.03 | 2 | both | 1822 | -0.0251 | 47.2 |
| g3_h2_long | 0.03 | 2 | long | 989 | -0.0447 | 44.9 |
| g3_h5_both | 0.03 | 5 | both | 1781 | -0.0487 | 47.4 |
| g3_h5_long | 0.03 | 5 | long | 970 | -0.0459 | 47.3 |
| g5_h2_both | 0.05 | 2 | both | 1035 | -0.0078 | 49.3 |
| g5_h2_long | 0.05 | 2 | long | 545 | -0.0491 | 43.9 |
| g5_h5_both | 0.05 | 5 | both | 1020 | -0.0446 | 47.0 |
| g5_h5_long | 0.05 | 5 | long | 538 | -0.0674 | 45.4 |

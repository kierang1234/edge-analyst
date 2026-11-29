# E22 Weekly trend, daily pullback — commod_fut

Brief S22, tier 1. Timeframe 1d (end-of-day data). Markets: GC=F, CL=F. 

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
| 2026-01-01 to 2026-11-13 | sits out | None |

Today's pick (from all trades so far): sits out.

## Parameter plateau (whole history, IN-SAMPLE: for sensitivity only, never for picking)

| variant | trigger | exit | dirs | trades | avg_r | win_pct |
|---|---|---|---|---|---|---|
| down3_extreme5_both | down3 | extreme5 | both | 354 | -0.0203 | 49.7 |
| down3_extreme5_long | down3 | extreme5 | long | 231 | -0.0502 | 47.2 |
| down3_r2_both | down3 | r2 | both | 351 | -0.0266 | 48.1 |
| down3_r2_long | down3 | r2 | long | 228 | -0.0615 | 44.7 |
| down3_same_day_both | down3 | same_day | both | 419 | 0.0273 | 52.7 |
| down3_same_day_long | down3 | same_day | long | 272 | 0.0377 | 54.4 |
| ema20_extreme5_both | ema20 | extreme5 | both | 534 | -0.0033 | 49.8 |
| ema20_extreme5_long | ema20 | extreme5 | long | 341 | -0.0019 | 50.7 |
| ema20_r2_both | ema20 | r2 | both | 532 | -0.0121 | 49.1 |
| ema20_r2_long | ema20 | r2 | long | 341 | -0.0065 | 49.9 |
| ema20_same_day_both | ema20 | same_day | both | 943 | -0.0164 | 49.5 |
| ema20_same_day_long | ema20 | same_day | long | 602 | -0.0155 | 50.3 |
| rsi3_extreme5_both | rsi3 | extreme5 | both | 322 | 0.0141 | 50.0 |
| rsi3_extreme5_long | rsi3 | extreme5 | long | 204 | 0.015 | 48.5 |
| rsi3_r2_both | rsi3 | r2 | both | 322 | 0.0097 | 49.7 |
| rsi3_r2_long | rsi3 | r2 | long | 204 | 0.0077 | 48.0 |
| rsi3_same_day_both | rsi3 | same_day | both | 423 | 0.0026 | 48.2 |
| rsi3_same_day_long | rsi3 | same_day | long | 267 | 0.0045 | 47.9 |

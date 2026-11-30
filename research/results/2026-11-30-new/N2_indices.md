# N2 Double seven — indices

Brief new, tier 2. Timeframe 1d (end-of-day data). Markets: QQQ, SPY, DIA, IWM. 

**Status: PROMISING**. Holding period: Multi-day (up to 5 days).

Why not PASS: 95% interval includes zero; deflated Sharpe 0.007 < 0.95 after 514 trials; profit factor 1.119 < 1.2; random-entry percentile 56.0 < 95; does not beat buy-and-hold over the same exposure (64.07% vs 65.41%).

## Walk-forward record (out of sample, after Trading 212 costs)

- 396 trades, 2018-01-30 to 2026-11-17, 3.75 a month
- won 55.6%, +0.023R a trade (before spread and financing +0.038R; at 1.5x costs +0.015R; perfect fill None)
- 95% day-blocked interval [-0.0429, 0.0907], profit factor 1.119, max drawdown 17.76R, 12-month Monte Carlo drawdown (95th pct, 0.5% risk) 3.3%, longest losing run 10
- deflated Sharpe (monthly R) 0.0069 over 514 trials (stricter, trials' own spread: 0.0); Bonferroni interval [-0.1102, 0.1555]; random entries {'reps': 200, 'random_mean': 0.0158, 'random_p95': 0.0648, 'pctl': 56.0}; flipped signal -0.0846R; buy-and-hold over the same exposure {'strategy_pct': 64.07, 'buy_hold_pct': 65.41, 'beats': False}
- hold: median 144.0 h, max 168.0 h, 99.7% held overnight

## By market

| | trades | won | avg R |
|---|---|---|---|
| DIA | 106 | 53.8% | +0.003 |
| IWM | 91 | 51.6% | +0.011 |
| QQQ | 99 | 59.6% | +0.043 |
| SPY | 100 | 57.0% | +0.034 |

## By year

| | trades | won | avg R |
|---|---|---|---|
| 2018 | 57 | 54.4% | -0.040 |
| 2019 | 45 | 48.9% | -0.052 |
| 2020 | 38 | 47.4% | -0.137 |
| 2022 | 9 | 33.3% | -0.439 |
| 2023 | 55 | 56.4% | +0.036 |
| 2024 | 76 | 61.8% | +0.141 |
| 2025 | 52 | 71.2% | +0.140 |
| 2026 | 64 | 48.4% | +0.044 |

## By regime

| | trades | won | avg R |
|---|---|---|---|
| ? ? | 67 | 58.2% | +0.108 |
| QQQ<200d VIX<20 | 6 | 33.3% | -0.135 |
| QQQ<200d VIX>=20 | 1 | 100.0% | +0.038 |
| QQQ>200d VIX<20 | 283 | 53.7% | -0.009 |
| QQQ>200d VIX>=20 | 39 | 66.7% | +0.127 |

## By hour (ET)

| | trades | won | avg R |
|---|---|---|---|
| 19 | 131 | 57.3% | -0.009 |
| 20 | 265 | 54.7% | +0.038 |

## Filters on the record (each a counted trial)

| filter | trades | won | avg R | change | 95% interval |
|---|---|---|---|---|---|
| trend200 | 329 | 55.0% | +0.005 | -0.017 | [-0.071, 0.0827] |
| vix_term | 317 | 54.3% | -0.002 | -0.025 | [-0.0803, 0.0754] |
| vix_level | 309 | 54.4% | +0.005 | -0.018 | [-0.073, 0.0801] |
| events | 250 | 57.2% | +0.034 | +0.012 | [-0.0428, 0.1076] |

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
| 2018-01-01 to 2019-01-01 | s3.5 | 0.0089 |
| 2019-01-01 to 2020-01-01 | s3.5 | 0.0058 |
| 2020-01-01 to 2021-01-01 | s3.5 | 0.0027 |
| 2021-01-01 to 2022-01-01 | sits out | None |
| 2022-01-01 to 2023-01-01 | s3.5 | 0.0043 |
| 2023-01-01 to 2024-01-01 | s3.5 | 0.0019 |
| 2024-01-01 to 2025-01-01 | s3.5 | 0.0029 |
| 2025-01-01 to 2026-01-01 | s3.5 | 0.0091 |
| 2026-01-01 to 2026-11-25 | s3.5 | 0.0137 |

Today's pick (from all trades so far): s3.5.

## Parameter plateau (whole history, IN-SAMPLE: for sensitivity only, never for picking)

| variant | stop | trades | avg_r | win_pct |
|---|---|---|---|---|
| s2.5 | 2.5 | 1425 | 0.0403 | 57.7 |
| s3.5 | 3.5 | 1407 | 0.04 | 58.2 |

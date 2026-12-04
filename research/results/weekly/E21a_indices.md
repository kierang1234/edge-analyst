# E21a Daily trend, <=5-day trade — indices

Brief S21, tier 1. Timeframe 1d (end-of-day data). Markets: QQQ, SPY, DIA, IWM. 

**Status: PROMISING**. Holding period: Multi-day (up to 5 days).

Why not PASS: 95% interval includes zero; deflated Sharpe 0.002 < 0.95 after 514 trials; profit factor 1.023 < 1.2; not positive at 1.5x costs (-0.0048); random-entry percentile 48.5 < 95; does not beat buy-and-hold over the same exposure (-30.31% vs 208.98%).

## Walk-forward record (out of sample, after Trading 212 costs)

- 1228 trades, 2009-01-09 to 2026-11-27, 5.72 a month
- won 53.1%, +0.007R a trade (before spread and financing +0.031R; at 1.5x costs -0.005R; perfect fill None)
- 95% day-blocked interval [-0.0603, 0.0773], profit factor 1.023, max drawdown 26.86R, 12-month Monte Carlo drawdown (95th pct, 0.5% risk) 6.5%, longest losing run 15
- deflated Sharpe (monthly R) 0.0023 over 514 trials (stricter, trials' own spread: 0.0); Bonferroni interval [-0.1295, 0.1441]; random entries {'reps': 200, 'random_mean': 0.0086, 'random_p95': 0.0513, 'pctl': 48.5}; flipped signal -0.083R; buy-and-hold over the same exposure {'strategy_pct': -30.31, 'buy_hold_pct': 208.98, 'beats': False}
- hold: median 96.0 h, max 168.0 h, 98.4% held overnight

## By market

| | trades | won | avg R |
|---|---|---|---|
| DIA | 303 | 55.1% | +0.039 |
| IWM | 306 | 51.6% | -0.018 |
| QQQ | 310 | 52.3% | -0.007 |
| SPY | 309 | 53.4% | +0.016 |

## By year

| | trades | won | avg R |
|---|---|---|---|
| 2009 | 112 | 45.5% | -0.116 |
| 2013 | 115 | 57.4% | +0.095 |
| 2014 | 115 | 50.4% | -0.075 |
| 2019 | 112 | 50.9% | +0.006 |
| 2020 | 112 | 54.5% | +0.010 |
| 2021 | 117 | 59.0% | +0.067 |
| 2022 | 111 | 45.9% | -0.105 |
| 2023 | 109 | 59.6% | +0.115 |
| 2024 | 112 | 58.9% | +0.105 |
| 2025 | 110 | 48.2% | -0.041 |
| 2026 | 103 | 53.4% | +0.019 |

## By regime

| | trades | won | avg R |
|---|---|---|---|
| ? ? | 41 | 70.7% | +0.503 |
| QQQ<200d VIX<20 | 25 | 44.0% | -0.127 |
| QQQ<200d VIX>=20 | 171 | 48.0% | -0.077 |
| QQQ>200d VIX<20 | 732 | 53.6% | -0.021 |
| QQQ>200d VIX>=20 | 259 | 53.3% | +0.078 |

## By hour (ET)

| | trades | won | avg R |
|---|---|---|---|
| 19 | 427 | 49.6% | -0.024 |
| 20 | 801 | 54.9% | +0.024 |

## Filters on the record (each a counted trial)

| filter | trades | won | avg R | change | 95% interval |
|---|---|---|---|---|---|
| trend200 | 1041 | 53.1% | -0.008 | -0.016 | [-0.0803, 0.0655] |
| vix_term | 911 | 54.0% | -0.009 | -0.016 | [-0.0916, 0.0743] |
| vix_level | 1099 | 51.6% | -0.035 | -0.043 | [-0.1071, 0.0354] |
| events | 944 | 50.7% | -0.038 | -0.045 | [-0.1211, 0.044] |

## Walk-forward picks

| fold | variant | train lower bound |
|---|---|---|
| 2008-01-01 to 2009-01-01 | sits out | None |
| 2009-01-01 to 2010-01-01 | mom252_week5 | 0.0038 |
| 2010-01-01 to 2011-01-01 | sits out | None |
| 2011-01-01 to 2012-01-01 | sits out | None |
| 2012-01-01 to 2013-01-01 | sits out | None |
| 2013-01-01 to 2014-01-01 | mom252_week5 | 0.0024 |
| 2014-01-01 to 2015-01-01 | mom252_week5 | 0.0084 |
| 2015-01-01 to 2016-01-01 | sits out | None |
| 2016-01-01 to 2017-01-01 | sits out | None |
| 2017-01-01 to 2018-01-01 | sits out | None |
| 2018-01-01 to 2019-01-01 | sits out | None |
| 2019-01-01 to 2020-01-01 | mom252_week5 | 0.0058 |
| 2020-01-01 to 2021-01-01 | mom252_week5 | 0.0041 |
| 2021-01-01 to 2022-01-01 | mom252_week5 | 0.0044 |
| 2022-01-01 to 2023-01-01 | mom252_week5 | 0.0045 |
| 2023-01-01 to 2024-01-01 | mom252_week5 | 0.0002 |
| 2024-01-01 to 2025-01-01 | mom252_week5 | 0.0037 |
| 2025-01-01 to 2026-01-01 | mom252_week5 | 0.0074 |
| 2026-01-01 to 2026-12-05 | mom252_week5 | 0.0048 |

Today's pick (from all trades so far): mom252_week5.

## Parameter plateau (whole history, IN-SAMPLE: for sensitivity only, never for picking)

| variant | rule | hold | trades | avg_r | win_pct |
|---|---|---|---|---|---|
| mom126_daily1 | mom126 | daily1 | 14464 | -0.0201 | 49.5 |
| mom126_week5 | mom126 | week5 | 3214 | 0.0045 | 51.8 |
| mom252_daily1 | mom252 | daily1 | 14212 | -0.0171 | 49.9 |
| mom252_week5 | mom252 | week5 | 3150 | 0.0314 | 53.1 |
| sma100_daily1 | sma100 | daily1 | 14520 | -0.015 | 48.9 |
| sma100_week5 | sma100 | week5 | 3216 | -0.0029 | 50.7 |
| sma200_daily1 | sma200 | daily1 | 14320 | -0.0196 | 48.5 |
| sma200_week5 | sma200 | week5 | 3181 | -0.0027 | 51.3 |

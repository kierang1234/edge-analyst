# E21a Daily trend, <=5-day trade — indices

Brief S21, tier 1. Timeframe 1d (end-of-day data). Markets: QQQ, SPY, DIA, IWM. 

**Status: PROMISING**. Holding period: Multi-day (up to 5 days).

Why not PASS: 95% interval includes zero; deflated Sharpe 0.002 < 0.95 after 514 trials; profit factor 1.016 < 1.2; not positive at 1.5x costs (-0.007); random-entry percentile 42.0 < 95; does not beat buy-and-hold over the same exposure (-40.92% vs 206.69%).

## Walk-forward record (out of sample, after Trading 212 costs)

- 1231 trades, 2009-01-09 to 2026-12-04, 5.73 a month
- won 53.0%, +0.005R a trade (before spread and financing +0.029R; at 1.5x costs -0.007R; perfect fill None)
- 95% day-blocked interval [-0.0648, 0.0742], profit factor 1.016, max drawdown 26.86R, 12-month Monte Carlo drawdown (95th pct, 0.5% risk) 6.5%, longest losing run 14
- deflated Sharpe (monthly R) 0.0019 over 514 trials (stricter, trials' own spread: 0.0); Bonferroni interval [-0.1331, 0.1432]; random entries {'reps': 200, 'random_mean': 0.0101, 'random_p95': 0.0541, 'pctl': 42.0}; flipped signal -0.0825R; buy-and-hold over the same exposure {'strategy_pct': -40.92, 'buy_hold_pct': 206.69, 'beats': False}
- hold: median 96.0 h, max 168.0 h, 98.4% held overnight

## By market

| | trades | won | avg R |
|---|---|---|---|
| DIA | 304 | 54.9% | +0.035 |
| IWM | 307 | 51.5% | -0.021 |
| QQQ | 310 | 52.3% | -0.007 |
| SPY | 310 | 53.2% | +0.014 |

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
| 2026 | 106 | 51.9% | -0.007 |

## By regime

| | trades | won | avg R |
|---|---|---|---|
| ? ? | 41 | 70.7% | +0.503 |
| QQQ<200d VIX<20 | 28 | 39.3% | -0.211 |
| QQQ<200d VIX>=20 | 171 | 48.0% | -0.077 |
| QQQ>200d VIX<20 | 732 | 53.6% | -0.021 |
| QQQ>200d VIX>=20 | 259 | 53.3% | +0.078 |

## By hour (ET)

| | trades | won | avg R |
|---|---|---|---|
| 19 | 430 | 49.3% | -0.030 |
| 20 | 801 | 54.9% | +0.024 |

## Filters on the record (each a counted trial)

| filter | trades | won | avg R | change | 95% interval |
|---|---|---|---|---|---|
| trend200 | 1043 | 53.0% | -0.010 | -0.015 | [-0.0812, 0.0626] |
| vix_term | 914 | 53.8% | -0.012 | -0.017 | [-0.0972, 0.0676] |
| vix_level | 1102 | 51.5% | -0.038 | -0.043 | [-0.1067, 0.0334] |
| events | 944 | 50.7% | -0.038 | -0.043 | [-0.1211, 0.044] |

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
| 2026-01-01 to 2026-12-12 | mom252_week5 | 0.0048 |

Today's pick (from all trades so far): mom252_week5.

## Parameter plateau (whole history, IN-SAMPLE: for sensitivity only, never for picking)

| variant | rule | hold | trades | avg_r | win_pct |
|---|---|---|---|---|---|
| mom126_daily1 | mom126 | daily1 | 14476 | -0.0201 | 49.5 |
| mom126_week5 | mom126 | week5 | 3218 | 0.0047 | 51.8 |
| mom252_daily1 | mom252 | daily1 | 14224 | -0.0171 | 49.9 |
| mom252_week5 | mom252 | week5 | 3153 | 0.0305 | 53.1 |
| sma100_daily1 | sma100 | daily1 | 14528 | -0.0148 | 48.9 |
| sma100_week5 | sma100 | week5 | 3217 | -0.0026 | 50.7 |
| sma200_daily1 | sma200 | daily1 | 14328 | -0.0196 | 48.5 |
| sma200_week5 | sma200 | week5 | 3185 | -0.0024 | 51.4 |

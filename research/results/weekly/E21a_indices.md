# E21a Daily trend, <=5-day trade — indices

Brief S21, tier 1. Timeframe 1d (end-of-day data). Markets: QQQ, SPY, DIA, IWM. 

**Status: PROMISING**. Holding period: Multi-day (up to 5 days).

Why not PASS: 95% interval includes zero; deflated Sharpe 0.002 < 0.95 after 444 trials; profit factor 1.019 < 1.2; not positive at 1.5x costs (-0.006); random-entry percentile 48.0 < 95; does not beat buy-and-hold over the same exposure (-36.52% vs 208.14%).

## Walk-forward record (out of sample, after Trading 212 costs)

- 1224 trades, 2009-01-09 to 2026-11-20, 5.71 a month
- won 53.0%, +0.006R a trade (before spread and financing +0.030R; at 1.5x costs -0.006R; perfect fill None)
- 95% day-blocked interval [-0.0641, 0.075], profit factor 1.019, max drawdown 26.86R, 12-month Monte Carlo drawdown (95th pct, 0.5% risk) 6.7%, longest losing run 15
- deflated Sharpe (monthly R) 0.0023 over 444 trials (stricter, trials' own spread: 0.0); Bonferroni interval [-0.1309, 0.1431]; random entries {'reps': 200, 'random_mean': 0.0096, 'random_p95': 0.0466, 'pctl': 48.0}; flipped signal -0.0829R; buy-and-hold over the same exposure {'strategy_pct': -36.52, 'buy_hold_pct': 208.14, 'beats': False}
- hold: median 96.0 h, max 168.0 h, 98.4% held overnight

## By market

| | trades | won | avg R |
|---|---|---|---|
| DIA | 302 | 55.0% | +0.037 |
| IWM | 305 | 51.5% | -0.020 |
| QQQ | 309 | 52.4% | -0.007 |
| SPY | 308 | 53.2% | +0.015 |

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
| 2026 | 99 | 52.5% | +0.005 |

## By regime

| | trades | won | avg R |
|---|---|---|---|
| ? ? | 40 | 72.5% | +0.517 |
| QQQ<200d VIX<20 | 25 | 44.0% | -0.127 |
| QQQ<200d VIX>=20 | 168 | 47.0% | -0.087 |
| QQQ>200d VIX<20 | 732 | 53.6% | -0.021 |
| QQQ>200d VIX>=20 | 259 | 53.3% | +0.078 |

## By hour (ET)

| | trades | won | avg R |
|---|---|---|---|
| 19 | 423 | 49.4% | -0.027 |
| 20 | 801 | 54.9% | +0.024 |

## Filters on the record (each a counted trial)

| filter | trades | won | avg R | change | 95% interval |
|---|---|---|---|---|---|
| trend200 | 1040 | 53.1% | -0.009 | -0.015 | [-0.0811, 0.0639] |
| vix_term | 911 | 54.0% | -0.009 | -0.015 | [-0.0916, 0.0743] |
| vix_level | 1096 | 51.5% | -0.037 | -0.043 | [-0.109, 0.0342] |
| events | 941 | 50.6% | -0.040 | -0.046 | [-0.123, 0.0424] |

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
| 2026-01-01 to 2026-11-28 | mom252_week5 | 0.0048 |

Today's pick (from all trades so far): mom252_week5.

## Parameter plateau (whole history, IN-SAMPLE: for sensitivity only, never for picking)

| variant | rule | hold | trades | avg_r | win_pct |
|---|---|---|---|---|---|
| mom126_daily1 | mom126 | daily1 | 14456 | -0.02 | 49.5 |
| mom126_week5 | mom126 | week5 | 3210 | 0.005 | 51.8 |
| mom252_daily1 | mom252 | daily1 | 14204 | -0.0172 | 49.9 |
| mom252_week5 | mom252 | week5 | 3146 | 0.031 | 53.1 |
| sma100_daily1 | sma100 | daily1 | 14508 | -0.015 | 48.9 |
| sma100_week5 | sma100 | week5 | 3212 | -0.0027 | 50.7 |
| sma200_daily1 | sma200 | daily1 | 14308 | -0.0196 | 48.5 |
| sma200_week5 | sma200 | week5 | 3177 | -0.0021 | 51.4 |

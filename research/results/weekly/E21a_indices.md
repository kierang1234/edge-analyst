# E21a Daily trend, <=5-day trade — indices

Brief S21, tier 1. Timeframe 1d (end-of-day data). Markets: QQQ, SPY, DIA, IWM. 

**Status: PROMISING**. Holding period: Multi-day (up to 5 days).

Why not PASS: 95% interval includes zero; deflated Sharpe 0.002 < 0.95 after 514 trials; profit factor 1.018 < 1.2; not positive at 1.5x costs (-0.0063); random-entry percentile 48.5 < 95; does not beat buy-and-hold over the same exposure (-35.49% vs 209.68%).

## Walk-forward record (out of sample, after Trading 212 costs)

- 1232 trades, 2009-01-09 to 2026-12-11, 5.73 a month
- won 53.0%, +0.006R a trade (before spread and financing +0.030R; at 1.5x costs -0.006R; perfect fill None)
- 95% day-blocked interval [-0.0623, 0.0748], profit factor 1.018, max drawdown 26.86R, 12-month Monte Carlo drawdown (95th pct, 0.5% risk) 6.7%, longest losing run 15
- deflated Sharpe (monthly R) 0.002 over 514 trials (stricter, trials' own spread: 0.0); Bonferroni interval [-0.1305, 0.1421]; random entries {'reps': 200, 'random_mean': 0.0079, 'random_p95': 0.0531, 'pctl': 48.5}; flipped signal -0.083R; buy-and-hold over the same exposure {'strategy_pct': -35.49, 'buy_hold_pct': 209.68, 'beats': False}
- hold: median 96.0 h, max 168.0 h, 98.4% held overnight

## By market

| | trades | won | avg R |
|---|---|---|---|
| DIA | 304 | 54.9% | +0.035 |
| IWM | 307 | 51.5% | -0.021 |
| QQQ | 311 | 52.4% | -0.004 |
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
| 2026 | 107 | 52.3% | +0.002 |

## By regime

| | trades | won | avg R |
|---|---|---|---|
| ? ? | 41 | 70.7% | +0.503 |
| QQQ<200d VIX<20 | 28 | 39.3% | -0.211 |
| QQQ<200d VIX>=20 | 172 | 48.3% | -0.071 |
| QQQ>200d VIX<20 | 732 | 53.6% | -0.021 |
| QQQ>200d VIX>=20 | 259 | 53.3% | +0.078 |

## By hour (ET)

| | trades | won | avg R |
|---|---|---|---|
| 19 | 431 | 49.4% | -0.028 |
| 20 | 801 | 54.9% | +0.024 |

## Filters on the record (each a counted trial)

| filter | trades | won | avg R | change | 95% interval |
|---|---|---|---|---|---|
| trend200 | 1043 | 53.0% | -0.010 | -0.016 | [-0.0812, 0.0626] |
| vix_term | 915 | 53.9% | -0.011 | -0.017 | [-0.0956, 0.0706] |
| vix_level | 1103 | 51.5% | -0.037 | -0.043 | [-0.1072, 0.0352] |
| events | 945 | 50.8% | -0.037 | -0.043 | [-0.1171, 0.0415] |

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
| 2026-01-01 to 2026-12-25 | mom252_week5 | 0.0048 |

Today's pick (from all trades so far): mom252_week5.

## Parameter plateau (whole history, IN-SAMPLE: for sensitivity only, never for picking)

| variant | rule | hold | trades | avg_r | win_pct |
|---|---|---|---|---|---|
| mom126_daily1 | mom126 | daily1 | 14492 | -0.0201 | 49.4 |
| mom126_week5 | mom126 | week5 | 3218 | 0.0047 | 51.8 |
| mom252_daily1 | mom252 | daily1 | 14240 | -0.017 | 50.0 |
| mom252_week5 | mom252 | week5 | 3154 | 0.0308 | 53.1 |
| sma100_daily1 | sma100 | daily1 | 14548 | -0.0149 | 48.9 |
| sma100_week5 | sma100 | week5 | 3220 | -0.0033 | 50.7 |
| sma200_daily1 | sma200 | daily1 | 14348 | -0.0196 | 48.5 |
| sma200_week5 | sma200 | week5 | 3185 | -0.0024 | 51.4 |

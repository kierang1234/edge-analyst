# E24 Turn of the month — indices

Brief S24, tier 1. Timeframe 1d (end-of-day data). Markets: QQQ, SPY, DIA, IWM. 

**Status: PROMISING**. Holding period: Multi-day (up to 5 days).

Why not PASS: 95% interval includes zero; deflated Sharpe 0.009 < 0.95 after 444 trials; profit factor 1.106 < 1.2; random-entry percentile 62.0 < 95; does not beat buy-and-hold over the same exposure (68.88% vs 148.89%).

## Walk-forward record (out of sample, after Trading 212 costs)

- 856 trades, 2008-01-29 to 2026-10-28, 3.81 a month
- won 57.5%, +0.022R a trade (before spread and financing +0.043R; at 1.5x costs +0.012R; perfect fill None)
- 95% day-blocked interval [-0.0469, 0.0883], profit factor 1.106, max drawdown 15.73R, 12-month Monte Carlo drawdown (95th pct, 0.5% risk) 3.6%, longest losing run 16
- deflated Sharpe (monthly R) 0.0089 over 444 trials (stricter, trials' own spread: 0.0); Bonferroni interval [-0.111, 0.1554]; random entries {'reps': 200, 'random_mean': 0.0172, 'random_p95': 0.0575, 'pctl': 62.0}; flipped signal -0.0831R; buy-and-hold over the same exposure {'strategy_pct': 68.88, 'buy_hold_pct': 148.89, 'beats': False}
- hold: median 144.0 h, max 240.0 h, 100.0% held overnight

## By market

| | trades | won | avg R |
|---|---|---|---|
| DIA | 214 | 57.9% | +0.037 |
| IWM | 214 | 53.7% | -0.015 |
| QQQ | 214 | 59.3% | +0.035 |
| SPY | 214 | 58.9% | +0.031 |

## By year

| | trades | won | avg R |
|---|---|---|---|
| 2008 | 48 | 52.1% | -0.069 |
| 2009 | 48 | 56.2% | -0.066 |
| 2011 | 48 | 47.9% | -0.022 |
| 2012 | 48 | 62.5% | +0.249 |
| 2013 | 48 | 54.2% | +0.033 |
| 2014 | 48 | 66.7% | +0.000 |
| 2015 | 48 | 37.5% | -0.093 |
| 2016 | 48 | 54.2% | -0.043 |
| 2017 | 48 | 64.6% | +0.168 |
| 2018 | 48 | 54.2% | -0.008 |
| 2019 | 48 | 64.6% | +0.031 |
| 2020 | 48 | 66.7% | +0.215 |
| 2021 | 48 | 45.8% | -0.084 |
| 2022 | 48 | 64.6% | +0.044 |
| 2023 | 48 | 58.3% | +0.083 |
| 2024 | 48 | 56.2% | -0.106 |
| 2025 | 48 | 62.5% | -0.078 |
| 2026 | 40 | 67.5% | +0.170 |

## By regime

| | trades | won | avg R |
|---|---|---|---|
| ? ? | 116 | 59.5% | -0.070 |
| QQQ<200d VIX<20 | 20 | 60.0% | +0.443 |
| QQQ<200d VIX>=20 | 128 | 56.2% | +0.003 |
| QQQ>200d VIX<20 | 468 | 53.8% | -0.004 |
| QQQ>200d VIX>=20 | 124 | 70.2% | +0.159 |

## By hour (ET)

| | trades | won | avg R |
|---|---|---|---|
| 19 | 280 | 58.6% | +0.004 |
| 20 | 576 | 56.9% | +0.031 |

## Filters on the record (each a counted trial)

| filter | trades | won | avg R | change | 95% interval |
|---|---|---|---|---|---|
| trend200 | 570 | 57.7% | +0.044 | +0.022 | [-0.0375, 0.1258] |
| vix_term | 672 | 57.6% | +0.045 | +0.022 | [-0.0291, 0.1179] |
| vix_level | 620 | 56.5% | +0.034 | +0.011 | [-0.0446, 0.11] |
| events | 439 | 50.6% | -0.047 | -0.069 | [-0.14, 0.0449] |

## Walk-forward picks

| fold | variant | train lower bound |
|---|---|---|
| 2008-01-01 to 2009-01-01 | second_last_day3 | 0.0232 |
| 2009-01-01 to 2010-01-01 | second_last_day1 | 0.0055 |
| 2010-01-01 to 2011-01-01 | sits out | None |
| 2011-01-01 to 2012-01-01 | second_last_day3 | 0.0075 |
| 2012-01-01 to 2013-01-01 | second_last_day3 | 0.0046 |
| 2013-01-01 to 2014-01-01 | second_last_day3 | 0.0147 |
| 2014-01-01 to 2015-01-01 | second_last_day3 | 0.0227 |
| 2015-01-01 to 2016-01-01 | second_last_day3 | 0.0235 |
| 2016-01-01 to 2017-01-01 | second_last_day3 | 0.0162 |
| 2017-01-01 to 2018-01-01 | second_last_day3 | 0.0065 |
| 2018-01-01 to 2019-01-01 | second_last_day3 | 0.0121 |
| 2019-01-01 to 2020-01-01 | second_last_day3 | 0.0122 |
| 2020-01-01 to 2021-01-01 | second_last_day3 | 0.0121 |
| 2021-01-01 to 2022-01-01 | second_last_day3 | 0.0196 |
| 2022-01-01 to 2023-01-01 | second_last_day3 | 0.0168 |
| 2023-01-01 to 2024-01-01 | second_last_day3 | 0.016 |
| 2024-01-01 to 2025-01-01 | second_last_day3 | 0.0205 |
| 2025-01-01 to 2026-01-01 | second_last_day3 | 0.0119 |
| 2026-01-01 to 2026-11-05 | second_last_day3 | 0.0077 |

Today's pick (from all trades so far): second_last_day3.

## Parameter plateau (whole history, IN-SAMPLE: for sensitivity only, never for picking)

| variant | entry | exit | trades | avg_r | win_pct |
|---|---|---|---|---|---|
| last_day1 | last | day1 | 1399 | 0.0086 | 53.1 |
| last_day3 | last | day3 | 1399 | 0.0326 | 55.2 |
| last_same_day | last | same_day | 1399 | -0.0436 | 41.5 |
| second_last_day1 | second_last | day1 | 1399 | 0.0186 | 54.1 |
| second_last_day3 | second_last | day3 | 1399 | 0.0412 | 57.8 |
| second_last_same_day | second_last | same_day | 1399 | -0.0045 | 52.1 |

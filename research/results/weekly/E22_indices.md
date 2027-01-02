# E22 Weekly trend, daily pullback — indices

Brief S22, tier 1. Timeframe 1d (end-of-day data). Markets: QQQ, SPY, DIA, IWM. 

**Status: PROMISING**. Holding period: Multi-day (up to 5 days).

Why not PASS: 95% interval includes zero; deflated Sharpe 0.119 < 0.95 after 514 trials.

## Walk-forward record (out of sample, after Trading 212 costs)

- 563 trades, 2008-01-02 to 2026-12-23, 2.47 a month
- won 56.0%, +0.088R a trade (before spread and financing +0.119R; at 1.5x costs +0.073R; perfect fill None)
- 95% day-blocked interval [-0.0094, 0.1847], profit factor 1.299, max drawdown 23.11R, 12-month Monte Carlo drawdown (95th pct, 0.5% risk) 3.8%, longest losing run 11
- deflated Sharpe (monthly R) 0.1187 over 514 trials (stricter, trials' own spread: 0.0); Bonferroni interval [-0.1047, 0.2812]; random entries {'reps': 200, 'random_mean': 0.0066, 'random_p95': 0.0669, 'pctl': 100.0}; flipped signal -0.2011R; buy-and-hold over the same exposure {'strategy_pct': 138.72, 'buy_hold_pct': 93.28, 'beats': True}
- hold: median 144.0 h, max 168.0 h, 98.0% held overnight

## By market

| | trades | won | avg R |
|---|---|---|---|
| DIA | 145 | 53.1% | +0.058 |
| IWM | 135 | 57.0% | +0.123 |
| QQQ | 142 | 57.7% | +0.092 |
| SPY | 141 | 56.0% | +0.083 |

## By year

| | trades | won | avg R |
|---|---|---|---|
| 2008 | 6 | 66.7% | +0.268 |
| 2009 | 37 | 56.8% | +0.092 |
| 2010 | 22 | 50.0% | -0.066 |
| 2011 | 37 | 54.1% | +0.046 |
| 2012 | 23 | 69.6% | +0.454 |
| 2013 | 30 | 60.0% | +0.245 |
| 2014 | 30 | 50.0% | +0.081 |
| 2015 | 36 | 52.8% | -0.127 |
| 2016 | 24 | 50.0% | +0.141 |
| 2017 | 32 | 68.8% | +0.395 |
| 2018 | 27 | 44.4% | -0.062 |
| 2019 | 28 | 32.1% | -0.244 |
| 2020 | 33 | 51.5% | -0.220 |
| 2021 | 38 | 50.0% | +0.061 |
| 2022 | 30 | 53.3% | +0.056 |
| 2023 | 27 | 63.0% | +0.067 |
| 2024 | 42 | 71.4% | +0.437 |
| 2025 | 28 | 64.3% | +0.096 |
| 2026 | 33 | 57.6% | +0.050 |

## By regime

| | trades | won | avg R |
|---|---|---|---|
| ? ? | 109 | 57.8% | +0.122 |
| QQQ<200d VIX<20 | 6 | 66.7% | +0.430 |
| QQQ<200d VIX>=20 | 76 | 43.4% | -0.029 |
| QQQ>200d VIX<20 | 310 | 56.5% | +0.072 |
| QQQ>200d VIX>=20 | 62 | 64.5% | +0.218 |

## By hour (ET)

| | trades | won | avg R |
|---|---|---|---|
| 19 | 181 | 55.8% | +0.086 |
| 20 | 382 | 56.0% | +0.089 |

## Filters on the record (each a counted trial)

| filter | trades | won | avg R | change | 95% interval |
|---|---|---|---|---|---|
| trend200 | 448 | 55.6% | +0.079 | -0.009 | [-0.0284, 0.1889] |
| vix_term | 374 | 58.0% | +0.100 | +0.012 | [-0.0176, 0.2148] |
| vix_level | 453 | 55.2% | +0.074 | -0.014 | [-0.0251, 0.1756] |
| events | 405 | 54.3% | +0.067 | -0.021 | [-0.0476, 0.1835] |

## Walk-forward picks

| fold | variant | train lower bound |
|---|---|---|
| 2008-01-01 to 2009-01-01 | rsi3_r2_long | 0.031 |
| 2009-01-01 to 2010-01-01 | rsi3_r2_both | 0.0505 |
| 2010-01-01 to 2011-01-01 | rsi3_r2_both | 0.0463 |
| 2011-01-01 to 2012-01-01 | rsi3_r2_both | 0.0411 |
| 2012-01-01 to 2013-01-01 | rsi3_r2_both | 0.039 |
| 2013-01-01 to 2014-01-01 | rsi3_r2_both | 0.0548 |
| 2014-01-01 to 2015-01-01 | rsi3_r2_both | 0.0679 |
| 2015-01-01 to 2016-01-01 | rsi3_r2_both | 0.0628 |
| 2016-01-01 to 2017-01-01 | rsi3_r2_both | 0.0488 |
| 2017-01-01 to 2018-01-01 | rsi3_r2_both | 0.0495 |
| 2018-01-01 to 2019-01-01 | rsi3_r2_long | 0.068 |
| 2019-01-01 to 2020-01-01 | rsi3_r2_both | 0.066 |
| 2020-01-01 to 2021-01-01 | rsi3_r2_both | 0.0512 |
| 2021-01-01 to 2022-01-01 | rsi3_r2_both | 0.0361 |
| 2022-01-01 to 2023-01-01 | rsi3_r2_both | 0.0344 |
| 2023-01-01 to 2024-01-01 | rsi3_r2_both | 0.0342 |
| 2024-01-01 to 2025-01-01 | rsi3_r2_both | 0.035 |
| 2025-01-01 to 2026-01-01 | rsi3_r2_both | 0.0502 |
| 2026-01-01 to 2027-01-01 | rsi3_r2_both | 0.0504 |
| 2027-01-01 to 2027-01-01 | rsi3_extreme5_long | 0.0554 |

Today's pick (from all trades so far): rsi3_extreme5_long.

## Parameter plateau (whole history, IN-SAMPLE: for sensitivity only, never for picking)

| variant | trigger | exit | dirs | trades | avg_r | win_pct |
|---|---|---|---|---|---|---|
| down3_extreme5_both | down3 | extreme5 | both | 947 | 0.0306 | 53.2 |
| down3_extreme5_long | down3 | extreme5 | long | 704 | 0.0324 | 55.3 |
| down3_r2_both | down3 | r2 | both | 943 | 0.0296 | 51.7 |
| down3_r2_long | down3 | r2 | long | 700 | 0.0316 | 53.9 |
| down3_same_day_both | down3 | same_day | both | 1125 | -0.0081 | 50.7 |
| down3_same_day_long | down3 | same_day | long | 822 | -0.0055 | 53.0 |
| ema20_extreme5_both | ema20 | extreme5 | both | 1355 | 0.0441 | 54.5 |
| ema20_extreme5_long | ema20 | extreme5 | long | 1000 | 0.0567 | 56.2 |
| ema20_r2_both | ema20 | r2 | both | 1344 | 0.0463 | 53.4 |
| ema20_r2_long | ema20 | r2 | long | 992 | 0.0569 | 55.0 |
| ema20_same_day_both | ema20 | same_day | both | 2339 | -0.0143 | 49.6 |
| ema20_same_day_long | ema20 | same_day | long | 1676 | -0.0128 | 52.0 |
| rsi3_extreme5_both | rsi3 | extreme5 | both | 874 | 0.106 | 57.0 |
| rsi3_extreme5_long | rsi3 | extreme5 | long | 660 | 0.1211 | 59.1 |
| rsi3_r2_both | rsi3 | r2 | both | 874 | 0.1076 | 56.3 |
| rsi3_r2_long | rsi3 | r2 | long | 660 | 0.1207 | 58.5 |
| rsi3_same_day_both | rsi3 | same_day | both | 1098 | -0.0048 | 51.1 |
| rsi3_same_day_long | rsi3 | same_day | long | 801 | 0.0069 | 54.7 |

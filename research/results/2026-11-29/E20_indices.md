# E20 Index dip-buy in an uptrend — indices

Brief S20, tier 1. Timeframe 1d (end-of-day data). Markets: QQQ, SPY, DIA, IWM. 

**Status: PROMISING**. Holding period: Multi-day (up to 5 days).

Why not PASS: deflated Sharpe 0.205 < 0.95 after 444 trials.

## Walk-forward record (out of sample, after Trading 212 costs)

- 548 trades, 2008-01-02 to 2026-11-17, 2.42 a month
- won 66.8%, +0.068R a trade (before spread and financing +0.088R; at 1.5x costs +0.058R; perfect fill None)
- 95% day-blocked interval [0.0068, 0.1275], profit factor 1.377, max drawdown 7.71R, 12-month Monte Carlo drawdown (95th pct, 0.5% risk) 2.4%, longest losing run 7
- deflated Sharpe (monthly R) 0.2055 over 444 trials (stricter, trials' own spread: 0.0); Bonferroni interval [-0.0511, 0.1867]; random entries {'reps': 200, 'random_mean': 0.0109, 'random_p95': 0.0637, 'pctl': 96.0}; flipped signal -0.1334R; buy-and-hold over the same exposure {'strategy_pct': 122.02, 'buy_hold_pct': 72.78, 'beats': True}
- hold: median 96.0 h, max 192.0 h, 99.1% held overnight

## By market

| | trades | won | avg R |
|---|---|---|---|
| DIA | 145 | 69.7% | +0.085 |
| IWM | 125 | 66.4% | +0.073 |
| QQQ | 141 | 63.8% | +0.037 |
| SPY | 137 | 67.2% | +0.077 |

## By year

| | trades | won | avg R |
|---|---|---|---|
| 2008 | 2 | 50.0% | -0.319 |
| 2009 | 14 | 71.4% | +0.078 |
| 2010 | 15 | 66.7% | +0.068 |
| 2011 | 22 | 45.5% | -0.189 |
| 2012 | 51 | 70.6% | +0.168 |
| 2013 | 30 | 66.7% | +0.136 |
| 2014 | 44 | 54.5% | -0.016 |
| 2015 | 42 | 71.4% | +0.092 |
| 2016 | 27 | 70.4% | +0.008 |
| 2017 | 37 | 73.0% | +0.265 |
| 2018 | 22 | 68.2% | -0.030 |
| 2019 | 13 | 53.8% | +0.034 |
| 2020 | 17 | 64.7% | -0.098 |
| 2021 | 29 | 75.9% | +0.128 |
| 2022 | 8 | 62.5% | -0.259 |
| 2023 | 38 | 52.6% | -0.067 |
| 2024 | 54 | 74.1% | +0.207 |
| 2025 | 36 | 77.8% | +0.129 |
| 2026 | 47 | 66.0% | +0.022 |

## By regime

| | trades | won | avg R |
|---|---|---|---|
| ? ? | 114 | 65.8% | +0.083 |
| QQQ<200d VIX<20 | 6 | 83.3% | +0.396 |
| QQQ<200d VIX>=20 | 1 | 100.0% | +0.175 |
| QQQ>200d VIX<20 | 373 | 65.4% | +0.040 |
| QQQ>200d VIX>=20 | 54 | 75.9% | +0.193 |

## By hour (ET)

| | trades | won | avg R |
|---|---|---|---|
| 19 | 173 | 67.1% | +0.033 |
| 20 | 375 | 66.7% | +0.084 |

## Filters on the record (each a counted trial)

| filter | trades | won | avg R | change | 95% interval |
|---|---|---|---|---|---|
| trend200 | 434 | 67.1% | +0.064 | -0.004 | [-0.0023, 0.1296] |
| vix_term | 425 | 66.8% | +0.058 | -0.010 | [-0.0052, 0.1252] |
| vix_level | 422 | 67.1% | +0.066 | -0.002 | [-0.0027, 0.1343] |
| events | 421 | 66.3% | +0.067 | -0.001 | [0.0009, 0.1332] |

## Walk-forward picks

| fold | variant | train lower bound |
|---|---|---|
| 2008-01-01 to 2009-01-01 | rsi2_5_2.5_pdh | 0.0264 |
| 2009-01-01 to 2010-01-01 | rsi2_5_2.5_pdh | 0.0198 |
| 2010-01-01 to 2011-01-01 | rsi2_5_2.5_sma5 | 0.0329 |
| 2011-01-01 to 2012-01-01 | rsi2_5_2.5_sma5 | 0.033 |
| 2012-01-01 to 2013-01-01 | rsi2_10_3.5_sma5 | 0.0136 |
| 2013-01-01 to 2014-01-01 | rsi2_10_3.5_sma5 | 0.0236 |
| 2014-01-01 to 2015-01-01 | rsi2_10_2.5_sma5 | 0.0381 |
| 2015-01-01 to 2016-01-01 | rsi2_10_2.5_sma5 | 0.0371 |
| 2016-01-01 to 2017-01-01 | rsi2_10_3.5_sma5 | 0.0328 |
| 2017-01-01 to 2018-01-01 | rsi2_10_2.5_sma5 | 0.0327 |
| 2018-01-01 to 2019-01-01 | rsi2_5_2.5_pdh | 0.0514 |
| 2019-01-01 to 2020-01-01 | rsi2_5_2.5_pdh | 0.0431 |
| 2020-01-01 to 2021-01-01 | rsi2_5_2.5_pdh | 0.0412 |
| 2021-01-01 to 2022-01-01 | rsi2_5_2.5_pdh | 0.032 |
| 2022-01-01 to 2023-01-01 | rsi2_10_2.5_pdh | 0.0404 |
| 2023-01-01 to 2024-01-01 | rsi2_10_2.5_pdh | 0.037 |
| 2024-01-01 to 2025-01-01 | rsi2_10_2.5_pdh | 0.0315 |
| 2025-01-01 to 2026-01-01 | rsi2_10_2.5_pdh | 0.0392 |
| 2026-01-01 to 2026-11-25 | rsi2_10_2.5_sma5 | 0.0435 |

Today's pick (from all trades so far): rsi2_10_2.5_pdh.

## Parameter plateau (whole history, IN-SAMPLE: for sensitivity only, never for picking)

| variant | trigger | stop_atr | exit | trades | avg_r | win_pct |
|---|---|---|---|---|---|---|
| down3_2.5_pdh | down3 | 2.5 | pdh | 958 | 0.0497 | 65.3 |
| down3_2.5_same_day | down3 | 2.5 | same_day | 1120 | -0.0098 | 51.3 |
| down3_2.5_sma5 | down3 | 2.5 | sma5 | 956 | 0.0451 | 64.7 |
| down3_3.5_pdh | down3 | 3.5 | pdh | 946 | 0.0361 | 65.4 |
| down3_3.5_same_day | down3 | 3.5 | same_day | 1120 | -0.0076 | 51.3 |
| down3_3.5_sma5 | down3 | 3.5 | sma5 | 944 | 0.035 | 64.8 |
| rsi2_10_2.5_pdh | rsi2_10 | 2.5 | pdh | 954 | 0.0805 | 66.0 |
| rsi2_10_2.5_same_day | rsi2_10 | 2.5 | same_day | 1181 | -0.0074 | 51.1 |
| rsi2_10_2.5_sma5 | rsi2_10 | 2.5 | sma5 | 952 | 0.0789 | 66.9 |
| rsi2_10_3.5_pdh | rsi2_10 | 3.5 | pdh | 935 | 0.0585 | 66.2 |
| rsi2_10_3.5_same_day | rsi2_10 | 3.5 | same_day | 1181 | -0.0055 | 51.1 |
| rsi2_10_3.5_sma5 | rsi2_10 | 3.5 | sma5 | 933 | 0.0584 | 67.2 |
| rsi2_5_2.5_pdh | rsi2_5 | 2.5 | pdh | 479 | 0.0923 | 66.6 |
| rsi2_5_2.5_same_day | rsi2_5 | 2.5 | same_day | 555 | 0.0038 | 51.5 |
| rsi2_5_2.5_sma5 | rsi2_5 | 2.5 | sma5 | 478 | 0.0938 | 65.9 |
| rsi2_5_3.5_pdh | rsi2_5 | 3.5 | pdh | 474 | 0.0628 | 66.7 |
| rsi2_5_3.5_same_day | rsi2_5 | 3.5 | same_day | 555 | 0.0006 | 51.5 |
| rsi2_5_3.5_sma5 | rsi2_5 | 3.5 | sma5 | 473 | 0.0668 | 66.0 |

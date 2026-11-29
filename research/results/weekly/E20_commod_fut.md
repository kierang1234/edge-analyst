# E20 Index dip-buy in an uptrend — commod_fut

Brief S20, tier 1. Timeframe 1d (end-of-day data). Markets: GC=F, CL=F. 

**Status: FAIL**. Holding period: Intraday.

Why not PASS: loses after costs (+0.000R a trade); 93 trades (< 100); 95% interval includes zero; deflated Sharpe 0.001 < 0.95 after 444 trials; profit factor 1.0 < 1.2; not positive at 1.5x costs (-0.0054); random-entry percentile 61.5 < 95; does not beat buy-and-hold over the same exposure (-3.12% vs 3.05%).

## Walk-forward record (out of sample, after Trading 212 costs)

- 93 trades, 2010-01-12 to 2026-11-04, 0.46 a month
- won 45.2%, +0.000R a trade (before spread and financing +0.011R; at 1.5x costs -0.005R; perfect fill None)
- 95% day-blocked interval [-0.0526, 0.0497], profit factor 1.0, max drawdown 1.59R, 12-month Monte Carlo drawdown (95th pct, 0.5% risk) 0.6%, longest losing run 5
- deflated Sharpe (monthly R) 0.0013 over 444 trials (stricter, trials' own spread: 0.0); Bonferroni interval [-0.1007, 0.1008]; random entries {'reps': 200, 'random_mean': -0.0065, 'random_p95': 0.0393, 'pctl': 61.5}; flipped signal -0.0554R; buy-and-hold over the same exposure {'strategy_pct': -3.12, 'buy_hold_pct': 3.05, 'beats': False}
- hold: median 0.0 h, max 0.0 h, 0.0% held overnight

## By market

| | trades | won | avg R |
|---|---|---|---|
| CL=F | 39 | 43.6% | -0.038 |
| GC=F | 54 | 46.3% | +0.028 |

## By year

| | trades | won | avg R |
|---|---|---|---|
| 2010 | 23 | 34.8% | -0.004 |
| 2011 | 28 | 53.6% | +0.008 |
| 2024 | 19 | 47.4% | -0.006 |
| 2025 | 7 | 28.6% | -0.036 |
| 2026 | 16 | 50.0% | +0.014 |

## By regime

| | trades | won | avg R |
|---|---|---|---|
| ? ? | 20 | 35.0% | -0.049 |
| QQQ<200d VIX>=20 | 6 | 66.7% | +0.040 |
| QQQ>200d VIX<20 | 48 | 47.9% | +0.014 |
| QQQ>200d VIX>=20 | 19 | 42.1% | +0.004 |

## By hour (ET)

| | trades | won | avg R |
|---|---|---|---|
| 19 | 41 | 43.9% | +0.004 |
| 20 | 52 | 46.2% | -0.003 |

## Filters on the record (each a counted trial)

| filter | trades | won | avg R | change | 95% interval |
|---|---|---|---|---|---|
| trend200 | 71 | 47.9% | +0.010 | +0.010 | [-0.0527, 0.0704] |
| vix_term | 68 | 50.0% | +0.019 | +0.019 | [-0.0479, 0.0774] |
| vix_level | 64 | 46.9% | +0.009 | +0.009 | [-0.056, 0.0754] |
| events | 86 | 41.9% | -0.014 | -0.014 | [-0.0727, 0.0409] |

## Walk-forward picks

| fold | variant | train lower bound |
|---|---|---|
| 2008-01-01 to 2009-01-01 | sits out | None |
| 2009-01-01 to 2010-01-01 | sits out | None |
| 2010-01-01 to 2011-01-01 | rsi2_10_2.5_same_day | 0.0039 |
| 2011-01-01 to 2012-01-01 | rsi2_10_2.5_same_day | 0.0004 |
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
| 2024-01-01 to 2025-01-01 | down3_2.5_same_day | 0.0048 |
| 2025-01-01 to 2026-01-01 | down3_2.5_same_day | 0.0038 |
| 2026-01-01 to 2026-11-12 | down3_2.5_same_day | 0.0031 |

Today's pick (from all trades so far): down3_2.5_same_day.

## Parameter plateau (whole history, IN-SAMPLE: for sensitivity only, never for picking)

| variant | trigger | stop_atr | exit | trades | avg_r | win_pct |
|---|---|---|---|---|---|---|
| down3_2.5_pdh | down3 | 2.5 | pdh | 334 | -0.0038 | 60.8 |
| down3_2.5_same_day | down3 | 2.5 | same_day | 408 | 0.0294 | 53.9 |
| down3_2.5_sma5 | down3 | 2.5 | sma5 | 333 | -0.004 | 61.0 |
| down3_3.5_pdh | down3 | 3.5 | pdh | 332 | -0.0106 | 61.1 |
| down3_3.5_same_day | down3 | 3.5 | same_day | 408 | 0.0196 | 53.9 |
| down3_3.5_sma5 | down3 | 3.5 | sma5 | 331 | -0.0128 | 61.3 |
| rsi2_10_2.5_pdh | rsi2_10 | 2.5 | pdh | 317 | 0.0003 | 59.3 |
| rsi2_10_2.5_same_day | rsi2_10 | 2.5 | same_day | 430 | 0.0146 | 51.4 |
| rsi2_10_2.5_sma5 | rsi2_10 | 2.5 | sma5 | 316 | 0.0172 | 59.5 |
| rsi2_10_3.5_pdh | rsi2_10 | 3.5 | pdh | 313 | -0.003 | 59.1 |
| rsi2_10_3.5_same_day | rsi2_10 | 3.5 | same_day | 430 | 0.01 | 51.4 |
| rsi2_10_3.5_sma5 | rsi2_10 | 3.5 | sma5 | 312 | 0.0041 | 59.3 |
| rsi2_5_2.5_pdh | rsi2_5 | 2.5 | pdh | 151 | 0.0218 | 60.9 |
| rsi2_5_2.5_same_day | rsi2_5 | 2.5 | same_day | 186 | 0.0179 | 48.4 |
| rsi2_5_2.5_sma5 | rsi2_5 | 2.5 | sma5 | 151 | 0.0154 | 60.3 |
| rsi2_5_3.5_pdh | rsi2_5 | 3.5 | pdh | 150 | 0.0154 | 61.3 |
| rsi2_5_3.5_same_day | rsi2_5 | 3.5 | same_day | 186 | 0.0128 | 48.4 |
| rsi2_5_3.5_sma5 | rsi2_5 | 3.5 | sma5 | 150 | 0.01 | 60.7 |

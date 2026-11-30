# N5 VIX spike dip — indices

Brief new, tier 2. Timeframe 1d (end-of-day data). Markets: QQQ, SPY, DIA, IWM. 

**Status: FAIL**. Holding period: Multi-day (up to 5 days).

Why not PASS: loses after costs (-0.281R a trade); 52 trades (< 100); 95% interval includes zero; deflated Sharpe 0.0 < 0.95 after 514 trials; profit factor 0.304 < 1.2; not positive at 1.5x costs (-0.2891); random-entry percentile 0.0 < 95; flipped signal does as well (-0.107R); does not beat buy-and-hold over the same exposure (-78.29% vs 8.59%).

## Walk-forward record (out of sample, after Trading 212 costs)

- 52 trades, 2008-06-06 to 2018-10-18, 0.42 a month
- won 32.7%, -0.281R a trade (before spread and financing -0.265R; at 1.5x costs -0.289R; perfect fill None)
- 95% day-blocked interval [-0.5346, -0.0091], profit factor 0.304, max drawdown 16.01R, 12-month Monte Carlo drawdown (95th pct, 0.5% risk) 1.7%, longest losing run 15
- deflated Sharpe (monthly R) 0.0 over 514 trials (stricter, trials' own spread: 0.0); Bonferroni interval [-0.8035, 0.2413]; random entries {'reps': 200, 'random_mean': 0.0226, 'random_p95': 0.1664, 'pctl': 0.0}; flipped signal -0.1066R; buy-and-hold over the same exposure {'strategy_pct': -78.29, 'buy_hold_pct': 8.59, 'beats': False}
- hold: median 144.0 h, max 168.0 h, 92.3% held overnight

## By market

| | trades | won | avg R |
|---|---|---|---|
| DIA | 13 | 38.5% | -0.186 |
| IWM | 12 | 25.0% | -0.418 |
| QQQ | 14 | 28.6% | -0.294 |
| SPY | 13 | 38.5% | -0.235 |

## By year

| | trades | won | avg R |
|---|---|---|---|
| 2008 | 2 | 0.0% | -0.654 |
| 2009 | 4 | 100.0% | +0.542 |
| 2010 | 21 | 9.5% | -0.562 |
| 2018 | 25 | 44.0% | -0.147 |

## By regime

| | trades | won | avg R |
|---|---|---|---|
| ? ? | 16 | 37.5% | -0.336 |
| QQQ<200d VIX>=20 | 1 | 0.0% | -1.022 |
| QQQ>200d VIX<20 | 20 | 20.0% | -0.305 |
| QQQ>200d VIX>=20 | 15 | 46.7% | -0.142 |

## By hour (ET)

| | trades | won | avg R |
|---|---|---|---|
| 19 | 15 | 33.3% | -0.372 |
| 20 | 37 | 32.4% | -0.244 |

## Filters on the record (each a counted trial)

| filter | trades | won | avg R | change | 95% interval |
|---|---|---|---|---|---|
| trend200 | 35 | 31.4% | -0.235 | +0.046 | [-0.5319, 0.0678] |
| vix_term | 27 | 18.5% | -0.358 | -0.077 | [-0.6509, -0.0688] |
| vix_level | 29 | 17.2% | -0.375 | -0.094 | [-0.6494, -0.089] |
| events | 44 | 29.5% | -0.286 | -0.005 | [-0.5174, -0.0417] |

## Walk-forward picks

| fold | variant | train lower bound |
|---|---|---|
| 2008-01-01 to 2009-01-01 | h5 | 0.0757 |
| 2009-01-01 to 2010-01-01 | h5 | 0.0476 |
| 2010-01-01 to 2011-01-01 | h5 | 0.0741 |
| 2011-01-01 to 2012-01-01 | sits out | None |
| 2012-01-01 to 2013-01-01 | sits out | None |
| 2013-01-01 to 2014-01-01 | sits out | None |
| 2014-01-01 to 2015-01-01 | sits out | None |
| 2015-01-01 to 2016-01-01 | sits out | None |
| 2016-01-01 to 2017-01-01 | sits out | None |
| 2017-01-01 to 2018-01-01 | sits out | None |
| 2018-01-01 to 2019-01-01 | h5 | 0.0153 |
| 2019-01-01 to 2020-01-01 | sits out | None |
| 2020-01-01 to 2021-01-01 | sits out | None |
| 2021-01-01 to 2022-01-01 | sits out | None |
| 2022-01-01 to 2023-01-01 | sits out | None |
| 2023-01-01 to 2024-01-01 | sits out | None |
| 2024-01-01 to 2025-01-01 | sits out | None |
| 2025-01-01 to 2026-01-01 | sits out | None |
| 2026-01-01 to 2026-11-25 | sits out | None |

Today's pick (from all trades so far): sits out.

## Parameter plateau (whole history, IN-SAMPLE: for sensitivity only, never for picking)

| variant | hold | trades | avg_r | win_pct |
|---|---|---|---|---|
| h3 | 3 | 393 | 0.0102 | 55.7 |
| h5 | 5 | 350 | 0.0529 | 58.0 |

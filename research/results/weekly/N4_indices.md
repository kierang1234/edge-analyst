# N4 Halloween (Nov-Apr) — indices

Brief new, tier 2. Timeframe 1d (end-of-day data). Markets: QQQ, SPY, DIA, IWM. 

**Status: PROMISING**. Holding period: Long hold (expected 123 days, max 130 days).

Why not PASS: 60 trades (< 100); 95% interval includes zero; deflated Sharpe 0.026 < 0.95 after 514 trials.

## Walk-forward record (out of sample, after Trading 212 costs)

- 60 trades, 2008-10-31 to 2025-10-31, 0.29 a month
- won 61.7%, +0.646R a trade (before spread and financing +0.857R; at 1.5x costs +0.541R; perfect fill None)
- 95% day-blocked interval [-0.1196, 1.4004], profit factor 2.478, max drawdown 8.64R, 12-month Monte Carlo drawdown (95th pct, 0.5% risk) 1.8%, longest losing run 6
- deflated Sharpe (monthly R) 0.0263 over 514 trials (stricter, trials' own spread: 0.0); Bonferroni interval [-0.8652, 2.1574]; random entries {'reps': 200, 'random_mean': 0.2254, 'random_p95': 0.6034, 'pctl': 96.0}; flipped signal -0.9147R; buy-and-hold over the same exposure {'strategy_pct': 288.21, 'buy_hold_pct': 225.43, 'beats': True}
- hold: median 4272.0 h, max 4344.0 h, 100.0% held overnight

## By market

| | trades | won | avg R |
|---|---|---|---|
| DIA | 17 | 64.7% | +0.748 |
| IWM | 13 | 53.8% | +0.544 |
| QQQ | 16 | 68.8% | +0.674 |
| SPY | 14 | 57.1% | +0.586 |

## By year

| | trades | won | avg R |
|---|---|---|---|
| 2008 | 4 | 25.0% | -0.203 |
| 2009 | 4 | 100.0% | +1.809 |
| 2010 | 4 | 100.0% | +2.319 |
| 2011 | 2 | 100.0% | +1.476 |
| 2012 | 4 | 75.0% | +1.252 |
| 2013 | 4 | 100.0% | +1.087 |
| 2014 | 4 | 100.0% | +0.412 |
| 2015 | 3 | 0.0% | -1.312 |
| 2016 | 4 | 100.0% | +3.461 |
| 2017 | 4 | 75.0% | +0.435 |
| 2018 | 1 | 0.0% | -1.054 |
| 2019 | 4 | 0.0% | -1.577 |
| 2020 | 4 | 100.0% | +3.060 |
| 2021 | 4 | 0.0% | -1.110 |
| 2022 | 1 | 100.0% | +0.320 |
| 2023 | 1 | 100.0% | +2.188 |
| 2024 | 4 | 0.0% | -1.264 |
| 2025 | 4 | 50.0% | -0.105 |

## By regime

| | trades | won | avg R |
|---|---|---|---|
| ? ? | 11 | 90.9% | +2.011 |
| QQQ<200d VIX>=20 | 5 | 20.0% | -0.374 |
| QQQ>200d VIX<20 | 31 | 41.9% | -0.401 |
| QQQ>200d VIX>=20 | 13 | 100.0% | +2.380 |

## By hour (ET)

| | trades | won | avg R |
|---|---|---|---|
| 20 | 60 | 61.7% | +0.646 |

## Filters on the record (each a counted trial)

| filter | trades | won | avg R | change | 95% interval |
|---|---|---|---|---|---|
| trend200 | 44 | 59.1% | +0.421 | -0.225 | [-0.4533, 1.3339] |
| vix_term | 36 | 50.0% | -0.027 | -0.673 | [-0.7916, 0.7855] |
| vix_level | 37 | 48.6% | -0.054 | -0.701 | [-0.7968, 0.7023] |
| events | 0 | None% | +nan | +nan | None |

## Walk-forward picks

| fold | variant | train lower bound |
|---|---|---|
| 2008-01-01 to 2009-01-01 | always | 0.0743 |
| 2009-01-01 to 2010-01-01 | always | 0.0406 |
| 2010-01-01 to 2011-01-01 | always | 0.0156 |
| 2011-01-01 to 2012-01-01 | with_trend | 0.192 |
| 2012-01-01 to 2013-01-01 | with_trend | 0.4012 |
| 2013-01-01 to 2014-01-01 | with_trend | 0.4058 |
| 2014-01-01 to 2015-01-01 | with_trend | 0.5112 |
| 2015-01-01 to 2016-01-01 | with_trend | 0.5604 |
| 2016-01-01 to 2017-01-01 | with_trend | 0.5457 |
| 2017-01-01 to 2018-01-01 | with_trend | 0.406 |
| 2018-01-01 to 2019-01-01 | with_trend | 0.5768 |
| 2019-01-01 to 2020-01-01 | with_trend | 0.5275 |
| 2020-01-01 to 2021-01-01 | with_trend | 0.5275 |
| 2021-01-01 to 2022-01-01 | with_trend | 0.3651 |
| 2022-01-01 to 2023-01-01 | with_trend | 0.4444 |
| 2023-01-01 to 2024-01-01 | with_trend | 0.3923 |
| 2024-01-01 to 2025-01-01 | with_trend | 0.3911 |
| 2025-01-01 to 2026-01-01 | with_trend | 0.4134 |
| 2026-01-01 to 2026-05-01 | with_trend | 0.2935 |

Today's pick (from all trades so far): always.

## Parameter plateau (whole history, IN-SAMPLE: for sensitivity only, never for picking)

| variant | trend | trades | avg_r | win_pct |
|---|---|---|---|---|
| always | False | 114 | 0.5602 | 63.2 |
| with_trend | True | 82 | 0.6307 | 63.4 |

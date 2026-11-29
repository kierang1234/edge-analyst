# E48 Month-end rebalancing — spy_qqq

Brief S48, tier 2. Timeframe 1d (end-of-day data). Markets: SPY, QQQ. 

**Status: PROMISING**. Holding period: Multi-day (up to 3 days).

Why not PASS: 95% interval includes zero; deflated Sharpe 0.014 < 0.95 after 444 trials; random-entry percentile 91.0 < 95.

## Walk-forward record (out of sample, after Trading 212 costs)

- 152 trades, 2018-01-26 to 2026-10-27, 1.45 a month
- won 55.9%, +0.051R a trade (before spread and financing +0.072R; at 1.5x costs +0.040R; perfect fill None)
- 95% day-blocked interval [-0.0698, 0.1711], profit factor 1.254, max drawdown 4.91R, 12-month Monte Carlo drawdown (95th pct, 0.5% risk) 2.0%, longest losing run 6
- deflated Sharpe (monthly R) 0.0145 over 444 trials (stricter, trials' own spread: 0.0); Bonferroni interval [-0.1865, 0.2881]; random entries {'reps': 200, 'random_mean': -0.0304, 'random_p95': 0.0682, 'pctl': 91.0}; flipped signal -0.1273R; buy-and-hold over the same exposure {'strategy_pct': 37.33, 'buy_hold_pct': 17.71, 'beats': True}
- hold: median 48.0 h, max 120.0 h, 98.7% held overnight

## By market

| | trades | won | avg R |
|---|---|---|---|
| QQQ | 76 | 53.9% | +0.028 |
| SPY | 76 | 57.9% | +0.074 |

## By year

| | trades | won | avg R |
|---|---|---|---|
| 2018 | 18 | 66.7% | +0.169 |
| 2019 | 24 | 54.2% | +0.021 |
| 2020 | 20 | 45.0% | -0.187 |
| 2021 | 16 | 62.5% | +0.142 |
| 2022 | 18 | 77.8% | +0.243 |
| 2023 | 18 | 27.8% | -0.158 |
| 2024 | 16 | 62.5% | +0.308 |
| 2025 | 10 | 80.0% | +0.158 |
| 2026 | 12 | 33.3% | -0.199 |

## By regime

| | trades | won | avg R |
|---|---|---|---|
| ? ? | 52 | 51.9% | +0.067 |
| QQQ<200d VIX<20 | 2 | 100.0% | +0.215 |
| QQQ<200d VIX>=20 | 18 | 77.8% | +0.198 |
| QQQ>200d VIX<20 | 62 | 50.0% | -0.077 |
| QQQ>200d VIX>=20 | 18 | 61.1% | +0.278 |

## By hour (ET)

| | trades | won | avg R |
|---|---|---|---|
| 19 | 58 | 60.3% | +0.125 |
| 20 | 94 | 53.2% | +0.005 |

## Filters on the record (each a counted trial)

| filter | trades | won | avg R | change | 95% interval |
|---|---|---|---|---|---|
| trend200 | 34 | 55.9% | -0.103 | -0.153 | [-0.4191, 0.1992] |
| vix_term | 32 | 65.6% | +0.032 | -0.019 | [-0.3136, 0.333] |
| vix_level | 128 | 52.3% | +0.024 | -0.026 | [-0.1069, 0.1615] |
| events | 136 | 55.9% | +0.050 | -0.001 | [-0.0718, 0.173] |

## Walk-forward picks

| fold | variant | train lower bound |
|---|---|---|
| 2008-01-01 to 2009-01-01 | sits out | None |
| 2009-01-01 to 2010-01-01 | sits out | None |
| 2010-01-01 to 2011-01-01 | sits out | None |
| 2011-01-01 to 2012-01-01 | sits out | None |
| 2012-01-01 to 2013-01-01 | sits out | None |
| 2013-01-01 to 2014-01-01 | sits out | None |
| 2014-01-01 to 2015-01-01 | sits out | None |
| 2015-01-01 to 2016-01-01 | sits out | None |
| 2016-01-01 to 2017-01-01 | sits out | None |
| 2017-01-01 to 2018-01-01 | sits out | None |
| 2018-01-01 to 2019-01-01 | m2 | 0.0088 |
| 2019-01-01 to 2020-01-01 | m2 | 0.0143 |
| 2020-01-01 to 2021-01-01 | m2 | 0.012 |
| 2021-01-01 to 2022-01-01 | m2 | 0.0005 |
| 2022-01-01 to 2023-01-01 | m2 | 0.004 |
| 2023-01-01 to 2024-01-01 | m2 | 0.015 |
| 2024-01-01 to 2025-01-01 | m2 | 0.0067 |
| 2025-01-01 to 2026-01-01 | m2 | 0.0135 |
| 2026-01-01 to 2026-10-31 | m2 | 0.0183 |

Today's pick (from all trades so far): m2.

## Parameter plateau (whole history, IN-SAMPLE: for sensitivity only, never for picking)

| variant | m | trades | avg_r | win_pct |
|---|---|---|---|---|
| m0 | 0.0 | 582 | 0.0152 | 52.6 |
| m2 | 0.02 | 408 | 0.0661 | 57.1 |

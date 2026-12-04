# E44 Opex pinning — indices

Brief S44, tier 2. Timeframe 15m (delayed data). Markets: QQQ, SPY, DIA, IWM. 

**Status: FAIL**. Holding period: Intraday.

Why not PASS: loses after costs (-0.022R a trade); 32 trades (< 100); 95% interval includes zero; deflated Sharpe 0.001 < 0.95 after 514 trials; profit factor 0.922 < 1.2; not positive at 1.5x costs (-0.0403); random-entry percentile 52.0 < 95; flipped signal does as well (+0.052R); does not beat buy-and-hold over the same exposure (-1.58% vs 0.91%).

## Walk-forward record (out of sample, after Trading 212 costs)

- 32 trades, 2018-07-20 to 2020-06-19, 1.39 a month
- won 40.6%, -0.022R a trade (before spread and financing +0.015R; at 1.5x costs -0.040R; perfect fill -0.2093)
- 95% day-blocked interval [-0.3472, 0.3577], profit factor 0.922, max drawdown 7.09R, 12-month Monte Carlo drawdown (95th pct, 0.5% risk) 2.8%, longest losing run 15
- deflated Sharpe (monthly R) 0.0012 over 514 trials (stricter, trials' own spread: 0.0); Bonferroni interval [-0.7228, 0.6788]; random entries {'reps': 200, 'random_mean': -0.0103, 'random_p95': 0.3796, 'pctl': 52.0}; flipped signal 0.0518R; buy-and-hold over the same exposure {'strategy_pct': -1.58, 'buy_hold_pct': 0.91, 'beats': False}
- hold: median 4.2 h, max 4.2 h, 0.0% held overnight

## By market

| | trades | won | avg R |
|---|---|---|---|
| DIA | 9 | 44.4% | -0.081 |
| IWM | 10 | 20.0% | -0.087 |
| QQQ | 8 | 62.5% | +0.099 |
| SPY | 5 | 40.0% | +0.021 |

## By year

| | trades | won | avg R |
|---|---|---|---|
| 2018 | 8 | 75.0% | +0.252 |
| 2019 | 17 | 41.2% | +0.061 |
| 2020 | 7 | 0.0% | -0.537 |

## By regime

| | trades | won | avg R |
|---|---|---|---|
| QQQ<200d VIX<20 | 1 | 0.0% | -0.485 |
| QQQ>200d VIX<20 | 23 | 47.8% | +0.028 |
| QQQ>200d VIX>=20 | 8 | 25.0% | -0.108 |

## By hour (ET)

| | trades | won | avg R |
|---|---|---|---|
| 10 | 32 | 40.6% | -0.022 |

## Filters on the record (each a counted trial)

| filter | trades | won | avg R | change | 95% interval |
|---|---|---|---|---|---|
| trend200 | 20 | 30.0% | -0.272 | -0.250 | [-0.5356, 0.0147] |
| vix_term | 22 | 31.8% | -0.181 | -0.159 | [-0.4655, 0.1377] |
| vix_level | 31 | 41.9% | +0.010 | +0.032 | [-0.3363, 0.4116] |
| events | 32 | 40.6% | -0.022 | +0.000 | [-0.3472, 0.3577] |
| rvol | 12 | 41.7% | +0.196 | +0.218 | [-0.4851, 0.8765] |

## Walk-forward picks

| fold | variant | train lower bound |
|---|---|---|
| 2018-01-01 to 2018-07-01 | sits out | None |
| 2018-07-01 to 2019-01-01 | t0.3 | 0.0332 |
| 2019-01-01 to 2019-07-01 | t0.3 | 0.0691 |
| 2019-07-01 to 2020-01-01 | t0.3 | 0.1092 |
| 2020-01-01 to 2020-07-01 | t0.3 | 0.0319 |
| 2020-07-01 to 2021-01-01 | sits out | None |
| 2021-01-01 to 2021-07-01 | sits out | None |
| 2021-07-01 to 2022-01-01 | sits out | None |
| 2022-01-01 to 2022-07-01 | sits out | None |
| 2022-07-01 to 2023-01-01 | sits out | None |
| 2023-01-01 to 2023-07-01 | sits out | None |
| 2023-07-01 to 2024-01-01 | sits out | None |
| 2024-01-01 to 2024-07-01 | sits out | None |
| 2024-07-01 to 2025-01-01 | sits out | None |
| 2025-01-01 to 2025-07-01 | sits out | None |
| 2025-07-01 to 2026-01-01 | sits out | None |
| 2026-01-01 to 2026-07-01 | sits out | None |
| 2026-07-01 to 2026-11-21 | sits out | None |

Today's pick (from all trades so far): sits out.

## Parameter plateau (whole history, IN-SAMPLE: for sensitivity only, never for picking)

| variant | t | trades | avg_r | win_pct |
|---|---|---|---|---|
| t0.3 | 0.3 | 182 | -0.1906 | 38.5 |
| t0.5 | 0.5 | 75 | -0.3195 | 32.0 |

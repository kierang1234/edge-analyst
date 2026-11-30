# N1 IBS mean reversion — indices

Brief new, tier 2. Timeframe 1d (end-of-day data). Markets: QQQ, SPY, DIA, IWM. 

**Status: PROMISING**. Holding period: Multi-day (up to 5 days).

Why not PASS: 95% interval includes zero; deflated Sharpe 0.01 < 0.95 after 514 trials; profit factor 1.074 < 1.2; random-entry percentile 61.0 < 95; does not beat buy-and-hold over the same exposure (48.73% vs 123.56%).

## Walk-forward record (out of sample, after Trading 212 costs)

- 1052 trades, 2011-01-19 to 2026-11-12, 5.54 a month
- won 60.6%, +0.014R a trade (before spread and financing +0.033R; at 1.5x costs +0.004R; perfect fill None)
- 95% day-blocked interval [-0.0279, 0.0538], profit factor 1.074, max drawdown 23.51R, 12-month Monte Carlo drawdown (95th pct, 0.5% risk) 4.1%, longest losing run 10
- deflated Sharpe (monthly R) 0.0099 over 514 trials (stricter, trials' own spread: 0.0); Bonferroni interval [-0.0675, 0.0951]; random entries {'reps': 200, 'random_mean': 0.0086, 'random_p95': 0.0429, 'pctl': 61.0}; flipped signal -0.0859R; buy-and-hold over the same exposure {'strategy_pct': 48.73, 'buy_hold_pct': 123.56, 'beats': False}
- hold: median 72.0 h, max 192.0 h, 99.9% held overnight

## By market

| | trades | won | avg R |
|---|---|---|---|
| DIA | 278 | 62.2% | +0.030 |
| IWM | 242 | 59.1% | +0.024 |
| QQQ | 273 | 61.5% | -0.001 |
| SPY | 259 | 59.1% | +0.003 |

## By year

| | trades | won | avg R |
|---|---|---|---|
| 2011 | 77 | 61.0% | +0.003 |
| 2012 | 108 | 57.4% | +0.009 |
| 2013 | 113 | 63.7% | +0.072 |
| 2014 | 107 | 61.7% | +0.000 |
| 2015 | 103 | 52.4% | -0.087 |
| 2018 | 105 | 56.2% | -0.056 |
| 2021 | 99 | 66.7% | +0.071 |
| 2022 | 17 | 41.2% | -0.084 |
| 2023 | 87 | 63.2% | +0.009 |
| 2024 | 94 | 63.8% | +0.097 |
| 2025 | 66 | 68.2% | +0.065 |
| 2026 | 76 | 57.9% | +0.004 |

## By regime

| | trades | won | avg R |
|---|---|---|---|
| ? ? | 225 | 62.7% | +0.056 |
| QQQ<200d VIX<20 | 15 | 86.7% | +0.219 |
| QQQ<200d VIX>=20 | 8 | 87.5% | +0.278 |
| QQQ>200d VIX<20 | 704 | 57.5% | -0.016 |
| QQQ>200d VIX>=20 | 100 | 71.0% | +0.076 |

## By hour (ET)

| | trades | won | avg R |
|---|---|---|---|
| 19 | 359 | 61.0% | +0.024 |
| 20 | 693 | 60.3% | +0.009 |

## Filters on the record (each a counted trial)

| filter | trades | won | avg R | change | 95% interval |
|---|---|---|---|---|---|
| trend200 | 819 | 60.0% | +0.001 | -0.013 | [-0.0476, 0.0509] |
| vix_term | 805 | 59.8% | +0.002 | -0.012 | [-0.0469, 0.051] |
| vix_level | 804 | 60.0% | +0.005 | -0.008 | [-0.0442, 0.0528] |
| events | 790 | 61.1% | +0.012 | -0.002 | [-0.0382, 0.0603] |

## Walk-forward picks

| fold | variant | train lower bound |
|---|---|---|
| 2008-01-01 to 2009-01-01 | sits out | None |
| 2009-01-01 to 2010-01-01 | sits out | None |
| 2010-01-01 to 2011-01-01 | sits out | None |
| 2011-01-01 to 2012-01-01 | t0.25_ibs_high | 0.0004 |
| 2012-01-01 to 2013-01-01 | t0.25_ibs_high | 0.0002 |
| 2013-01-01 to 2014-01-01 | t0.25_ibs_high | 0.0002 |
| 2014-01-01 to 2015-01-01 | t0.25_ibs_high | 0.0044 |
| 2015-01-01 to 2016-01-01 | t0.25_ibs_high | 0.0049 |
| 2016-01-01 to 2017-01-01 | sits out | None |
| 2017-01-01 to 2018-01-01 | sits out | None |
| 2018-01-01 to 2019-01-01 | t0.25_ibs_high | 0.0032 |
| 2019-01-01 to 2020-01-01 | sits out | None |
| 2020-01-01 to 2021-01-01 | sits out | None |
| 2021-01-01 to 2022-01-01 | t0.15_ibs_high | 0.0004 |
| 2022-01-01 to 2023-01-01 | t0.15_ibs_high | 0.0046 |
| 2023-01-01 to 2024-01-01 | t0.15_ibs_high | 0.0034 |
| 2024-01-01 to 2025-01-01 | t0.15_ibs_high | 0.0029 |
| 2025-01-01 to 2026-01-01 | t0.15_ibs_high | 0.0063 |
| 2026-01-01 to 2026-11-21 | t0.15_ibs_high | 0.0076 |

Today's pick (from all trades so far): t0.15_ibs_high.

## Parameter plateau (whole history, IN-SAMPLE: for sensitivity only, never for picking)

| variant | t | exit | trades | avg_r | win_pct |
|---|---|---|---|---|---|
| t0.15_ibs_high | 0.15 | ibs_high | 1926 | 0.0296 | 61.0 |
| t0.15_next_close | 0.15 | next_close | 2427 | -0.0121 | 50.8 |
| t0.25_ibs_high | 0.25 | ibs_high | 2647 | 0.0187 | 59.8 |
| t0.25_next_close | 0.25 | next_close | 3656 | -0.0153 | 50.3 |

# N3 Turnaround Tuesday — indices

Brief new, tier 2. Timeframe 1d (end-of-day data). Markets: QQQ, SPY, DIA, IWM. 

**Status: PROMISING**. Holding period: Multi-day (up to 1 days).

Why not PASS: deflated Sharpe 0.477 < 0.95 after 514 trials.

## Walk-forward record (out of sample, after Trading 212 costs)

- 508 trades, 2008-02-04 to 2026-12-14, 2.24 a month
- won 57.7%, +0.061R a trade (before spread and financing +0.069R; at 1.5x costs +0.058R; perfect fill None)
- 95% day-blocked interval [0.0225, 0.0985], profit factor 1.836, max drawdown 3.14R, 12-month Monte Carlo drawdown (95th pct, 0.5% risk) 0.9%, longest losing run 9
- deflated Sharpe (monthly R) 0.4774 over 514 trials (stricter, trials' own spread: 0.0); Bonferroni interval [-0.0142, 0.1369]; random entries {'reps': 200, 'random_mean': -0.0085, 'random_p95': 0.0073, 'pctl': 100.0}; flipped signal -0.0678R; buy-and-hold over the same exposure {'strategy_pct': 302.55, 'buy_hold_pct': 18.21, 'beats': True}
- hold: median 24.0 h, max 24.0 h, 100.0% held overnight

## By market

| | trades | won | avg R |
|---|---|---|---|
| DIA | 91 | 59.3% | +0.048 |
| IWM | 170 | 57.1% | +0.053 |
| QQQ | 140 | 57.1% | +0.073 |
| SPY | 107 | 57.9% | +0.070 |

## By year

| | trades | won | avg R |
|---|---|---|---|
| 2008 | 67 | 58.2% | +0.096 |
| 2009 | 48 | 56.2% | +0.068 |
| 2010 | 16 | 43.8% | +0.065 |
| 2011 | 48 | 47.9% | +0.047 |
| 2012 | 20 | 55.0% | -0.027 |
| 2013 | 17 | 82.4% | +0.207 |
| 2014 | 24 | 75.0% | +0.121 |
| 2015 | 23 | 34.8% | -0.092 |
| 2016 | 19 | 63.2% | +0.129 |
| 2017 | 5 | 80.0% | +0.096 |
| 2018 | 33 | 69.7% | +0.081 |
| 2019 | 17 | 82.4% | +0.189 |
| 2020 | 41 | 70.7% | +0.038 |
| 2021 | 26 | 61.5% | +0.128 |
| 2022 | 40 | 32.5% | -0.038 |
| 2023 | 10 | 70.0% | +0.163 |
| 2024 | 14 | 57.1% | +0.066 |
| 2025 | 21 | 47.6% | -0.009 |
| 2026 | 19 | 52.6% | -0.007 |

## By regime

| | trades | won | avg R |
|---|---|---|---|
| ? ? | 508 | 57.7% | +0.061 |

## By hour (ET)

| | trades | won | avg R |
|---|---|---|---|
| 19 | 186 | 49.5% | +0.018 |
| 20 | 322 | 62.4% | +0.086 |

## Filters on the record (each a counted trial)

| filter | trades | won | avg R | change | 95% interval |
|---|---|---|---|---|---|
| trend200 | 0 | None% | +nan | +nan | None |
| vix_term | 0 | None% | +nan | +nan | None |
| vix_level | 0 | None% | +nan | +nan | None |
| events | 508 | 57.7% | +0.061 | +0.000 | [0.0225, 0.0985] |

## Walk-forward picks

| fold | variant | train lower bound |
|---|---|---|
| 2008-01-01 to 2009-01-01 | down_1pct_mon_close | 0.0002 |
| 2009-01-01 to 2010-01-01 | down_1pct_mon_close | 0.0144 |
| 2010-01-01 to 2011-01-01 | down_1pct_mon_close | 0.0191 |
| 2011-01-01 to 2012-01-01 | down_1pct_mon_close | 0.0205 |
| 2012-01-01 to 2013-01-01 | down_1pct_mon_close | 0.0216 |
| 2013-01-01 to 2014-01-01 | down_1pct_mon_close | 0.0192 |
| 2014-01-01 to 2015-01-01 | down_1pct_mon_close | 0.0248 |
| 2015-01-01 to 2016-01-01 | down_1pct_mon_close | 0.0285 |
| 2016-01-01 to 2017-01-01 | down_1pct_mon_close | 0.0234 |
| 2017-01-01 to 2018-01-01 | down_1pct_mon_close | 0.0265 |
| 2018-01-01 to 2019-01-01 | down_1pct_mon_close | 0.0271 |
| 2019-01-01 to 2020-01-01 | down_1pct_mon_close | 0.0294 |
| 2020-01-01 to 2021-01-01 | down_1pct_mon_close | 0.0333 |
| 2021-01-01 to 2022-01-01 | down_1pct_mon_close | 0.0325 |
| 2022-01-01 to 2023-01-01 | down_1pct_mon_close | 0.0357 |
| 2023-01-01 to 2024-01-01 | down_1pct_mon_close | 0.0316 |
| 2024-01-01 to 2025-01-01 | down_1pct_mon_close | 0.0331 |
| 2025-01-01 to 2026-01-01 | down_1pct_mon_close | 0.0341 |
| 2026-01-01 to 2026-12-16 | down_1pct_mon_close | 0.0324 |

Today's pick (from all trades so far): down_1pct_mon_close.

## Parameter plateau (whole history, IN-SAMPLE: for sensitivity only, never for picking)

| variant | trigger | entry | trades | avg_r | win_pct |
|---|---|---|---|---|---|
| down_1pct_mon_close | down_1pct | mon_close | 814 | 0.0483 | 56.9 |
| down_1pct_tue_open | down_1pct | tue_open | 814 | 0.0136 | 53.3 |
| down_mon_close | down | mon_close | 2441 | 0.0131 | 53.3 |
| down_tue_open | down | tue_open | 2441 | -0.0026 | 50.7 |

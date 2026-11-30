# N3 Turnaround Tuesday — indices

Brief new, tier 2. Timeframe 1d (end-of-day data). Markets: QQQ, SPY, DIA, IWM. 

**Status: PROMISING**. Holding period: Multi-day (up to 1 days).

Why not PASS: deflated Sharpe 0.525 < 0.95 after 514 trials.

## Walk-forward record (out of sample, after Trading 212 costs)

- 502 trades, 2008-02-04 to 2026-11-16, 2.23 a month
- won 58.2%, +0.064R a trade (before spread and financing +0.071R; at 1.5x costs +0.060R; perfect fill None)
- 95% day-blocked interval [0.0237, 0.1003], profit factor 1.887, max drawdown 3.14R, 12-month Monte Carlo drawdown (95th pct, 0.5% risk) 0.9%, longest losing run 9
- deflated Sharpe (monthly R) 0.5249 over 514 trials (stricter, trials' own spread: 0.0); Bonferroni interval [-0.0122, 0.1401]; random entries {'reps': 200, 'random_mean': -0.0082, 'random_p95': 0.0107, 'pctl': 100.0}; flipped signal -0.0694R; buy-and-hold over the same exposure {'strategy_pct': 307.18, 'buy_hold_pct': 18.05, 'beats': True}
- hold: median 24.0 h, max 24.0 h, 100.0% held overnight

## By market

| | trades | won | avg R |
|---|---|---|---|
| DIA | 90 | 60.0% | +0.053 |
| IWM | 168 | 57.7% | +0.056 |
| QQQ | 138 | 57.2% | +0.074 |
| SPY | 106 | 58.5% | +0.073 |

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
| 2026 | 13 | 69.2% | +0.063 |

## By regime

| | trades | won | avg R |
|---|---|---|---|
| ? ? | 502 | 58.2% | +0.064 |

## By hour (ET)

| | trades | won | avg R |
|---|---|---|---|
| 19 | 180 | 50.6% | +0.024 |
| 20 | 322 | 62.4% | +0.086 |

## Filters on the record (each a counted trial)

| filter | trades | won | avg R | change | 95% interval |
|---|---|---|---|---|---|
| trend200 | 0 | None% | +nan | +nan | None |
| vix_term | 0 | None% | +nan | +nan | None |
| vix_level | 0 | None% | +nan | +nan | None |
| events | 502 | 58.2% | +0.064 | +0.000 | [0.0237, 0.1003] |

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
| 2026-01-01 to 2026-11-18 | down_1pct_mon_close | 0.0324 |

Today's pick (from all trades so far): down_1pct_mon_close.

## Parameter plateau (whole history, IN-SAMPLE: for sensitivity only, never for picking)

| variant | trigger | entry | trades | avg_r | win_pct |
|---|---|---|---|---|---|
| down_1pct_mon_close | down_1pct | mon_close | 808 | 0.0498 | 57.2 |
| down_1pct_tue_open | down_1pct | tue_open | 808 | 0.0154 | 53.6 |
| down_mon_close | down | mon_close | 2431 | 0.0134 | 53.4 |
| down_tue_open | down | tue_open | 2431 | -0.0021 | 50.7 |

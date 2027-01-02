# E31 Gap fade by size — indices

Brief S31, tier 2. Timeframe 15m (delayed data). Markets: QQQ, SPY, DIA, IWM. 

**Status: FAIL**. Holding period: Intraday.

Why not PASS: loses after costs (-0.337R a trade); 12 trades (< 100); 95% interval includes zero; deflated Sharpe None < 0.95 after 514 trials; profit factor 0.288 < 1.2; 12-month MC drawdown p95 None% > 10.0%; not positive at 1.5x costs (-0.347); random-entry percentile None < 95; flipped signal does as well (-0.042R); does not beat buy-and-hold over the same exposure (-2.61% vs 0.51%).

## Walk-forward record (out of sample, after Trading 212 costs)

- 12 trades, 2018-01-16 to 2018-06-19, 2.39 a month
- won 33.3%, -0.337R a trade (before spread and financing -0.317R; at 1.5x costs -0.347R; perfect fill -0.0193)
- 95% day-blocked interval [-0.843, 0.1237], profit factor 0.288, max drawdown 4.04R, 12-month Monte Carlo drawdown (95th pct, 0.5% risk) None%, longest losing run 5
- deflated Sharpe (monthly R) None over 514 trials (stricter, trials' own spread: None); Bonferroni interval [-1.2982, 0.624]; random entries {}; flipped signal -0.0418R; buy-and-hold over the same exposure {'strategy_pct': -2.61, 'buy_hold_pct': 0.51, 'beats': False}
- hold: median 5.5 h, max 5.5 h, 0.0% held overnight

## By market

| | trades | won | avg R |
|---|---|---|---|
| DIA | 6 | 33.3% | -0.452 |
| QQQ | 2 | 50.0% | -0.007 |
| SPY | 4 | 25.0% | -0.330 |

## By year

| | trades | won | avg R |
|---|---|---|---|
| 2018 | 12 | 33.3% | -0.337 |

## By regime

| | trades | won | avg R |
|---|---|---|---|
| QQQ>200d VIX<20 | 8 | 12.5% | -0.568 |
| QQQ>200d VIX>=20 | 4 | 75.0% | +0.125 |

## By hour (ET)

| | trades | won | avg R |
|---|---|---|---|
| 9 | 12 | 33.3% | -0.337 |

## Walk-forward picks

| fold | variant | train lower bound |
|---|---|---|
| 2018-01-01 to 2018-07-01 | go1.0 | 0.0002 |
| 2018-07-01 to 2019-01-01 | sits out | None |
| 2019-01-01 to 2019-07-01 | sits out | None |
| 2019-07-01 to 2020-01-01 | sits out | None |
| 2020-01-01 to 2020-07-01 | sits out | None |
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
| 2026-07-01 to 2027-01-01 | sits out | None |
| 2027-01-01 to 2027-01-01 | sits out | None |

Today's pick (from all trades so far): sits out.

## Parameter plateau (whole history, IN-SAMPLE: for sensitivity only, never for picking)

| variant | mode | s | trades | avg_r | win_pct |
|---|---|---|---|---|---|
| fade0.3 | fade | 0.3 | 2901 | -4625754958.3451 | 44.8 |
| fade0.5 | fade | 0.5 | 4980 | -3386283989.2512 | 46.5 |
| go1.0 | go | 1.0 | 392 | -0.0272 | 57.1 |

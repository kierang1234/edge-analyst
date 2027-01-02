# E23 Intraday momentum, first to last half hour — commod_etf

Brief S23, tier 1. Timeframe 15m (delayed data). Markets: GLD, SLV, USO, UNG. Entry at 15:30 ET is scheduled (no retail delay). The 16:00 exit is past the user's 15:45 time stop: the CFDs trade on, so it is allowed but labelled.

**Status: FAIL**. Holding period: Intraday.

Why not PASS: no walk-forward trades (no variant was positive on its training years).

## Walk-forward picks

| fold | variant | train lower bound |
|---|---|---|
| 2018-01-01 to 2018-07-01 | sits out | None |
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

| variant | k | exit | trend | trades | avg_r | win_pct |
|---|---|---|---|---|---|---|
| k0.0_1545_off | 0.0 | 1545 | off | 10786 | -0.0593 | 29.2 |
| k0.0_1545_on | 0.0 | 1545 | on | 5429 | -0.0589 | 29.6 |
| k0.0_1600_off | 0.0 | 1600 | off | 10784 | -0.0594 | 35.5 |
| k0.0_1600_on | 0.0 | 1600 | on | 5429 | -0.0587 | 36.1 |
| k0.5_1545_off | 0.5 | 1545 | off | 6284 | -0.0544 | 29.1 |
| k0.5_1545_on | 0.5 | 1545 | on | 3186 | -0.0535 | 30.0 |
| k0.5_1600_off | 0.5 | 1600 | off | 6283 | -0.0523 | 36.1 |
| k0.5_1600_on | 0.5 | 1600 | on | 3186 | -0.0504 | 36.8 |
| k1.0_1545_off | 1.0 | 1545 | off | 3243 | -0.0483 | 29.9 |
| k1.0_1545_on | 1.0 | 1545 | on | 1631 | -0.0454 | 31.5 |
| k1.0_1600_off | 1.0 | 1600 | off | 3243 | -0.0449 | 37.5 |
| k1.0_1600_on | 1.0 | 1600 | on | 1631 | -0.0398 | 39.2 |

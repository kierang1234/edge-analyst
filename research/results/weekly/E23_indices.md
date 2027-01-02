# E23 Intraday momentum, first to last half hour — indices

Brief S23, tier 1. Timeframe 15m (delayed data). Markets: QQQ, SPY, DIA, IWM. Entry at 15:30 ET is scheduled (no retail delay). The 16:00 exit is past the user's 15:45 time stop: the CFDs trade on, so it is allowed but labelled.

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
| k0.0_1545_off | 0.0 | 1545 | off | 10837 | -0.0448 | 40.7 |
| k0.0_1545_on | 0.0 | 1545 | on | 5848 | -0.0518 | 39.2 |
| k0.0_1600_off | 0.0 | 1600 | off | 10835 | -0.0512 | 43.2 |
| k0.0_1600_on | 0.0 | 1600 | on | 5848 | -0.0606 | 42.4 |
| k0.5_1545_off | 0.5 | 1545 | off | 6282 | -0.0402 | 41.6 |
| k0.5_1545_on | 0.5 | 1545 | on | 3526 | -0.0463 | 39.8 |
| k0.5_1600_off | 0.5 | 1600 | off | 6280 | -0.051 | 43.4 |
| k0.5_1600_on | 0.5 | 1600 | on | 3526 | -0.0652 | 41.7 |
| k1.0_1545_off | 1.0 | 1545 | off | 3247 | -0.0351 | 41.6 |
| k1.0_1545_on | 1.0 | 1545 | on | 1814 | -0.0465 | 38.2 |
| k1.0_1600_off | 1.0 | 1600 | off | 3245 | -0.0515 | 43.4 |
| k1.0_1600_on | 1.0 | 1600 | on | 1814 | -0.0749 | 40.6 |

# E27 Prior-day high/low stop-run reversal (1h) — commod_etf

Brief S27, tier 2. Timeframe 1h (delayed data). Markets: GLD, SLV, USO, UNG. 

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
| 2026-07-01 to 2026-12-30 | sits out | None |

Today's pick (from all trades so far): sits out.

## Parameter plateau (whole history, IN-SAMPLE: for sensitivity only, never for picking)

| variant | target | trend | trades | avg_r | win_pct |
|---|---|---|---|---|---|
| opposite_off | opposite | off | 3250 | -0.2977 | 43.2 |
| opposite_on | opposite | on | 1684 | -0.2356 | 44.5 |
| r2_off | r2 | off | 3383 | -0.297 | 42.8 |
| r2_on | r2 | on | 1760 | -0.2482 | 44.2 |

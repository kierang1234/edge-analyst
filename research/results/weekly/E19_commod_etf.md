# E19 Noise-boundary momentum — commod_etf

Brief S19, tier 1. Timeframe 15m (delayed data). Markets: GLD, SLV, USO, UNG. 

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
| 2026-07-01 to 2026-12-12 | sits out | None |

Today's pick (from all trades so far): sits out.

## Parameter plateau (whole history, IN-SAMPLE: for sensitivity only, never for picking)

| variant | L | every | trend | trades | avg_r | win_pct |
|---|---|---|---|---|---|---|
| L14_30m_off | 14 | 30 | off | 6701 | -0.3044 | 32.3 |
| L14_30m_on | 14 | 30 | on | 3381 | -0.2741 | 32.8 |
| L14_60m_off | 14 | 60 | off | 5569 | -0.3188 | 36.5 |
| L14_60m_on | 14 | 60 | on | 2796 | -0.2781 | 37.4 |
| L20_30m_off | 20 | 30 | off | 6534 | -0.3136 | 32.3 |
| L20_30m_on | 20 | 30 | on | 3292 | -0.262 | 32.7 |
| L20_60m_off | 20 | 60 | off | 5421 | -0.3096 | 36.6 |
| L20_60m_on | 20 | 60 | on | 2729 | -0.273 | 37.3 |

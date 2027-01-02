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
| 2026-07-01 to 2027-01-01 | sits out | None |
| 2027-01-01 to 2027-01-01 | sits out | None |

Today's pick (from all trades so far): sits out.

## Parameter plateau (whole history, IN-SAMPLE: for sensitivity only, never for picking)

| variant | L | every | trend | trades | avg_r | win_pct |
|---|---|---|---|---|---|---|
| L14_30m_off | 14 | 30 | off | 6726 | -0.3047 | 32.3 |
| L14_30m_on | 14 | 30 | on | 3395 | -0.2722 | 32.8 |
| L14_60m_off | 14 | 60 | off | 5590 | -0.3183 | 36.5 |
| L14_60m_on | 14 | 60 | on | 2807 | -0.2755 | 37.3 |
| L20_30m_off | 20 | 30 | off | 6558 | -0.3129 | 32.3 |
| L20_30m_on | 20 | 30 | on | 3306 | -0.2602 | 32.8 |
| L20_60m_off | 20 | 60 | off | 5440 | -0.3083 | 36.6 |
| L20_60m_on | 20 | 60 | on | 2739 | -0.2705 | 37.3 |

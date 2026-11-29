# E19 Noise-boundary momentum — indices

Brief S19, tier 1. Timeframe 15m (delayed data). Markets: QQQ, SPY, DIA, IWM. 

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
| 2026-07-01 to 2026-11-21 | sits out | None |

Today's pick (from all trades so far): sits out.

## Parameter plateau (whole history, IN-SAMPLE: for sensitivity only, never for picking)

| variant | L | every | trend | trades | avg_r | win_pct |
|---|---|---|---|---|---|---|
| L14_30m_off | 14 | 30 | off | 6945 | -0.1035 | 36.2 |
| L14_30m_on | 14 | 30 | on | 3584 | -0.123 | 38.6 |
| L14_60m_off | 14 | 60 | off | 5702 | -0.0681 | 41.7 |
| L14_60m_on | 14 | 60 | on | 2966 | -0.0636 | 43.9 |
| L20_30m_off | 20 | 30 | off | 6681 | -0.1079 | 36.3 |
| L20_30m_on | 20 | 30 | on | 3502 | -0.1296 | 38.5 |
| L20_60m_off | 20 | 60 | off | 5499 | -0.0326 | 41.9 |
| L20_60m_on | 20 | 60 | on | 2899 | -0.0267 | 43.9 |

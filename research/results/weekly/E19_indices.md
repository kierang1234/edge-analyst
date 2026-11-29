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
| 2026-07-01 to 2026-11-26 | sits out | None |

Today's pick (from all trades so far): sits out.

## Parameter plateau (whole history, IN-SAMPLE: for sensitivity only, never for picking)

| variant | L | every | trend | trades | avg_r | win_pct |
|---|---|---|---|---|---|---|
| L14_30m_off | 14 | 30 | off | 6946 | -0.1044 | 36.2 |
| L14_30m_on | 14 | 30 | on | 3585 | -0.1214 | 38.6 |
| L14_60m_off | 14 | 60 | off | 5703 | -0.0691 | 41.7 |
| L14_60m_on | 14 | 60 | on | 2967 | -0.0602 | 43.9 |
| L20_30m_off | 20 | 30 | off | 6685 | -0.1089 | 36.3 |
| L20_30m_on | 20 | 30 | on | 3505 | -0.1292 | 38.5 |
| L20_60m_off | 20 | 60 | off | 5500 | -0.0332 | 41.9 |
| L20_60m_on | 20 | 60 | on | 2900 | -0.0246 | 44.0 |

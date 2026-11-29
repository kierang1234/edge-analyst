# E30 London Asian-range breakout (gold) — gold_fut

Brief S30, tier 2. Timeframe 1h_yahoo (Yahoo 1h futures (delayed data), mid-2024 on). Markets: GC=F. 

**Status: FAIL**. Holding period: Intraday.

Why not PASS: no walk-forward trades (no variant was positive on its training years).

## Walk-forward picks

| fold | variant | train lower bound |
|---|---|---|
| 2025-01-01 to 2025-04-01 | sits out | None |
| 2025-04-01 to 2025-07-01 | sits out | None |
| 2025-07-01 to 2025-10-01 | sits out | None |
| 2025-10-01 to 2026-01-01 | sits out | None |
| 2026-01-01 to 2026-04-01 | sits out | None |
| 2026-04-01 to 2026-07-01 | sits out | None |
| 2026-07-01 to 2026-10-01 | sits out | None |
| 2026-10-01 to 2026-11-19 | sits out | None |

Today's pick (from all trades so far): sits out.

## Parameter plateau (whole history, IN-SAMPLE: for sensitivity only, never for picking)

| variant | t | trades | avg_r | win_pct |
|---|---|---|---|---|
| t1 | 1.0 | 464 | -0.1804 | 45.5 |
| t2 | 2.0 | 464 | -0.1422 | 40.5 |
| time | None | 464 | -0.1057 | 39.7 |

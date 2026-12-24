# Live scanner backtest: results (24 Dec 2026)

**Nothing is profitable enough to pass.** Rules: PREREG.md (committed 1ef387e before any backtest code). Tuning 2016-2023; the one test, 2024-01-03 to
2026-12-23, was used on 24 Dec 2026 (`test_used.json`): never re-run. US Tech 100, gold and crude oil through QQQ, GLD, USO. R after costs.
Every traded setup was recomputed with separate code (`recheck.py`): 364 + 149 trades, 0 differences.

| Strategy, timeframe (all markets, no filter) | 2016-2023 (tuning) | 95% range | 2024-2026 (test, partly seen) | 95% range |
|---|---|---|---|---|
| Sweep + BOS, 15m | +0.016R / 169 trades, 45% won | -0.12 to +0.16 | -0.093R / 63, 35% won | -0.35 to +0.19 |
| Sweep + BOS, 1h | -0.900R / 47, 13% won | -1.38 to -0.41 | +0.802R / 20, 45% won | -0.24 to +1.97 |
| SMT + BOS, 15m | -0.175R / 108, 44% won | -0.33 to -0.01 | -0.393R / 49, 22% won | -0.63 to -0.13 |
| SMT + BOS, 1h | -0.611R / 13 | too few | -0.478R / 4 | too few |
| Power of 3, 15m | +0.108R / 23 | too few | -0.119R / 7 | too few |
| Power of 3, 1h | 1 trade | too few | +0.592R / 4 | too few |

- **No finalist** among the 96 cells. The nearest, 15m sweeps, makes +0.016R but is negative at 1.5x costs and positive in only 3 of 8 years.
- **More agreement did not help.** 15m sweeps in tuning: all +0.016R (169), 3+ categories +0.011R (157), 4+ -0.044R (86). SMT: -0.175 / -0.189 / -0.177R.
- 1h sweeps lost heavily for eight years and then won over 20 trades. That is not an edge: the range includes zero and the two periods contradict
  each other. Overnight gaps past the stop made the tuning loss worse; with every loss capped at -1R it is still -0.578R.
- The 2-minute delay is not the reason: filling perfectly at the entry gives about the same (-0.001R against +0.016R on 15m sweeps).
- Of 1769 setups in tuning, 364 traded, 1073 expired unreached, and 310 were missed (price got there in the 15-minute wait, or went to the target first).

## The alerts you would have had, 2024-2026
132 alerts, about 44 a year or one a week, every one of type B: **-0.113R each, 33% won, -14.9R in total, worst fall 34R** (95% range -0.40 to +0.19). By year:
2024 -0.448R (47), 2025 -0.287R (33), 2026 +0.301R (52). Rule A never fired. **The block never fired either**, because no strategy x market type x
timeframe had 100 past trades with a negative average (the largest, 15m US Tech 100 sweeps, has 101 in all, slightly positive): nearly all
of these would have read "Limited data".

## Limits
Night prices are not seen, so 1h stops fill at the next open. JOLTS, confidence and oil stock releases were not blocked. Oil's overnight fee is gold's,
assumed. Asia and London levels are untested here.

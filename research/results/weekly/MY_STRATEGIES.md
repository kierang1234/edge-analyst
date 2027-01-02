# My strategies: the rulebook tested (weekly)

Rules: `docs/strategy-rulebook.md` (yours, unchanged). Pre-registration: `research/registry.md` amendment 2 (readings of vague rules flagged there). Markets: US100 = QQQ, US500 = SPY, GOLD = GLD (Alpaca SIP regular-session bars, 5m from 2020, 1m for the 1m tests). Asia/London levels from futures (mid-2024 on): U15, U16, U19 and the session-source ablation are a **short sample**. FX could not be tested (no intraday FX history). Every result is after Trading 212 costs; 'as written' means no parameter was fitted.

## Plain-English summary

- **0 of 19 pass, 1 are PROMISING, 18 fail** as written (Trading 212 costs, retail fill delay, stop slippage; 347 counted runs). Until a strategy passes and then proves itself in the virtual record, the answer for real money is **no trade**.
- **What in your method works (so far):** U17 15m opening range breakout: 3500 trades, won 45.7%, +0.009R a trade (interval -0.039 to +0.060).
- **What doesn't:** U12 (-0.116R over 1222), U10 (-0.131R over 1189), U15 (-0.151R over 8), U9 (-0.154R over 18), U14 (-0.189R over 2458), U1 (-0.251R over 236), U6 (-0.265R over 77), U2 (-0.418R over 169), U13 (-0.512R over 2119), U3 (-0.577R over 53), U4 (-0.597R over 82), U11 (-0.630R over 1506), U8 (-0.705R over 1297), U16 (-0.862R over 938), U19 (-0.925R over 133), U5 (-1.348R over 30), U18 (-1.605R over 2). No setup met all of its rules (the 2R minimum included): U7.
- **Exits:** a fixed 2R target beat your T1-half-then-breakeven exit on 14 of 14 strategies. **Stops:** a 3× ATR stop beat the sweep-wick stop on 15 of 16 (tight stops pay the spread on every trade).
- **Building blocks** (ablation of the core sweep → BOS model): nothing clearly adds edge. hurts: entry: OB near edge, entry: OB midpoint, entry: FVG near edge, entry: FVG midpoint (CE), entry: EQ of the leg, + discount/premium entry, + daily bias, + 4h/1h bias agree, sweep source: PDH/PDL only, sweep source: 1h/4h swings only.
- **Stop doing:** U12, U10, U14, U1, U2, U13, U11, U8, U16, U19 (losing more than 0.1R a trade over 100+ trades).
- **Focus on:** U17 15m opening range breakout — the only one(s) not losing after costs; its edge is about zero, so as paper trades only, until the forward record says otherwise. Phase 3 below adds H1 (U17 + SMT confirmation).

## Leaderboard: U1-U19 as written

| # | Strategy | Markets | Trades | Won | Avg R | Avg R 1.5x costs | 95% interval | PF | Max DD | Longest losing run | Median hold (h) | Deflated Sharpe | Status |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | U17 15m opening range breakout | QQQ, SPY | 3500 | 45.7% | +0.009 | -0.018 | -0.039 to +0.060 | 1.017 | 48.83R | 14 | 3.6 | 0.006 | **PROMISING** |
| 2 | U12 Fib golden zone + FVG | QQQ, SPY | 1222 | 44.4% | -0.116 | -0.175 | -0.217 to +0.023 | 0.779 | 181.34R | 9 | 0.9 | 0.001 | **FAIL** |
| 3 | U10 SMT divergence | QQQ, SPY | 1189 | 40.3% | -0.131 | -0.201 | -0.254 to -0.028 | 0.785 | 169.91R | 16 | 1.0 | 0.0 | **FAIL** |
| 4 | U15 Power of 3 | QQQ, SPY | 8 | 50.0% | -0.151 | -0.364 | – to – | 0.85 | 4.47R | 2 | 0.8 | 0.001 | **FAIL** |
| 5 | U9 NY PM session model | QQQ, SPY | 18 | 44.4% | -0.154 | -0.197 | -0.539 to +0.273 | 0.621 | 3.73R | 4 | 0.9 | 0.0 | **FAIL** |
| 6 | U14 Liquidity run continuation | QQQ, SPY | 2458 | 36.9% | -0.189 | -0.298 | -0.259 to -0.117 | 0.754 | 474.31R | 12 | 0.3 | 0.0 | **FAIL** |
| 7 | U1 Sweep + BOS (BOS close) | QQQ, SPY | 236 | 40.3% | -0.251 | -0.320 | -0.456 to -0.066 | 0.602 | 62.37R | 7 | 0.9 | 0.0 | **FAIL** |
| 8 | U6 Session range S/R (30m) | SPY | 77 | 39.0% | -0.265 | -0.339 | -0.537 to +0.018 | 0.619 | 24.77R | 6 | 0.5 | 0.0 | **FAIL** |
| 9 | U2 Sweep + BOS + OB retest | QQQ, SPY | 169 | 36.7% | -0.418 | -0.590 | -0.907 to +0.033 | 0.581 | 90.08R | 10 | 0.5 | 0.0 | **FAIL** |
| 10 | U13 Breaker continuation | QQQ, SPY | 2119 | 36.8% | -0.512 | -0.711 | -1.005 to -0.238 | 0.485 | 1090.56R | 17 | 0.6 | 0.0 | **FAIL** |
| 11 | U3 Sweep + BOS + FVG retest | QQQ, SPY | 53 | 35.8% | -0.577 | -0.737 | -0.988 to -0.145 | 0.393 | 30.58R | 6 | 0.4 | 0.0 | **FAIL** |
| 12 | U4 OB/FVG in discount | QQQ, SPY | 82 | 32.9% | -0.597 | -0.805 | -1.443 to +0.037 | 0.492 | 54.8R | 6 | 0.4 | 0.0 | **FAIL** |
| 13 | U11 BPR return | QQQ, SPY | 1506 | 33.8% | -0.630 | -0.900 | -1.498 to -0.137 | 0.474 | 949.6R | 12 | 0.5 | 0.0 | **FAIL** |
| 14 | U8 Inverse FVG reversal | QQQ, SPY | 1297 | 29.0% | -0.705 | -0.933 | -1.101 to -0.415 | 0.43 | 917.27R | 25 | 0.5 | 0.0 | **FAIL** |
| 15 | U16 HTF draw -> LTF reversal | QQQ, SPY | 938 | 22.5% | -0.862 | -1.157 | -1.420 to -0.473 | 0.424 | 812.19R | 32 | 0.4 | 0.0 | **FAIL** |
| 16 | U19 Asia/London sweep | GLD, QQQ, SPY | 133 | 34.6% | -0.925 | -1.366 | -2.522 to +0.042 | 0.388 | 126.86R | 11 | 0.8 | 0.0 | **FAIL** |
| 17 | U5 Multi-timeframe bias model | QQQ, SPY | 30 | 26.7% | -1.348 | -1.823 | -3.090 to -0.046 | 0.202 | 40.44R | 10 | 0.9 | 0.0 | **FAIL** |
| 18 | U18 AMD + RSI + SMT | SPY | 2 | 0.0% | -1.605 | -1.834 | – to – | – | 3.21R | 2 | 0.2 | 0.0 | **FAIL** |
| 19 | U7 Weekly/daily level sweep (1h) |  | 0 | – | – | – | – to – | – | –R | – | None | – | **FAIL** |

## Which building blocks add edge (ablation, core model, US100 + US500, 5m)

| Change | Trades | Won | Avg R | vs baseline | 95% interval | Verdict |
|---|---|---|---|---|---|---|
| sweep → BOS, entry at the BOS close, no filters (baseline) | 946 | 35.8% | -0.217 | +0.000 | -0.317 to -0.110 | baseline |
| entry: OB near edge | 712 | 30.5% | -0.433 | -0.216 | -0.634 to -0.225 | hurts |
| entry: OB midpoint | 514 | 20.2% | -0.872 | -0.655 | -1.363 to -0.506 | hurts |
| entry: FVG near edge | 255 | 27.5% | -0.476 | -0.258 | -0.821 to -0.064 | hurts |
| entry: FVG midpoint (CE) | 198 | 30.3% | -0.280 | -0.063 | -0.615 to +0.029 | hurts |
| entry: EQ of the leg | 762 | 29.5% | -0.275 | -0.058 | -0.424 to -0.127 | hurts |
| + discount/premium entry | 2 | 0.0% | -1.303 | -1.086 | – to – | hurts |
| + daily bias | 263 | 38.8% | -0.284 | -0.067 | -0.480 to -0.103 | hurts |
| + 4h/1h bias agree | 131 | 34.4% | -0.459 | -0.242 | -0.808 to -0.179 | hurts |
| + SMT (US100 vs US500) | 262 | 37.4% | -0.213 | +0.004 | -0.362 to -0.050 | does nothing measurable |
| + entry windows 09:50-10:10 / 13:50-14:10 | 147 | 38.8% | -0.115 | +0.102 | -0.372 to +0.178 | does nothing measurable |
| + pressure candle at entry | 666 | 35.9% | -0.225 | -0.008 | -0.338 to -0.106 | does nothing measurable |
| + avoid FOMC ±15 min | 944 | 35.7% | -0.219 | -0.002 | -0.316 to -0.112 | does nothing measurable |
| sweep source: session highs/lows only | 487 | 38.0% | -0.155 | +0.062 | -0.282 to -0.019 | does nothing measurable |
| sweep source: PDH/PDL only | 211 | 26.1% | -0.333 | -0.116 | -0.542 to -0.076 | hurts |
| sweep source: 1h/4h swings only | 392 | 35.7% | -0.285 | -0.068 | -0.454 to -0.120 | hurts |
| sweep source: equal highs/lows only | 15 | 33.3% | +0.446 | +0.664 | -1.063 to +2.733 | does nothing measurable |

## Exits and stops (each U; avg R after costs, trades)

| Strategy | as written | 2R | 3R | ATR trail | opposite liquidity | T1-half + BE | 1× ATR stop | 2× ATR stop | 3× ATR stop | other |
|---|---|---|---|---|---|---|---|---|---|---|
| U1 | -0.251 (236) | -0.087 (637) | -0.098 (637) | -0.124 (637) | -0.386 (116) | – | -0.296 (428) | -0.128 (287) | -0.107 (150) | tf_1m: -0.310 (368) |
| U2 | -0.418 (169) | -0.218 (386) | -0.248 (386) | -0.318 (386) | -0.628 (132) | – | -0.192 (218) | -0.131 (155) | -0.117 (96) | entry_ob_mid: -0.668 (108), tf_1m: -0.368 (240) |
| U3 | -0.577 (53) | -0.468 (150) | -0.451 (150) | -0.441 (150) | -0.854 (40) | – | -0.049 (83) | -0.100 (58) | -0.155 (31) | entry_fvg_ce: -0.260 (45), tf_1m: -0.684 (104) |
| U4 | -0.597 (82) | -0.252 (173) | -0.263 (173) | -0.353 (173) | -0.801 (75) | – | -0.192 (92) | -0.228 (73) | -0.120 (45) | tf_1m: -0.142 (122) |
| U5 | -1.348 (30) | -0.324 (121) | -0.309 (121) | -0.374 (121) | -2.070 (15) | – | -0.773 (100) | -0.498 (82) | -0.270 (62) | – |
| U6 | -0.265 (77) | -0.192 (212) | -0.185 (212) | -0.208 (212) | -0.498 (29) | – | -0.056 (37) | -0.331 (2) | – | – |
| U7 | – | +0.063 (175) | +0.059 (175) | +0.069 (175) | – | – | -0.604 (1) | – | – | – |
| U8 | -0.705 (1297) | -0.285 (2142) | -0.295 (2105) | -0.317 (2196) | -0.943 (975) | – | -0.251 (1813) | -0.201 (1277) | -0.174 (843) | tf_1m: -0.825 (1964) |
| U9 | -0.154 (18) | -1.661 (72) | -1.677 (72) | -1.659 (72) | -0.334 (19) | – | -0.529 (33) | -0.446 (32) | -0.462 (26) | entry_5m: -1.090 (55) |
| U10 | -0.131 (1189) | -0.122 (2357) | -0.111 (2319) | -0.122 (2624) | -0.108 (705) | – | -0.343 (1795) | -0.167 (1348) | -0.088 (940) | trade_leader: -0.216 (921) |
| U11 | -0.630 (1506) | -0.467 (2453) | -0.475 (2365) | -0.458 (2587) | -0.191 (1050) | – | -0.467 (1701) | -0.162 (1150) | -0.048 (756) | – |
| U12 | -0.116 (1222) | -0.095 (2204) | -0.083 (2174) | -0.092 (2522) | -0.552 (215) | – | -934029234.804 (1959) | -0.117 (1425) | -0.059 (925) | – |
| U13 | -0.512 (2119) | -0.351 (3729) | -0.343 (3627) | -0.343 (3996) | -0.694 (1283) | – | -0.397 (2601) | -0.106 (1823) | -0.039 (1268) | – |
| U14 | -0.189 (2458) | -0.183 (2526) | -0.172 (2470) | -0.228 (2522) | -0.183 (2526) | – | -0.125 (2193) | -0.054 (1400) | -0.052 (907) | entry_ce: -0.310 (2111), stop_run_start: -0.085 (2408) |
| U15 | -0.151 (8) | -0.295 (73) | -0.306 (73) | -0.269 (73) | -1.476 (3) | – | -0.219 (20) | -0.305 (3) | – | profile_ab: -1.351 (5) |
| U16 | -0.862 (938) | -0.364 (2004) | -0.387 (1984) | -0.400 (2036) | – | -0.692 (1183) | -0.308 (1233) | -0.223 (736) | -0.154 (410) | – |
| U17 | +0.009 (3500) | – | +0.024 (3500) | -0.019 (3500) | -0.096 (667) | -0.085 (2250) | -0.334 (3313) | -0.021 (3492) | +0.023 (3507) | stop_mid: -0.139 (3433) |
| U18 | -1.605 (2) | – | -1.605 (2) | -1.605 (2) | -1.605 (2) | -1.605 (2) | -1.217 (2) | -1.109 (2) | -1.073 (2) | – |
| U19 | -0.925 (133) | -0.233 (456) | -0.213 (453) | -0.301 (483) | -1.258 (86) | – | -1.108 (303) | -0.252 (254) | -0.200 (209) | entry_5m: -0.498 (314) |

The exit and stop columns are whole-sample (in-sample) comparisons: they show sensitivity, and picking from them is a new hypothesis that Phase 3 walk-forwards before anything is believed.

## By market (as written)

| Strategy | QQQ (US100) | SPY (US500) | GLD (GOLD) |
|---|---|---|---|
| U1 | 104 trades, 38.5%, -0.395R | 132 trades, 41.7%, -0.138R | – |
| U2 | 69 trades, 33.3%, -0.848R | 100 trades, 39.0%, -0.122R | – |
| U3 | 25 trades, 36.0%, -0.751R | 28 trades, 35.7%, -0.421R | – |
| U4 | 27 trades, 22.2%, -1.571R | 55 trades, 38.2%, -0.118R | – |
| U5 | 15 trades, 20.0%, -0.374R | 15 trades, 33.3%, -2.322R | – |
| U6 | – | 77 trades, 39.0%, -0.265R | – |
| U7 | – | – | – |
| U8 | 676 trades, 28.0%, -0.750R | 621 trades, 30.1%, -0.654R | – |
| U9 | 9 trades, 33.3%, -0.321R | 9 trades, 55.6%, +0.014R | – |
| U10 | 622 trades, 42.4%, -0.121R | 567 trades, 37.9%, -0.142R | – |
| U11 | 732 trades, 34.6%, -0.165R | 774 trades, 33.1%, -1.069R | – |
| U12 | 597 trades, 45.1%, -0.025R | 625 trades, 43.8%, -0.203R | – |
| U13 | 1055 trades, 37.3%, -0.249R | 1064 trades, 36.4%, -0.772R | – |
| U14 | 1223 trades, 36.5%, -0.165R | 1235 trades, 37.2%, -0.212R | – |
| U15 | 4 trades, 50.0%, +0.209R | 4 trades, 50.0%, -0.511R | – |
| U16 | 477 trades, 20.8%, -1.018R | 461 trades, 24.3%, -0.701R | – |
| U17 | 1755 trades, 46.8%, +0.024R | 1745 trades, 44.5%, -0.006R | – |
| U18 | – | 2 trades, 0.0%, -1.605R | – |
| U19 | 28 trades, 32.1%, -0.201R | 40 trades, 30.0%, -0.343R | 65 trades, 38.5%, -1.596R |

## Why each is not PASS

- U17: 95% interval includes zero; profit factor 1.017 < 1.2; not positive at 1.5x costs; 12-month drawdown p95 27.3% > 10%; deflated Sharpe 0.006 < 0.95
- U12: loses after costs (-0.116R); 95% interval includes zero; profit factor 0.779 < 1.2; not positive at 1.5x costs; 12-month drawdown p95 29.4% > 10%; deflated Sharpe 0.001 < 0.95
- U10: loses after costs (-0.131R); 95% interval includes zero; profit factor 0.785 < 1.2; not positive at 1.5x costs; 12-month drawdown p95 38.5% > 10%; deflated Sharpe 0.0 < 0.95
- U15: loses after costs (-0.151R); 8 trades (< 100); 95% interval includes zero; profit factor 0.85 < 1.2; not positive at 1.5x costs; 12-month drawdown p95 None% > 10%; deflated Sharpe 0.001 < 0.95
- U9: loses after costs (-0.154R); 18 trades (< 100); 95% interval includes zero; profit factor 0.621 < 1.2; not positive at 1.5x costs; 12-month drawdown p95 None% > 10%; deflated Sharpe 0.0 < 0.95
- U14: loses after costs (-0.189R); 95% interval includes zero; profit factor 0.754 < 1.2; not positive at 1.5x costs; 12-month drawdown p95 59.5% > 10%; deflated Sharpe 0.0 < 0.95
- U1: loses after costs (-0.251R); 95% interval includes zero; profit factor 0.602 < 1.2; not positive at 1.5x costs; 12-month drawdown p95 13.8% > 10%; deflated Sharpe 0.0 < 0.95
- U6: loses after costs (-0.265R); 77 trades (< 100); 95% interval includes zero; profit factor 0.619 < 1.2; not positive at 1.5x costs; deflated Sharpe 0.0 < 0.95
- U2: loses after costs (-0.418R); 95% interval includes zero; profit factor 0.581 < 1.2; not positive at 1.5x costs; 12-month drawdown p95 20.8% > 10%; deflated Sharpe 0.0 < 0.95
- U13: loses after costs (-0.512R); 95% interval includes zero; profit factor 0.485 < 1.2; not positive at 1.5x costs; 12-month drawdown p95 268.9% > 10%; deflated Sharpe 0.0 < 0.95
- U3: loses after costs (-0.577R); 53 trades (< 100); 95% interval includes zero; profit factor 0.393 < 1.2; not positive at 1.5x costs; deflated Sharpe 0.0 < 0.95
- U4: loses after costs (-0.597R); 82 trades (< 100); 95% interval includes zero; profit factor 0.492 < 1.2; not positive at 1.5x costs; 12-month drawdown p95 17.5% > 10%; deflated Sharpe 0.0 < 0.95
- U11: loses after costs (-0.630R); 95% interval includes zero; profit factor 0.474 < 1.2; not positive at 1.5x costs; 12-month drawdown p95 341.0% > 10%; deflated Sharpe 0.0 < 0.95
- U8: loses after costs (-0.705R); 95% interval includes zero; profit factor 0.43 < 1.2; not positive at 1.5x costs; 12-month drawdown p95 160.5% > 10%; deflated Sharpe 0.0 < 0.95
- U16: loses after costs (-0.862R); 95% interval includes zero; profit factor 0.424 < 1.2; not positive at 1.5x costs; 12-month drawdown p95 153.0% > 10%; deflated Sharpe 0.0 < 0.95
- U19: loses after costs (-0.925R); 95% interval includes zero; profit factor 0.388 < 1.2; not positive at 1.5x costs; 12-month drawdown p95 101.2% > 10%; deflated Sharpe 0.0 < 0.95
- U5: loses after costs (-1.348R); 30 trades (< 100); 95% interval includes zero; profit factor 0.202 < 1.2; not positive at 1.5x costs; 12-month drawdown p95 12.6% > 10%; deflated Sharpe 0.0 < 0.95
- U18: loses after costs (-1.605R); 2 trades (< 100); 95% interval includes zero; profit factor 0.0 < 1.2; not positive at 1.5x costs; 12-month drawdown p95 None% > 10%; deflated Sharpe 0.0 < 0.95
- U7: no trades

## Phase 3: improvements and hybrids (walk-forward, registry amendment 3)

| Strategy | Walk-forward trades | Won | Avg R | At 1.5x costs | 95% interval | PF | Losing run | Today's pick | Status |
|---|---|---|---|---|---|---|---|---|---|
| H1 U17 + SMT confirmation | 164 | 43.3% | 0.0071 | -0.0245 | -0.2015 to 0.2128 | 1.015 | 11 | r2_atr3 | **PROMISING** |
| H2 U19 + entry windows + daily bias | 0 | –% | – | – | None to None | – | – | sits out | **FAIL** |
| H3 U10 on 15m, FVG entry | 0 | –% | – | – | None to None | – | – | sits out | **FAIL** |
| H4 U12 with the trend | 0 | –% | – | – | None to None | – | – | sits out | **FAIL** |
| U17v2 U17 v2 (exit x stop menu) | 0 | –% | – | – | None to None | – | – | sits out | **FAIL** |

Whole-sample variant tables (in-sample, for sensitivity): `backtests/research/my_strategies.json` → phase3.

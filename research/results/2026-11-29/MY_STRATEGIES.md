# My strategies: the rulebook tested (2026-11-29)

Rules: `docs/strategy-rulebook.md` (yours, unchanged). Pre-registration: `research/registry.md` amendment 2 (readings of vague rules flagged there). Markets: US100 = QQQ, US500 = SPY, GOLD = GLD (Alpaca SIP regular-session bars, 5m from 2020, 1m for the 1m tests). Asia/London levels from futures (mid-2024 on): U15, U16, U19 and the session-source ablation are a **short sample**. FX could not be tested (no intraday FX history). Every result is after Trading 212 costs; 'as written' means no parameter was fitted.

## Plain-English summary

- **0 of 19 pass, 1 are PROMISING, 18 fail** as written (Trading 212 costs, retail fill delay, stop slippage; 346 counted runs). Until a strategy passes and then proves itself in the virtual record, the answer for real money is **no trade**.
- **What in your method works (so far):** U17 15m opening range breakout: 3446 trades, won 45.6%, +0.006R a trade (interval -0.044 to +0.054).
- **What doesn't:** U12 (-0.111R over 1206), U10 (-0.128R over 1175), U15 (-0.151R over 8), U9 (-0.154R over 18), U14 (-0.188R over 2421), U1 (-0.256R over 232), U6 (-0.265R over 77), U2 (-0.455R over 166), U13 (-0.516R over 2084), U3 (-0.532R over 52), U4 (-0.621R over 80), U11 (-0.651R over 1473), U8 (-0.705R over 1273), U16 (-0.858R over 929), U19 (-0.939R over 127), U5 (-1.348R over 30), U18 (-1.605R over 2). No setup met all of its rules (the 2R minimum included): U7.
- **Exits:** a fixed 2R target beat your T1-half-then-breakeven exit on 14 of 14 strategies. **Stops:** a 3× ATR stop beat the sweep-wick stop on 15 of 16 (tight stops pay the spread on every trade).
- **Building blocks** (ablation of the core sweep → BOS model): nothing clearly adds edge. hurts: entry: OB near edge, entry: OB midpoint, entry: FVG near edge, entry: FVG midpoint (CE), entry: EQ of the leg, + discount/premium entry, + daily bias, + 4h/1h bias agree, sweep source: PDH/PDL only, sweep source: 1h/4h swings only.
- **Stop doing:** U12, U10, U14, U1, U2, U13, U11, U8, U16, U19 (losing more than 0.1R a trade over 100+ trades).
- **Focus on:** U17 15m opening range breakout — the only one(s) not losing after costs; its edge is about zero, so as paper trades only, until the forward record says otherwise. Phase 3 below adds H1 (U17 + SMT confirmation).

## Leaderboard: U1-U19 as written

| # | Strategy | Markets | Trades | Won | Avg R | Avg R 1.5x costs | 95% interval | PF | Max DD | Longest losing run | Median hold (h) | Deflated Sharpe | Status |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | U17 15m opening range breakout | QQQ, SPY | 3446 | 45.6% | +0.006 | -0.022 | -0.044 to +0.054 | 1.011 | 55.21R | 14 | 3.6 | 0.004 | **PROMISING** |
| 2 | U12 Fib golden zone + FVG | QQQ, SPY | 1206 | 44.5% | -0.111 | -0.171 | -0.214 to +0.020 | 0.788 | 176.19R | 9 | 0.9 | 0.001 | **FAIL** |
| 3 | U10 SMT divergence | QQQ, SPY | 1175 | 40.3% | -0.128 | -0.197 | -0.247 to -0.024 | 0.791 | 164.55R | 16 | 1.0 | 0.0 | **FAIL** |
| 4 | U15 Power of 3 | QQQ, SPY | 8 | 50.0% | -0.151 | -0.364 | – to – | 0.85 | 4.47R | 2 | 0.8 | 0.001 | **FAIL** |
| 5 | U9 NY PM session model | QQQ, SPY | 18 | 44.4% | -0.154 | -0.197 | -0.539 to +0.273 | 0.621 | 3.73R | 4 | 0.9 | 0.0 | **FAIL** |
| 6 | U14 Liquidity run continuation | QQQ, SPY | 2421 | 36.8% | -0.188 | -0.298 | -0.259 to -0.120 | 0.754 | 462.01R | 12 | 0.3 | 0.0 | **FAIL** |
| 7 | U1 Sweep + BOS (BOS close) | QQQ, SPY | 232 | 40.1% | -0.256 | -0.326 | -0.478 to -0.071 | 0.596 | 60.77R | 6 | 0.9 | 0.0 | **FAIL** |
| 8 | U6 Session range S/R (30m) | SPY | 77 | 39.0% | -0.265 | -0.339 | -0.537 to +0.018 | 0.619 | 24.77R | 6 | 0.5 | 0.0 | **FAIL** |
| 9 | U2 Sweep + BOS + OB retest | QQQ, SPY | 166 | 35.5% | -0.455 | -0.629 | -0.949 to -0.009 | 0.553 | 90.43R | 10 | 0.5 | 0.0 | **FAIL** |
| 10 | U13 Breaker continuation | QQQ, SPY | 2084 | 36.8% | -0.516 | -0.719 | -0.993 to -0.237 | 0.483 | 1082.28R | 17 | 0.6 | 0.0 | **FAIL** |
| 11 | U3 Sweep + BOS + FVG retest | QQQ, SPY | 52 | 36.5% | -0.532 | -0.682 | -0.956 to -0.127 | 0.416 | 27.69R | 5 | 0.4 | 0.0 | **FAIL** |
| 12 | U4 OB/FVG in discount | QQQ, SPY | 80 | 32.5% | -0.621 | -0.826 | -1.457 to +0.022 | 0.469 | 51.91R | 6 | 0.4 | 0.0 | **FAIL** |
| 13 | U11 BPR return | QQQ, SPY | 1473 | 33.8% | -0.651 | -0.926 | -1.549 to -0.163 | 0.46 | 963.67R | 12 | 0.5 | 0.0 | **FAIL** |
| 14 | U8 Inverse FVG reversal | QQQ, SPY | 1273 | 29.1% | -0.705 | -0.935 | -1.098 to -0.415 | 0.433 | 900.32R | 25 | 0.6 | 0.0 | **FAIL** |
| 15 | U16 HTF draw -> LTF reversal | QQQ, SPY | 929 | 22.4% | -0.858 | -1.151 | -1.388 to -0.467 | 0.425 | 800.54R | 32 | 0.4 | 0.0 | **FAIL** |
| 16 | U19 Asia/London sweep | GLD, QQQ, SPY | 127 | 34.6% | -0.939 | -1.398 | -2.596 to +0.078 | 0.393 | 122.95R | 10 | 0.8 | 0.0 | **FAIL** |
| 17 | U5 Multi-timeframe bias model | QQQ, SPY | 30 | 26.7% | -1.348 | -1.823 | -3.090 to -0.046 | 0.202 | 40.44R | 10 | 0.9 | 0.0 | **FAIL** |
| 18 | U18 AMD + RSI + SMT | SPY | 2 | 0.0% | -1.605 | -1.834 | – to – | – | 3.21R | 2 | 0.2 | 0.0 | **FAIL** |
| 19 | U7 Weekly/daily level sweep (1h) |  | 0 | – | – | – | – to – | – | –R | – | None | – | **FAIL** |

## Which building blocks add edge (ablation, core model, US100 + US500, 5m)

| Change | Trades | Won | Avg R | vs baseline | 95% interval | Verdict |
|---|---|---|---|---|---|---|
| sweep → BOS, entry at the BOS close, no filters (baseline) | 933 | 35.8% | -0.216 | -0.000 | -0.318 to -0.110 | baseline |
| entry: OB near edge | 701 | 30.1% | -0.446 | -0.230 | -0.662 to -0.241 | hurts |
| entry: OB midpoint | 508 | 19.9% | -0.885 | -0.668 | -1.407 to -0.512 | hurts |
| entry: FVG near edge | 252 | 27.8% | -0.426 | -0.210 | -0.760 to -0.018 | hurts |
| entry: FVG midpoint (CE) | 196 | 30.1% | -0.281 | -0.065 | -0.632 to +0.041 | hurts |
| entry: EQ of the leg | 748 | 29.3% | -0.282 | -0.066 | -0.432 to -0.130 | hurts |
| + discount/premium entry | 1 | 0.0% | -1.142 | -0.925 | – to – | hurts |
| + daily bias | 258 | 38.8% | -0.286 | -0.070 | -0.488 to -0.111 | hurts |
| + 4h/1h bias agree | 131 | 34.4% | -0.459 | -0.243 | -0.808 to -0.179 | hurts |
| + SMT (US100 vs US500) | 259 | 37.5% | -0.219 | -0.003 | -0.375 to -0.063 | does nothing measurable |
| + entry windows 09:50-10:10 / 13:50-14:10 | 147 | 38.8% | -0.115 | +0.102 | -0.372 to +0.178 | does nothing measurable |
| + pressure candle at entry | 659 | 35.7% | -0.230 | -0.014 | -0.345 to -0.113 | does nothing measurable |
| + avoid FOMC ±15 min | 931 | 35.7% | -0.218 | -0.002 | -0.321 to -0.105 | does nothing measurable |
| sweep source: session highs/lows only | 478 | 37.9% | -0.154 | +0.062 | -0.283 to -0.015 | does nothing measurable |
| sweep source: PDH/PDL only | 209 | 25.8% | -0.334 | -0.117 | -0.548 to -0.072 | hurts |
| sweep source: 1h/4h swings only | 389 | 35.7% | -0.283 | -0.067 | -0.445 to -0.114 | hurts |
| sweep source: equal highs/lows only | 15 | 33.3% | +0.446 | +0.663 | -1.063 to +2.733 | does nothing measurable |

## Exits and stops (each U; avg R after costs, trades)

| Strategy | as written | 2R | 3R | ATR trail | opposite liquidity | T1-half + BE | 1× ATR stop | 2× ATR stop | 3× ATR stop | other |
|---|---|---|---|---|---|---|---|---|---|---|
| U1 | -0.256 (232) | -0.095 (627) | -0.106 (627) | -0.129 (627) | -0.379 (114) | – | -0.311 (422) | -0.131 (284) | -0.108 (148) | tf_1m: -0.305 (359) |
| U2 | -0.455 (166) | -0.240 (380) | -0.271 (380) | -0.336 (380) | -0.672 (129) | – | -0.233 (213) | -0.146 (153) | -0.119 (95) | entry_ob_mid: -0.714 (106), tf_1m: -0.366 (232) |
| U3 | -0.532 (52) | -0.468 (148) | -0.446 (148) | -0.425 (148) | -0.802 (39) | – | -0.108 (81) | -0.100 (58) | -0.155 (31) | entry_fvg_ce: -0.260 (45), tf_1m: -0.665 (100) |
| U4 | -0.621 (80) | -0.269 (169) | -0.283 (169) | -0.370 (169) | -0.822 (73) | – | -0.295 (89) | -0.257 (72) | -0.120 (45) | tf_1m: -0.109 (117) |
| U5 | -1.348 (30) | -0.324 (121) | -0.309 (121) | -0.374 (121) | -2.070 (15) | – | -0.773 (100) | -0.498 (82) | -0.270 (62) | – |
| U6 | -0.265 (77) | -0.197 (211) | -0.190 (211) | -0.214 (211) | -0.498 (29) | – | -0.056 (37) | -0.331 (2) | – | – |
| U7 | – | +0.064 (174) | +0.060 (174) | +0.070 (174) | – | – | -0.604 (1) | – | – | – |
| U8 | -0.705 (1273) | -0.283 (2097) | -0.295 (2060) | -0.317 (2151) | -0.944 (959) | – | -0.245 (1782) | -0.194 (1256) | -0.170 (829) | tf_1m: -0.822 (1927) |
| U9 | -0.154 (18) | -1.731 (70) | -1.734 (70) | -1.719 (70) | -0.334 (19) | – | -0.695 (31) | -0.506 (30) | -0.438 (25) | entry_5m: -1.136 (53) |
| U10 | -0.128 (1175) | -0.122 (2327) | -0.112 (2289) | -0.118 (2592) | -0.107 (698) | – | -0.357 (1775) | -0.165 (1332) | -0.086 (930) | trade_leader: -0.216 (906) |
| U11 | -0.651 (1473) | -0.475 (2398) | -0.483 (2314) | -0.466 (2537) | -0.210 (1025) | – | -0.480 (1665) | -0.166 (1125) | -0.050 (737) | – |
| U12 | -0.111 (1206) | -0.094 (2174) | -0.080 (2145) | -0.090 (2489) | -0.547 (212) | – | -947572900.549 (1931) | -0.114 (1403) | -0.059 (908) | – |
| U13 | -0.516 (2084) | -0.359 (3667) | -0.354 (3567) | -0.353 (3931) | -0.706 (1261) | – | -0.399 (2557) | -0.111 (1794) | -0.042 (1249) | – |
| U14 | -0.188 (2421) | -0.184 (2488) | -0.174 (2433) | -0.227 (2480) | -0.184 (2488) | – | -0.129 (2156) | -0.057 (1373) | -0.050 (887) | entry_ce: -0.308 (2079), stop_run_start: -0.085 (2370) |
| U15 | -0.151 (8) | -0.314 (72) | -0.324 (72) | -0.280 (72) | -1.476 (3) | – | -0.219 (20) | -0.305 (3) | – | profile_ab: -1.351 (5) |
| U16 | -0.858 (929) | -0.358 (1973) | -0.383 (1953) | -0.394 (2004) | – | -0.690 (1170) | -0.312 (1222) | -0.223 (734) | -0.152 (408) | – |
| U17 | +0.006 (3446) | – | +0.021 (3446) | -0.021 (3446) | -0.101 (656) | -0.087 (2210) | -0.333 (3262) | -0.021 (3438) | +0.019 (3453) | stop_mid: -0.143 (3379) |
| U18 | -1.605 (2) | – | -1.605 (2) | -1.605 (2) | -1.605 (2) | -1.605 (2) | -1.217 (2) | -1.109 (2) | -1.073 (2) | – |
| U19 | -0.939 (127) | -0.264 (438) | -0.240 (435) | -0.310 (462) | -1.315 (83) | – | -1.206 (289) | -0.303 (242) | -0.236 (200) | entry_5m: -0.487 (297) |

The exit and stop columns are whole-sample (in-sample) comparisons: they show sensitivity, and picking from them is a new hypothesis that Phase 3 walk-forwards before anything is believed.

## By market (as written)

| Strategy | QQQ (US100) | SPY (US500) | GLD (GOLD) |
|---|---|---|---|
| U1 | 102 trades, 39.2%, -0.387R | 130 trades, 40.8%, -0.154R | – |
| U2 | 68 trades, 32.4%, -0.866R | 98 trades, 37.8%, -0.169R | – |
| U3 | 24 trades, 37.5%, -0.662R | 28 trades, 35.7%, -0.421R | – |
| U4 | 26 trades, 23.1%, -1.520R | 54 trades, 37.0%, -0.188R | – |
| U5 | 15 trades, 20.0%, -0.374R | 15 trades, 33.3%, -2.322R | – |
| U6 | – | 77 trades, 39.0%, -0.265R | – |
| U7 | – | – | – |
| U8 | 664 trades, 28.0%, -0.752R | 609 trades, 30.4%, -0.653R | – |
| U9 | 9 trades, 33.3%, -0.321R | 9 trades, 55.6%, +0.014R | – |
| U10 | 614 trades, 42.3%, -0.114R | 561 trades, 38.0%, -0.142R | – |
| U11 | 711 trades, 34.5%, -0.198R | 762 trades, 33.2%, -1.074R | – |
| U12 | 587 trades, 45.1%, -0.020R | 619 trades, 43.9%, -0.198R | – |
| U13 | 1040 trades, 37.5%, -0.245R | 1044 trades, 36.1%, -0.787R | – |
| U14 | 1205 trades, 36.6%, -0.162R | 1216 trades, 37.0%, -0.215R | – |
| U15 | 4 trades, 50.0%, +0.209R | 4 trades, 50.0%, -0.511R | – |
| U16 | 475 trades, 20.8%, -1.014R | 454 trades, 24.0%, -0.695R | – |
| U17 | 1728 trades, 46.7%, +0.021R | 1718 trades, 44.4%, -0.010R | – |
| U18 | – | 2 trades, 0.0%, -1.605R | – |
| U19 | 25 trades, 36.0%, -0.090R | 38 trades, 28.9%, -0.334R | 64 trades, 37.5%, -1.630R |

## Why each is not PASS

- U17: 95% interval includes zero; profit factor 1.011 < 1.2; not positive at 1.5x costs; 12-month drawdown p95 28.0% > 10%; deflated Sharpe 0.004 < 0.95
- U12: loses after costs (-0.111R); 95% interval includes zero; profit factor 0.788 < 1.2; not positive at 1.5x costs; 12-month drawdown p95 29.5% > 10%; deflated Sharpe 0.001 < 0.95
- U10: loses after costs (-0.128R); 95% interval includes zero; profit factor 0.791 < 1.2; not positive at 1.5x costs; 12-month drawdown p95 38.2% > 10%; deflated Sharpe 0.0 < 0.95
- U15: loses after costs (-0.151R); 8 trades (< 100); 95% interval includes zero; profit factor 0.85 < 1.2; not positive at 1.5x costs; 12-month drawdown p95 None% > 10%; deflated Sharpe 0.001 < 0.95
- U9: loses after costs (-0.154R); 18 trades (< 100); 95% interval includes zero; profit factor 0.621 < 1.2; not positive at 1.5x costs; 12-month drawdown p95 None% > 10%; deflated Sharpe 0.0 < 0.95
- U14: loses after costs (-0.188R); 95% interval includes zero; profit factor 0.754 < 1.2; not positive at 1.5x costs; 12-month drawdown p95 59.1% > 10%; deflated Sharpe 0.0 < 0.95
- U1: loses after costs (-0.256R); 95% interval includes zero; profit factor 0.596 < 1.2; not positive at 1.5x costs; 12-month drawdown p95 13.9% > 10%; deflated Sharpe 0.0 < 0.95
- U6: loses after costs (-0.265R); 77 trades (< 100); 95% interval includes zero; profit factor 0.619 < 1.2; not positive at 1.5x costs; deflated Sharpe 0.0 < 0.95
- U2: loses after costs (-0.455R); 95% interval includes zero; profit factor 0.553 < 1.2; not positive at 1.5x costs; 12-month drawdown p95 21.2% > 10%; deflated Sharpe 0.0 < 0.95
- U13: loses after costs (-0.516R); 95% interval includes zero; profit factor 0.483 < 1.2; not positive at 1.5x costs; 12-month drawdown p95 273.3% > 10%; deflated Sharpe 0.0 < 0.95
- U3: loses after costs (-0.532R); 52 trades (< 100); 95% interval includes zero; profit factor 0.416 < 1.2; not positive at 1.5x costs; deflated Sharpe 0.0 < 0.95
- U4: loses after costs (-0.621R); 80 trades (< 100); 95% interval includes zero; profit factor 0.469 < 1.2; not positive at 1.5x costs; 12-month drawdown p95 17.8% > 10%; deflated Sharpe 0.0 < 0.95
- U11: loses after costs (-0.651R); 95% interval includes zero; profit factor 0.46 < 1.2; not positive at 1.5x costs; 12-month drawdown p95 341.0% > 10%; deflated Sharpe 0.0 < 0.95
- U8: loses after costs (-0.705R); 95% interval includes zero; profit factor 0.433 < 1.2; not positive at 1.5x costs; 12-month drawdown p95 158.2% > 10%; deflated Sharpe 0.0 < 0.95
- U16: loses after costs (-0.858R); 95% interval includes zero; profit factor 0.425 < 1.2; not positive at 1.5x costs; 12-month drawdown p95 151.9% > 10%; deflated Sharpe 0.0 < 0.95
- U19: loses after costs (-0.939R); 95% interval includes zero; profit factor 0.393 < 1.2; not positive at 1.5x costs; 12-month drawdown p95 100.5% > 10%; deflated Sharpe 0.0 < 0.95
- U5: loses after costs (-1.348R); 30 trades (< 100); 95% interval includes zero; profit factor 0.202 < 1.2; not positive at 1.5x costs; 12-month drawdown p95 12.6% > 10%; deflated Sharpe 0.0 < 0.95
- U18: loses after costs (-1.605R); 2 trades (< 100); 95% interval includes zero; profit factor 0.0 < 1.2; not positive at 1.5x costs; 12-month drawdown p95 None% > 10%; deflated Sharpe 0.0 < 0.95
- U7: no trades

## Phase 3: improvements and hybrids (walk-forward, registry amendment 3)

| Strategy | Walk-forward trades | Won | Avg R | At 1.5x costs | 95% interval | PF | Losing run | Today's pick | Status |
|---|---|---|---|---|---|---|---|---|---|
| H1 U17 + SMT confirmation | 164 | 43.3% | 0.0071 | -0.0245 | -0.2015 to 0.2128 | 1.015 | 11 | sits out | **PROMISING** |
| H2 U19 + entry windows + daily bias | 0 | –% | – | – | None to None | – | – | sits out | **FAIL** |
| H3 U10 on 15m, FVG entry | 0 | –% | – | – | None to None | – | – | sits out | **FAIL** |
| H4 U12 with the trend | 0 | –% | – | – | None to None | – | – | sits out | **FAIL** |
| U17v2 U17 v2 (exit x stop menu) | 0 | –% | – | – | None to None | – | – | sits out | **FAIL** |

Whole-sample variant tables (in-sample, for sensitivity): `backtests/research/my_strategies.json` → phase3.

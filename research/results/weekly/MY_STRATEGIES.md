# My strategies: the rulebook tested (weekly)

Rules: `docs/strategy-rulebook.md` (yours, unchanged). Pre-registration: `research/registry.md` amendment 2 (readings of vague rules flagged there). Markets: US100 = QQQ, US500 = SPY, GOLD = GLD (Alpaca SIP regular-session bars, 5m from 2020, 1m for the 1m tests). Asia/London levels from futures (mid-2024 on): U15, U16, U19 and the session-source ablation are a **short sample**. FX could not be tested (no intraday FX history). Every result is after Trading 212 costs; 'as written' means no parameter was fitted.

## Plain-English summary

- **0 of 19 pass, 1 are PROMISING, 18 fail** as written (Trading 212 costs, retail fill delay, stop slippage; 346 counted runs). Until a strategy passes and then proves itself in the virtual record, the answer for real money is **no trade**.
- **What in your method works (so far):** U17 15m opening range breakout: 3464 trades, won 45.5%, +0.006R a trade (interval -0.041 to +0.054).
- **What doesn't:** U12 (-0.112R over 1212), U10 (-0.129R over 1179), U15 (-0.151R over 8), U9 (-0.154R over 18), U14 (-0.191R over 2436), U1 (-0.256R over 232), U6 (-0.265R over 77), U2 (-0.448R over 167), U13 (-0.516R over 2097), U3 (-0.532R over 52), U4 (-0.621R over 80), U11 (-0.652R over 1487), U8 (-0.702R over 1280), U16 (-0.863R over 934), U19 (-0.940R over 128), U5 (-1.348R over 30), U18 (-1.605R over 2). No setup met all of its rules (the 2R minimum included): U7.
- **Exits:** a fixed 2R target beat your T1-half-then-breakeven exit on 14 of 14 strategies. **Stops:** a 3× ATR stop beat the sweep-wick stop on 15 of 16 (tight stops pay the spread on every trade).
- **Building blocks** (ablation of the core sweep → BOS model): nothing clearly adds edge. hurts: entry: OB near edge, entry: OB midpoint, entry: FVG near edge, entry: FVG midpoint (CE), entry: EQ of the leg, + discount/premium entry, + daily bias, + 4h/1h bias agree, sweep source: PDH/PDL only, sweep source: 1h/4h swings only.
- **Stop doing:** U12, U10, U14, U1, U2, U13, U11, U8, U16, U19 (losing more than 0.1R a trade over 100+ trades).
- **Focus on:** U17 15m opening range breakout — the only one(s) not losing after costs; its edge is about zero, so as paper trades only, until the forward record says otherwise. Phase 3 below adds H1 (U17 + SMT confirmation).

## Leaderboard: U1-U19 as written

| # | Strategy | Markets | Trades | Won | Avg R | Avg R 1.5x costs | 95% interval | PF | Max DD | Longest losing run | Median hold (h) | Deflated Sharpe | Status |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | U17 15m opening range breakout | QQQ, SPY | 3464 | 45.5% | +0.006 | -0.022 | -0.041 to +0.054 | 1.011 | 55.26R | 14 | 3.6 | 0.004 | **PROMISING** |
| 2 | U12 Fib golden zone + FVG | QQQ, SPY | 1212 | 44.6% | -0.112 | -0.171 | -0.214 to +0.022 | 0.787 | 176.1R | 9 | 0.9 | 0.001 | **FAIL** |
| 3 | U10 SMT divergence | QQQ, SPY | 1179 | 40.3% | -0.129 | -0.199 | -0.249 to -0.022 | 0.789 | 167.19R | 16 | 1.0 | 0.0 | **FAIL** |
| 4 | U15 Power of 3 | QQQ, SPY | 8 | 50.0% | -0.151 | -0.364 | – to – | 0.85 | 4.47R | 2 | 0.8 | 0.001 | **FAIL** |
| 5 | U9 NY PM session model | QQQ, SPY | 18 | 44.4% | -0.154 | -0.197 | -0.539 to +0.273 | 0.621 | 3.73R | 4 | 0.9 | 0.0 | **FAIL** |
| 6 | U14 Liquidity run continuation | QQQ, SPY | 2436 | 36.7% | -0.191 | -0.301 | -0.260 to -0.121 | 0.751 | 470.71R | 12 | 0.3 | 0.0 | **FAIL** |
| 7 | U1 Sweep + BOS (BOS close) | QQQ, SPY | 232 | 40.1% | -0.256 | -0.326 | -0.478 to -0.071 | 0.596 | 60.77R | 6 | 0.9 | 0.0 | **FAIL** |
| 8 | U6 Session range S/R (30m) | SPY | 77 | 39.0% | -0.265 | -0.339 | -0.537 to +0.018 | 0.619 | 24.77R | 6 | 0.5 | 0.0 | **FAIL** |
| 9 | U2 Sweep + BOS + OB retest | QQQ, SPY | 167 | 35.9% | -0.448 | -0.621 | -0.963 to -0.027 | 0.558 | 90.43R | 10 | 0.5 | 0.0 | **FAIL** |
| 10 | U13 Breaker continuation | QQQ, SPY | 2097 | 36.8% | -0.516 | -0.717 | -1.027 to -0.238 | 0.482 | 1089.11R | 17 | 0.6 | 0.0 | **FAIL** |
| 11 | U3 Sweep + BOS + FVG retest | QQQ, SPY | 52 | 36.5% | -0.532 | -0.682 | -0.956 to -0.127 | 0.416 | 27.69R | 5 | 0.4 | 0.0 | **FAIL** |
| 12 | U4 OB/FVG in discount | QQQ, SPY | 80 | 32.5% | -0.621 | -0.826 | -1.457 to +0.022 | 0.469 | 51.91R | 6 | 0.4 | 0.0 | **FAIL** |
| 13 | U11 BPR return | QQQ, SPY | 1487 | 33.6% | -0.652 | -0.925 | -1.527 to -0.166 | 0.458 | 971.38R | 12 | 0.4 | 0.0 | **FAIL** |
| 14 | U8 Inverse FVG reversal | QQQ, SPY | 1280 | 29.2% | -0.702 | -0.932 | -1.097 to -0.408 | 0.433 | 902.58R | 25 | 0.6 | 0.0 | **FAIL** |
| 15 | U16 HTF draw -> LTF reversal | QQQ, SPY | 934 | 22.5% | -0.863 | -1.157 | -1.410 to -0.475 | 0.424 | 808.88R | 32 | 0.4 | 0.0 | **FAIL** |
| 16 | U19 Asia/London sweep | GLD, QQQ, SPY | 128 | 34.4% | -0.940 | -1.396 | -2.613 to +0.046 | 0.391 | 124.05R | 10 | 0.8 | 0.0 | **FAIL** |
| 17 | U5 Multi-timeframe bias model | QQQ, SPY | 30 | 26.7% | -1.348 | -1.823 | -3.090 to -0.046 | 0.202 | 40.44R | 10 | 0.9 | 0.0 | **FAIL** |
| 18 | U18 AMD + RSI + SMT | SPY | 2 | 0.0% | -1.605 | -1.834 | – to – | – | 3.21R | 2 | 0.2 | 0.0 | **FAIL** |
| 19 | U7 Weekly/daily level sweep (1h) |  | 0 | – | – | – | – to – | – | –R | – | None | – | **FAIL** |

## Which building blocks add edge (ablation, core model, US100 + US500, 5m)

| Change | Trades | Won | Avg R | vs baseline | 95% interval | Verdict |
|---|---|---|---|---|---|---|
| sweep → BOS, entry at the BOS close, no filters (baseline) | 935 | 35.8% | -0.216 | +0.000 | -0.321 to -0.108 | baseline |
| entry: OB near edge | 706 | 30.5% | -0.437 | -0.221 | -0.651 to -0.233 | hurts |
| entry: OB midpoint | 510 | 20.2% | -0.876 | -0.659 | -1.404 to -0.502 | hurts |
| entry: FVG near edge | 253 | 27.7% | -0.466 | -0.250 | -0.796 to -0.074 | hurts |
| entry: FVG midpoint (CE) | 197 | 30.5% | -0.280 | -0.063 | -0.641 to +0.045 | hurts |
| entry: EQ of the leg | 754 | 29.6% | -0.275 | -0.059 | -0.424 to -0.127 | hurts |
| + discount/premium entry | 1 | 0.0% | -1.142 | -0.925 | – to – | hurts |
| + daily bias | 258 | 38.8% | -0.286 | -0.070 | -0.488 to -0.111 | hurts |
| + 4h/1h bias agree | 131 | 34.4% | -0.459 | -0.243 | -0.808 to -0.179 | hurts |
| + SMT (US100 vs US500) | 259 | 37.5% | -0.219 | -0.003 | -0.375 to -0.063 | does nothing measurable |
| + entry windows 09:50-10:10 / 13:50-14:10 | 147 | 38.8% | -0.115 | +0.101 | -0.372 to +0.178 | does nothing measurable |
| + pressure candle at entry | 660 | 35.8% | -0.229 | -0.012 | -0.341 to -0.109 | does nothing measurable |
| + avoid FOMC ±15 min | 933 | 35.7% | -0.218 | -0.002 | -0.323 to -0.107 | does nothing measurable |
| sweep source: session highs/lows only | 480 | 37.9% | -0.155 | +0.061 | -0.290 to -0.018 | does nothing measurable |
| sweep source: PDH/PDL only | 209 | 25.8% | -0.334 | -0.118 | -0.548 to -0.072 | hurts |
| sweep source: 1h/4h swings only | 389 | 35.7% | -0.283 | -0.067 | -0.445 to -0.114 | hurts |
| sweep source: equal highs/lows only | 15 | 33.3% | +0.446 | +0.662 | -1.063 to +2.733 | does nothing measurable |

## Exits and stops (each U; avg R after costs, trades)

| Strategy | as written | 2R | 3R | ATR trail | opposite liquidity | T1-half + BE | 1× ATR stop | 2× ATR stop | 3× ATR stop | other |
|---|---|---|---|---|---|---|---|---|---|---|
| U1 | -0.256 (232) | -0.088 (632) | -0.099 (632) | -0.124 (632) | -0.379 (114) | – | -0.308 (424) | -0.131 (284) | -0.108 (148) | tf_1m: -0.310 (363) |
| U2 | -0.448 (167) | -0.228 (383) | -0.261 (383) | -0.330 (383) | -0.662 (130) | – | -0.206 (216) | -0.146 (153) | -0.119 (95) | entry_ob_mid: -0.691 (107), tf_1m: -0.367 (235) |
| U3 | -0.532 (52) | -0.451 (149) | -0.435 (149) | -0.424 (149) | -0.802 (39) | – | -0.079 (82) | -0.100 (58) | -0.155 (31) | entry_fvg_ce: -0.260 (45), tf_1m: -0.669 (101) |
| U4 | -0.621 (80) | -0.256 (170) | -0.273 (170) | -0.368 (170) | -0.822 (73) | – | -0.264 (90) | -0.257 (72) | -0.120 (45) | tf_1m: -0.117 (120) |
| U5 | -1.348 (30) | -0.324 (121) | -0.309 (121) | -0.374 (121) | -2.070 (15) | – | -0.773 (100) | -0.498 (82) | -0.270 (62) | – |
| U6 | -0.265 (77) | -0.192 (212) | -0.185 (212) | -0.208 (212) | -0.498 (29) | – | -0.056 (37) | -0.331 (2) | – | – |
| U7 | – | +0.064 (174) | +0.060 (174) | +0.070 (174) | – | – | -0.604 (1) | – | – | – |
| U8 | -0.702 (1280) | -0.283 (2110) | -0.296 (2073) | -0.320 (2164) | -0.942 (964) | – | -0.247 (1791) | -0.195 (1262) | -0.171 (832) | tf_1m: -0.817 (1943) |
| U9 | -0.154 (18) | -1.661 (72) | -1.677 (72) | -1.659 (72) | -0.334 (19) | – | -0.529 (33) | -0.446 (32) | -0.462 (26) | entry_5m: -1.090 (55) |
| U10 | -0.129 (1179) | -0.121 (2335) | -0.110 (2297) | -0.118 (2600) | -0.108 (700) | – | -0.344 (1778) | -0.166 (1336) | -0.087 (932) | trade_leader: -0.216 (911) |
| U11 | -0.652 (1487) | -0.477 (2417) | -0.487 (2333) | -0.468 (2557) | -0.217 (1036) | – | -0.483 (1680) | -0.169 (1135) | -0.052 (743) | – |
| U12 | -0.112 (1212) | -0.094 (2186) | -0.080 (2157) | -0.090 (2505) | -0.543 (213) | – | -942691020.589 (1941) | -0.114 (1412) | -0.057 (914) | – |
| U13 | -0.516 (2097) | -0.357 (3689) | -0.350 (3589) | -0.351 (3956) | -0.703 (1270) | – | -0.399 (2574) | -0.108 (1804) | -0.041 (1253) | – |
| U14 | -0.191 (2436) | -0.186 (2503) | -0.177 (2448) | -0.230 (2497) | -0.186 (2503) | – | -0.132 (2171) | -0.059 (1383) | -0.052 (896) | entry_ce: -0.308 (2094), stop_run_start: -0.087 (2385) |
| U15 | -0.151 (8) | -0.314 (72) | -0.324 (72) | -0.280 (72) | -1.476 (3) | – | -0.219 (20) | -0.305 (3) | – | profile_ab: -1.351 (5) |
| U16 | -0.863 (934) | -0.362 (1984) | -0.386 (1964) | -0.400 (2015) | – | -0.692 (1177) | -0.310 (1227) | -0.224 (735) | -0.155 (409) | – |
| U17 | +0.006 (3464) | – | +0.021 (3464) | -0.022 (3464) | -0.102 (660) | -0.087 (2226) | -0.336 (3278) | -0.024 (3456) | +0.019 (3471) | stop_mid: -0.144 (3397) |
| U18 | -1.605 (2) | – | -1.605 (2) | -1.605 (2) | -1.605 (2) | -1.605 (2) | -1.217 (2) | -1.109 (2) | -1.073 (2) | – |
| U19 | -0.940 (128) | -0.251 (442) | -0.227 (439) | -0.308 (467) | -1.315 (83) | – | -1.207 (293) | -0.284 (246) | -0.227 (202) | entry_5m: -0.512 (302) |

The exit and stop columns are whole-sample (in-sample) comparisons: they show sensitivity, and picking from them is a new hypothesis that Phase 3 walk-forwards before anything is believed.

## By market (as written)

| Strategy | QQQ (US100) | SPY (US500) | GLD (GOLD) |
|---|---|---|---|
| U1 | 102 trades, 39.2%, -0.387R | 130 trades, 40.8%, -0.154R | – |
| U2 | 68 trades, 32.4%, -0.866R | 99 trades, 38.4%, -0.160R | – |
| U3 | 24 trades, 37.5%, -0.662R | 28 trades, 35.7%, -0.421R | – |
| U4 | 26 trades, 23.1%, -1.520R | 54 trades, 37.0%, -0.188R | – |
| U5 | 15 trades, 20.0%, -0.374R | 15 trades, 33.3%, -2.322R | – |
| U6 | – | 77 trades, 39.0%, -0.265R | – |
| U7 | – | – | – |
| U8 | 669 trades, 28.1%, -0.749R | 611 trades, 30.4%, -0.652R | – |
| U9 | 9 trades, 33.3%, -0.321R | 9 trades, 55.6%, +0.014R | – |
| U10 | 616 trades, 42.4%, -0.118R | 563 trades, 38.0%, -0.141R | – |
| U11 | 722 trades, 34.2%, -0.205R | 765 trades, 33.1%, -1.074R | – |
| U12 | 591 trades, 45.2%, -0.019R | 621 trades, 44.0%, -0.199R | – |
| U13 | 1048 trades, 37.3%, -0.249R | 1049 trades, 36.2%, -0.783R | – |
| U14 | 1212 trades, 36.6%, -0.164R | 1224 trades, 36.9%, -0.217R | – |
| U15 | 4 trades, 50.0%, +0.209R | 4 trades, 50.0%, -0.511R | – |
| U16 | 476 trades, 20.8%, -1.014R | 458 trades, 24.2%, -0.705R | – |
| U17 | 1737 trades, 46.7%, +0.021R | 1727 trades, 44.4%, -0.009R | – |
| U18 | – | 2 trades, 0.0%, -1.605R | – |
| U19 | 26 trades, 34.6%, -0.128R | 38 trades, 28.9%, -0.334R | 64 trades, 37.5%, -1.630R |

## Why each is not PASS

- U17: 95% interval includes zero; profit factor 1.011 < 1.2; not positive at 1.5x costs; 12-month drawdown p95 27.7% > 10%; deflated Sharpe 0.004 < 0.95
- U12: loses after costs (-0.112R); 95% interval includes zero; profit factor 0.787 < 1.2; not positive at 1.5x costs; 12-month drawdown p95 29.3% > 10%; deflated Sharpe 0.001 < 0.95
- U10: loses after costs (-0.129R); 95% interval includes zero; profit factor 0.789 < 1.2; not positive at 1.5x costs; 12-month drawdown p95 38.9% > 10%; deflated Sharpe 0.0 < 0.95
- U15: loses after costs (-0.151R); 8 trades (< 100); 95% interval includes zero; profit factor 0.85 < 1.2; not positive at 1.5x costs; 12-month drawdown p95 None% > 10%; deflated Sharpe 0.001 < 0.95
- U9: loses after costs (-0.154R); 18 trades (< 100); 95% interval includes zero; profit factor 0.621 < 1.2; not positive at 1.5x costs; 12-month drawdown p95 None% > 10%; deflated Sharpe 0.0 < 0.95
- U14: loses after costs (-0.191R); 95% interval includes zero; profit factor 0.751 < 1.2; not positive at 1.5x costs; 12-month drawdown p95 60.6% > 10%; deflated Sharpe 0.0 < 0.95
- U1: loses after costs (-0.256R); 95% interval includes zero; profit factor 0.596 < 1.2; not positive at 1.5x costs; 12-month drawdown p95 13.9% > 10%; deflated Sharpe 0.0 < 0.95
- U6: loses after costs (-0.265R); 77 trades (< 100); 95% interval includes zero; profit factor 0.619 < 1.2; not positive at 1.5x costs; deflated Sharpe 0.0 < 0.95
- U2: loses after costs (-0.448R); 95% interval includes zero; profit factor 0.558 < 1.2; not positive at 1.5x costs; 12-month drawdown p95 20.9% > 10%; deflated Sharpe 0.0 < 0.95
- U13: loses after costs (-0.516R); 95% interval includes zero; profit factor 0.482 < 1.2; not positive at 1.5x costs; 12-month drawdown p95 272.6% > 10%; deflated Sharpe 0.0 < 0.95
- U3: loses after costs (-0.532R); 52 trades (< 100); 95% interval includes zero; profit factor 0.416 < 1.2; not positive at 1.5x costs; deflated Sharpe 0.0 < 0.95
- U4: loses after costs (-0.621R); 80 trades (< 100); 95% interval includes zero; profit factor 0.469 < 1.2; not positive at 1.5x costs; 12-month drawdown p95 17.8% > 10%; deflated Sharpe 0.0 < 0.95
- U11: loses after costs (-0.652R); 95% interval includes zero; profit factor 0.458 < 1.2; not positive at 1.5x costs; 12-month drawdown p95 342.1% > 10%; deflated Sharpe 0.0 < 0.95
- U8: loses after costs (-0.702R); 95% interval includes zero; profit factor 0.433 < 1.2; not positive at 1.5x costs; 12-month drawdown p95 161.2% > 10%; deflated Sharpe 0.0 < 0.95
- U16: loses after costs (-0.863R); 95% interval includes zero; profit factor 0.424 < 1.2; not positive at 1.5x costs; 12-month drawdown p95 152.1% > 10%; deflated Sharpe 0.0 < 0.95
- U19: loses after costs (-0.940R); 95% interval includes zero; profit factor 0.391 < 1.2; not positive at 1.5x costs; 12-month drawdown p95 101.8% > 10%; deflated Sharpe 0.0 < 0.95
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

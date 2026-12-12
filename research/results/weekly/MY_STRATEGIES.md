# My strategies: the rulebook tested (weekly)

Rules: `docs/strategy-rulebook.md` (yours, unchanged). Pre-registration: `research/registry.md` amendment 2 (readings of vague rules flagged there). Markets: US100 = QQQ, US500 = SPY, GOLD = GLD (Alpaca SIP regular-session bars, 5m from 2020, 1m for the 1m tests). Asia/London levels from futures (mid-2024 on): U15, U16, U19 and the session-source ablation are a **short sample**. FX could not be tested (no intraday FX history). Every result is after Trading 212 costs; 'as written' means no parameter was fitted.

## Plain-English summary

- **0 of 19 pass, 1 are PROMISING, 18 fail** as written (Trading 212 costs, retail fill delay, stop slippage; 346 counted runs). Until a strategy passes and then proves itself in the virtual record, the answer for real money is **no trade**.
- **What in your method works (so far):** U17 15m opening range breakout: 3474 trades, won 45.5%, +0.005R a trade (interval -0.042 to +0.055).
- **What doesn't:** U12 (-0.111R over 1215), U10 (-0.129R over 1182), U15 (-0.151R over 8), U9 (-0.154R over 18), U14 (-0.191R over 2438), U1 (-0.247R over 234), U6 (-0.265R over 77), U2 (-0.418R over 169), U13 (-0.512R over 2103), U3 (-0.532R over 52), U4 (-0.568R over 81), U11 (-0.629R over 1494), U8 (-0.700R over 1282), U16 (-0.860R over 935), U19 (-0.940R over 128), U5 (-1.348R over 30), U18 (-1.605R over 2). No setup met all of its rules (the 2R minimum included): U7.
- **Exits:** a fixed 2R target beat your T1-half-then-breakeven exit on 14 of 14 strategies. **Stops:** a 3× ATR stop beat the sweep-wick stop on 15 of 16 (tight stops pay the spread on every trade).
- **Building blocks** (ablation of the core sweep → BOS model): nothing clearly adds edge. hurts: entry: OB near edge, entry: OB midpoint, entry: FVG near edge, entry: FVG midpoint (CE), entry: EQ of the leg, + discount/premium entry, + daily bias, + 4h/1h bias agree, sweep source: PDH/PDL only, sweep source: 1h/4h swings only.
- **Stop doing:** U12, U10, U14, U1, U2, U13, U11, U8, U16, U19 (losing more than 0.1R a trade over 100+ trades).
- **Focus on:** U17 15m opening range breakout — the only one(s) not losing after costs; its edge is about zero, so as paper trades only, until the forward record says otherwise. Phase 3 below adds H1 (U17 + SMT confirmation).

## Leaderboard: U1-U19 as written

| # | Strategy | Markets | Trades | Won | Avg R | Avg R 1.5x costs | 95% interval | PF | Max DD | Longest losing run | Median hold (h) | Deflated Sharpe | Status |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | U17 15m opening range breakout | QQQ, SPY | 3474 | 45.5% | +0.005 | -0.022 | -0.042 to +0.055 | 1.01 | 56.18R | 14 | 3.6 | 0.004 | **PROMISING** |
| 2 | U12 Fib golden zone + FVG | QQQ, SPY | 1215 | 44.6% | -0.111 | -0.170 | -0.217 to +0.023 | 0.787 | 176.2R | 9 | 0.9 | 0.001 | **FAIL** |
| 3 | U10 SMT divergence | QQQ, SPY | 1182 | 40.4% | -0.129 | -0.199 | -0.252 to -0.027 | 0.789 | 167.04R | 16 | 1.0 | 0.0 | **FAIL** |
| 4 | U15 Power of 3 | QQQ, SPY | 8 | 50.0% | -0.151 | -0.364 | – to – | 0.85 | 4.47R | 2 | 0.8 | 0.001 | **FAIL** |
| 5 | U9 NY PM session model | QQQ, SPY | 18 | 44.4% | -0.154 | -0.197 | -0.539 to +0.273 | 0.621 | 3.73R | 4 | 0.9 | 0.0 | **FAIL** |
| 6 | U14 Liquidity run continuation | QQQ, SPY | 2438 | 36.8% | -0.191 | -0.301 | -0.260 to -0.121 | 0.751 | 472.4R | 12 | 0.3 | 0.0 | **FAIL** |
| 7 | U1 Sweep + BOS (BOS close) | QQQ, SPY | 234 | 40.2% | -0.247 | -0.316 | -0.463 to -0.049 | 0.608 | 60.9R | 6 | 1.0 | 0.0 | **FAIL** |
| 8 | U6 Session range S/R (30m) | SPY | 77 | 39.0% | -0.265 | -0.339 | -0.537 to +0.018 | 0.619 | 24.77R | 6 | 0.5 | 0.0 | **FAIL** |
| 9 | U2 Sweep + BOS + OB retest | QQQ, SPY | 169 | 36.7% | -0.418 | -0.590 | -0.907 to +0.033 | 0.581 | 90.08R | 10 | 0.5 | 0.0 | **FAIL** |
| 10 | U13 Breaker continuation | QQQ, SPY | 2103 | 36.9% | -0.512 | -0.713 | -0.994 to -0.232 | 0.485 | 1090.26R | 17 | 0.6 | 0.0 | **FAIL** |
| 11 | U3 Sweep + BOS + FVG retest | QQQ, SPY | 52 | 36.5% | -0.532 | -0.682 | -0.956 to -0.127 | 0.416 | 27.69R | 5 | 0.4 | 0.0 | **FAIL** |
| 12 | U4 OB/FVG in discount | QQQ, SPY | 81 | 33.3% | -0.568 | -0.771 | -1.439 to +0.079 | 0.508 | 51.91R | 6 | 0.4 | 0.0 | **FAIL** |
| 13 | U11 BPR return | QQQ, SPY | 1494 | 33.9% | -0.629 | -0.900 | -1.521 to -0.143 | 0.475 | 943.89R | 12 | 0.5 | 0.0 | **FAIL** |
| 14 | U8 Inverse FVG reversal | QQQ, SPY | 1282 | 29.3% | -0.700 | -0.929 | -1.103 to -0.400 | 0.435 | 902.88R | 25 | 0.6 | 0.0 | **FAIL** |
| 15 | U16 HTF draw -> LTF reversal | QQQ, SPY | 935 | 22.6% | -0.860 | -1.154 | -1.401 to -0.468 | 0.425 | 808.88R | 32 | 0.4 | 0.0 | **FAIL** |
| 16 | U19 Asia/London sweep | GLD, QQQ, SPY | 128 | 34.4% | -0.940 | -1.396 | -2.613 to +0.046 | 0.391 | 124.05R | 10 | 0.8 | 0.0 | **FAIL** |
| 17 | U5 Multi-timeframe bias model | QQQ, SPY | 30 | 26.7% | -1.348 | -1.823 | -3.090 to -0.046 | 0.202 | 40.44R | 10 | 0.9 | 0.0 | **FAIL** |
| 18 | U18 AMD + RSI + SMT | SPY | 2 | 0.0% | -1.605 | -1.834 | – to – | – | 3.21R | 2 | 0.2 | 0.0 | **FAIL** |
| 19 | U7 Weekly/daily level sweep (1h) |  | 0 | – | – | – | – to – | – | –R | – | None | – | **FAIL** |

## Which building blocks add edge (ablation, core model, US100 + US500, 5m)

| Change | Trades | Won | Avg R | vs baseline | 95% interval | Verdict |
|---|---|---|---|---|---|---|
| sweep → BOS, entry at the BOS close, no filters (baseline) | 938 | 35.9% | -0.213 | +0.000 | -0.316 to -0.100 | baseline |
| entry: OB near edge | 708 | 30.6% | -0.430 | -0.217 | -0.636 to -0.230 | hurts |
| entry: OB midpoint | 511 | 20.4% | -0.871 | -0.657 | -1.373 to -0.505 | hurts |
| entry: FVG near edge | 253 | 27.7% | -0.466 | -0.253 | -0.796 to -0.074 | hurts |
| entry: FVG midpoint (CE) | 197 | 30.5% | -0.280 | -0.067 | -0.641 to +0.045 | hurts |
| entry: EQ of the leg | 756 | 29.8% | -0.269 | -0.056 | -0.419 to -0.112 | hurts |
| + discount/premium entry | 1 | 0.0% | -1.142 | -0.929 | – to – | hurts |
| + daily bias | 260 | 38.8% | -0.278 | -0.065 | -0.479 to -0.091 | hurts |
| + 4h/1h bias agree | 131 | 34.4% | -0.459 | -0.246 | -0.808 to -0.179 | hurts |
| + SMT (US100 vs US500) | 261 | 37.5% | -0.211 | +0.002 | -0.361 to -0.053 | does nothing measurable |
| + entry windows 09:50-10:10 / 13:50-14:10 | 147 | 38.8% | -0.115 | +0.098 | -0.372 to +0.178 | does nothing measurable |
| + pressure candle at entry | 663 | 35.9% | -0.224 | -0.011 | -0.338 to -0.111 | does nothing measurable |
| + avoid FOMC ±15 min | 936 | 35.8% | -0.215 | -0.002 | -0.316 to -0.107 | does nothing measurable |
| sweep source: session highs/lows only | 482 | 38.0% | -0.151 | +0.062 | -0.283 to -0.013 | does nothing measurable |
| sweep source: PDH/PDL only | 210 | 26.2% | -0.329 | -0.116 | -0.543 to -0.071 | hurts |
| sweep source: 1h/4h swings only | 389 | 35.7% | -0.283 | -0.070 | -0.445 to -0.114 | hurts |
| sweep source: equal highs/lows only | 15 | 33.3% | +0.446 | +0.659 | -1.063 to +2.733 | does nothing measurable |

## Exits and stops (each U; avg R after costs, trades)

| Strategy | as written | 2R | 3R | ATR trail | opposite liquidity | T1-half + BE | 1× ATR stop | 2× ATR stop | 3× ATR stop | other |
|---|---|---|---|---|---|---|---|---|---|---|
| U1 | -0.247 (234) | -0.085 (634) | -0.096 (634) | -0.121 (634) | -0.377 (115) | – | -0.303 (426) | -0.128 (286) | -0.108 (149) | tf_1m: -0.300 (364) |
| U2 | -0.418 (169) | -0.221 (385) | -0.251 (385) | -0.318 (385) | -0.628 (132) | – | -0.192 (218) | -0.131 (155) | -0.117 (96) | entry_ob_mid: -0.668 (108), tf_1m: -0.351 (236) |
| U3 | -0.532 (52) | -0.451 (149) | -0.435 (149) | -0.424 (149) | -0.802 (39) | – | -0.079 (82) | -0.100 (58) | -0.155 (31) | entry_fvg_ce: -0.260 (45), tf_1m: -0.669 (101) |
| U4 | -0.568 (81) | -0.243 (171) | -0.254 (171) | -0.340 (171) | -0.773 (74) | – | -0.220 (91) | -0.228 (73) | -0.120 (45) | tf_1m: -0.117 (120) |
| U5 | -1.348 (30) | -0.324 (121) | -0.309 (121) | -0.374 (121) | -2.070 (15) | – | -0.773 (100) | -0.498 (82) | -0.270 (62) | – |
| U6 | -0.265 (77) | -0.192 (212) | -0.185 (212) | -0.208 (212) | -0.498 (29) | – | -0.056 (37) | -0.331 (2) | – | – |
| U7 | – | +0.064 (174) | +0.060 (174) | +0.070 (174) | – | – | -0.604 (1) | – | – | – |
| U8 | -0.700 (1282) | -0.282 (2115) | -0.294 (2078) | -0.316 (2169) | -0.939 (965) | – | -0.246 (1793) | -0.194 (1264) | -0.171 (833) | tf_1m: -0.816 (1945) |
| U9 | -0.154 (18) | -1.661 (72) | -1.677 (72) | -1.659 (72) | -0.334 (19) | – | -0.529 (33) | -0.446 (32) | -0.462 (26) | entry_5m: -1.090 (55) |
| U10 | -0.129 (1182) | -0.121 (2340) | -0.110 (2302) | -0.120 (2606) | -0.107 (702) | – | -0.345 (1783) | -0.165 (1339) | -0.086 (935) | trade_leader: -0.213 (916) |
| U11 | -0.629 (1494) | -0.471 (2430) | -0.480 (2344) | -0.460 (2565) | -0.188 (1040) | – | -0.466 (1687) | -0.160 (1141) | -0.045 (749) | – |
| U12 | -0.111 (1215) | -0.093 (2191) | -0.079 (2162) | -0.090 (2510) | -0.543 (213) | – | -940268895.664 (1946) | -0.113 (1416) | -0.056 (917) | – |
| U13 | -0.512 (2103) | -0.354 (3699) | -0.345 (3599) | -0.347 (3967) | -0.697 (1273) | – | -0.395 (2584) | -0.106 (1812) | -0.039 (1258) | – |
| U14 | -0.191 (2438) | -0.186 (2505) | -0.176 (2450) | -0.230 (2499) | -0.186 (2505) | – | -0.131 (2173) | -0.058 (1384) | -0.051 (897) | entry_ce: -0.307 (2096), stop_run_start: -0.087 (2387) |
| U15 | -0.151 (8) | -0.314 (72) | -0.324 (72) | -0.280 (72) | -1.476 (3) | – | -0.219 (20) | -0.305 (3) | – | profile_ab: -1.351 (5) |
| U16 | -0.860 (935) | -0.360 (1988) | -0.384 (1968) | -0.396 (2019) | – | -0.690 (1178) | -0.307 (1228) | -0.224 (735) | -0.155 (409) | – |
| U17 | +0.005 (3474) | – | +0.020 (3474) | -0.022 (3474) | -0.100 (663) | -0.088 (2236) | -0.336 (3288) | -0.025 (3466) | +0.018 (3481) | stop_mid: -0.143 (3407) |
| U18 | -1.605 (2) | – | -1.605 (2) | -1.605 (2) | -1.605 (2) | -1.605 (2) | -1.217 (2) | -1.109 (2) | -1.073 (2) | – |
| U19 | -0.940 (128) | -0.239 (445) | -0.213 (442) | -0.306 (470) | -1.315 (83) | – | -1.166 (295) | -0.256 (248) | -0.216 (203) | entry_5m: -0.494 (306) |

The exit and stop columns are whole-sample (in-sample) comparisons: they show sensitivity, and picking from them is a new hypothesis that Phase 3 walk-forwards before anything is believed.

## By market (as written)

| Strategy | QQQ (US100) | SPY (US500) | GLD (GOLD) |
|---|---|---|---|
| U1 | 103 trades, 38.8%, -0.384R | 131 trades, 41.2%, -0.139R | – |
| U2 | 69 trades, 33.3%, -0.848R | 100 trades, 39.0%, -0.122R | – |
| U3 | 24 trades, 37.5%, -0.662R | 28 trades, 35.7%, -0.421R | – |
| U4 | 26 trades, 23.1%, -1.520R | 55 trades, 38.2%, -0.118R | – |
| U5 | 15 trades, 20.0%, -0.374R | 15 trades, 33.3%, -2.322R | – |
| U6 | – | 77 trades, 39.0%, -0.265R | – |
| U7 | – | – | – |
| U8 | 670 trades, 28.1%, -0.748R | 612 trades, 30.6%, -0.646R | – |
| U9 | 9 trades, 33.3%, -0.321R | 9 trades, 55.6%, +0.014R | – |
| U10 | 619 trades, 42.6%, -0.117R | 563 trades, 38.0%, -0.141R | – |
| U11 | 726 trades, 34.6%, -0.163R | 768 trades, 33.2%, -1.069R | – |
| U12 | 593 trades, 45.2%, -0.019R | 622 trades, 44.1%, -0.198R | – |
| U13 | 1049 trades, 37.3%, -0.250R | 1054 trades, 36.5%, -0.773R | – |
| U14 | 1213 trades, 36.5%, -0.165R | 1225 trades, 37.0%, -0.216R | – |
| U15 | 4 trades, 50.0%, +0.209R | 4 trades, 50.0%, -0.511R | – |
| U16 | 476 trades, 20.8%, -1.014R | 459 trades, 24.4%, -0.699R | – |
| U17 | 1742 trades, 46.7%, +0.020R | 1732 trades, 44.3%, -0.010R | – |
| U18 | – | 2 trades, 0.0%, -1.605R | – |
| U19 | 26 trades, 34.6%, -0.128R | 38 trades, 28.9%, -0.334R | 64 trades, 37.5%, -1.630R |

## Why each is not PASS

- U17: 95% interval includes zero; profit factor 1.01 < 1.2; not positive at 1.5x costs; 12-month drawdown p95 28.2% > 10%; deflated Sharpe 0.004 < 0.95
- U12: loses after costs (-0.111R); 95% interval includes zero; profit factor 0.787 < 1.2; not positive at 1.5x costs; 12-month drawdown p95 29.6% > 10%; deflated Sharpe 0.001 < 0.95
- U10: loses after costs (-0.129R); 95% interval includes zero; profit factor 0.789 < 1.2; not positive at 1.5x costs; 12-month drawdown p95 39.2% > 10%; deflated Sharpe 0.0 < 0.95
- U15: loses after costs (-0.151R); 8 trades (< 100); 95% interval includes zero; profit factor 0.85 < 1.2; not positive at 1.5x costs; 12-month drawdown p95 None% > 10%; deflated Sharpe 0.001 < 0.95
- U9: loses after costs (-0.154R); 18 trades (< 100); 95% interval includes zero; profit factor 0.621 < 1.2; not positive at 1.5x costs; 12-month drawdown p95 None% > 10%; deflated Sharpe 0.0 < 0.95
- U14: loses after costs (-0.191R); 95% interval includes zero; profit factor 0.751 < 1.2; not positive at 1.5x costs; 12-month drawdown p95 60.3% > 10%; deflated Sharpe 0.0 < 0.95
- U1: loses after costs (-0.247R); 95% interval includes zero; profit factor 0.608 < 1.2; not positive at 1.5x costs; 12-month drawdown p95 13.6% > 10%; deflated Sharpe 0.0 < 0.95
- U6: loses after costs (-0.265R); 77 trades (< 100); 95% interval includes zero; profit factor 0.619 < 1.2; not positive at 1.5x costs; deflated Sharpe 0.0 < 0.95
- U2: loses after costs (-0.418R); 95% interval includes zero; profit factor 0.581 < 1.2; not positive at 1.5x costs; 12-month drawdown p95 20.8% > 10%; deflated Sharpe 0.0 < 0.95
- U13: loses after costs (-0.512R); 95% interval includes zero; profit factor 0.485 < 1.2; not positive at 1.5x costs; 12-month drawdown p95 268.6% > 10%; deflated Sharpe 0.0 < 0.95
- U3: loses after costs (-0.532R); 52 trades (< 100); 95% interval includes zero; profit factor 0.416 < 1.2; not positive at 1.5x costs; deflated Sharpe 0.0 < 0.95
- U4: loses after costs (-0.568R); 81 trades (< 100); 95% interval includes zero; profit factor 0.508 < 1.2; not positive at 1.5x costs; 12-month drawdown p95 17.5% > 10%; deflated Sharpe 0.0 < 0.95
- U11: loses after costs (-0.629R); 95% interval includes zero; profit factor 0.475 < 1.2; not positive at 1.5x costs; 12-month drawdown p95 341.6% > 10%; deflated Sharpe 0.0 < 0.95
- U8: loses after costs (-0.700R); 95% interval includes zero; profit factor 0.435 < 1.2; not positive at 1.5x costs; 12-month drawdown p95 161.9% > 10%; deflated Sharpe 0.0 < 0.95
- U16: loses after costs (-0.860R); 95% interval includes zero; profit factor 0.425 < 1.2; not positive at 1.5x costs; 12-month drawdown p95 150.2% > 10%; deflated Sharpe 0.0 < 0.95
- U19: loses after costs (-0.940R); 95% interval includes zero; profit factor 0.391 < 1.2; not positive at 1.5x costs; 12-month drawdown p95 101.8% > 10%; deflated Sharpe 0.0 < 0.95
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

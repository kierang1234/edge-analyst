# My strategies: the rulebook tested (weekly)

Rules: `docs/strategy-rulebook.md` (yours, unchanged). Pre-registration: `research/registry.md` amendment 2 (readings of vague rules flagged there). Markets: US100 = QQQ, US500 = SPY, GOLD = GLD (Alpaca SIP regular-session bars, 5m from 2020, 1m for the 1m tests). Asia/London levels from futures (mid-2024 on): U15, U16, U19 and the session-source ablation are a **short sample**. FX could not be tested (no intraday FX history). Every result is after Trading 212 costs; 'as written' means no parameter was fitted.

## Plain-English summary

- **0 of 19 pass, 1 are PROMISING, 18 fail** as written (Trading 212 costs, retail fill delay, stop slippage; 346 counted runs). Until a strategy passes and then proves itself in the virtual record, the answer for real money is **no trade**.
- **What in your method works (so far):** U17 15m opening range breakout: 3492 trades, won 45.6%, +0.007R a trade (interval -0.042 to +0.054).
- **What doesn't:** U12 (-0.115R over 1220), U10 (-0.130R over 1186), U15 (-0.151R over 8), U9 (-0.154R over 18), U14 (-0.189R over 2452), U1 (-0.246R over 235), U6 (-0.265R over 77), U2 (-0.418R over 169), U13 (-0.513R over 2111), U3 (-0.532R over 52), U4 (-0.568R over 81), U11 (-0.628R over 1499), U8 (-0.701R over 1291), U16 (-0.860R over 937), U19 (-0.933R over 132), U5 (-1.348R over 30), U18 (-1.605R over 2). No setup met all of its rules (the 2R minimum included): U7.
- **Exits:** a fixed 2R target beat your T1-half-then-breakeven exit on 14 of 14 strategies. **Stops:** a 3× ATR stop beat the sweep-wick stop on 15 of 16 (tight stops pay the spread on every trade).
- **Building blocks** (ablation of the core sweep → BOS model): nothing clearly adds edge. hurts: entry: OB near edge, entry: OB midpoint, entry: FVG near edge, entry: FVG midpoint (CE), entry: EQ of the leg, + discount/premium entry, + daily bias, + 4h/1h bias agree, sweep source: PDH/PDL only, sweep source: 1h/4h swings only.
- **Stop doing:** U12, U10, U14, U1, U2, U13, U11, U8, U16, U19 (losing more than 0.1R a trade over 100+ trades).
- **Focus on:** U17 15m opening range breakout — the only one(s) not losing after costs; its edge is about zero, so as paper trades only, until the forward record says otherwise. Phase 3 below adds H1 (U17 + SMT confirmation).

## Leaderboard: U1-U19 as written

| # | Strategy | Markets | Trades | Won | Avg R | Avg R 1.5x costs | 95% interval | PF | Max DD | Longest losing run | Median hold (h) | Deflated Sharpe | Status |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | U17 15m opening range breakout | QQQ, SPY | 3492 | 45.6% | +0.007 | -0.020 | -0.042 to +0.054 | 1.014 | 51.94R | 14 | 3.6 | 0.005 | **PROMISING** |
| 2 | U12 Fib golden zone + FVG | QQQ, SPY | 1220 | 44.4% | -0.115 | -0.174 | -0.223 to +0.026 | 0.78 | 180.1R | 9 | 0.9 | 0.001 | **FAIL** |
| 3 | U10 SMT divergence | QQQ, SPY | 1186 | 40.4% | -0.130 | -0.199 | -0.254 to -0.023 | 0.788 | 168.75R | 16 | 1.0 | 0.0 | **FAIL** |
| 4 | U15 Power of 3 | QQQ, SPY | 8 | 50.0% | -0.151 | -0.364 | – to – | 0.85 | 4.47R | 2 | 0.8 | 0.001 | **FAIL** |
| 5 | U9 NY PM session model | QQQ, SPY | 18 | 44.4% | -0.154 | -0.197 | -0.539 to +0.273 | 0.621 | 3.73R | 4 | 0.9 | 0.0 | **FAIL** |
| 6 | U14 Liquidity run continuation | QQQ, SPY | 2452 | 36.8% | -0.189 | -0.299 | -0.261 to -0.120 | 0.753 | 472.6R | 12 | 0.3 | 0.0 | **FAIL** |
| 7 | U1 Sweep + BOS (BOS close) | QQQ, SPY | 235 | 40.4% | -0.246 | -0.315 | -0.457 to -0.056 | 0.608 | 60.9R | 6 | 0.9 | 0.0 | **FAIL** |
| 8 | U6 Session range S/R (30m) | SPY | 77 | 39.0% | -0.265 | -0.339 | -0.537 to +0.018 | 0.619 | 24.77R | 6 | 0.5 | 0.0 | **FAIL** |
| 9 | U2 Sweep + BOS + OB retest | QQQ, SPY | 169 | 36.7% | -0.418 | -0.590 | -0.907 to +0.033 | 0.581 | 90.08R | 10 | 0.5 | 0.0 | **FAIL** |
| 10 | U13 Breaker continuation | QQQ, SPY | 2111 | 36.8% | -0.513 | -0.713 | -0.979 to -0.239 | 0.484 | 1093.7R | 17 | 0.6 | 0.0 | **FAIL** |
| 11 | U3 Sweep + BOS + FVG retest | QQQ, SPY | 52 | 36.5% | -0.532 | -0.682 | -0.956 to -0.127 | 0.416 | 27.69R | 5 | 0.4 | 0.0 | **FAIL** |
| 12 | U4 OB/FVG in discount | QQQ, SPY | 81 | 33.3% | -0.568 | -0.771 | -1.439 to +0.079 | 0.508 | 51.91R | 6 | 0.4 | 0.0 | **FAIL** |
| 13 | U11 BPR return | QQQ, SPY | 1499 | 33.9% | -0.628 | -0.899 | -1.511 to -0.140 | 0.475 | 942.81R | 12 | 0.5 | 0.0 | **FAIL** |
| 14 | U8 Inverse FVG reversal | QQQ, SPY | 1291 | 29.1% | -0.701 | -0.929 | -1.102 to -0.419 | 0.433 | 907.95R | 25 | 0.6 | 0.0 | **FAIL** |
| 15 | U16 HTF draw -> LTF reversal | QQQ, SPY | 937 | 22.5% | -0.860 | -1.154 | -1.416 to -0.459 | 0.424 | 809.3R | 32 | 0.4 | 0.0 | **FAIL** |
| 16 | U19 Asia/London sweep | GLD, QQQ, SPY | 132 | 34.1% | -0.933 | -1.376 | -2.575 to +0.038 | 0.387 | 126.86R | 11 | 0.8 | 0.0 | **FAIL** |
| 17 | U5 Multi-timeframe bias model | QQQ, SPY | 30 | 26.7% | -1.348 | -1.823 | -3.090 to -0.046 | 0.202 | 40.44R | 10 | 0.9 | 0.0 | **FAIL** |
| 18 | U18 AMD + RSI + SMT | SPY | 2 | 0.0% | -1.605 | -1.834 | – to – | – | 3.21R | 2 | 0.2 | 0.0 | **FAIL** |
| 19 | U7 Weekly/daily level sweep (1h) |  | 0 | – | – | – | – to – | – | –R | – | None | – | **FAIL** |

## Which building blocks add edge (ablation, core model, US100 + US500, 5m)

| Change | Trades | Won | Avg R | vs baseline | 95% interval | Verdict |
|---|---|---|---|---|---|---|
| sweep → BOS, entry at the BOS close, no filters (baseline) | 945 | 35.9% | -0.216 | +0.000 | -0.317 to -0.107 | baseline |
| entry: OB near edge | 712 | 30.5% | -0.433 | -0.217 | -0.634 to -0.225 | hurts |
| entry: OB midpoint | 514 | 20.2% | -0.872 | -0.656 | -1.363 to -0.506 | hurts |
| entry: FVG near edge | 254 | 27.6% | -0.466 | -0.250 | -0.802 to -0.070 | hurts |
| entry: FVG midpoint (CE) | 198 | 30.3% | -0.280 | -0.064 | -0.615 to +0.029 | hurts |
| entry: EQ of the leg | 761 | 29.6% | -0.274 | -0.058 | -0.416 to -0.118 | hurts |
| + discount/premium entry | 1 | 0.0% | -1.142 | -0.926 | – to – | hurts |
| + daily bias | 262 | 38.9% | -0.280 | -0.064 | -0.471 to -0.106 | hurts |
| + 4h/1h bias agree | 131 | 34.4% | -0.459 | -0.243 | -0.808 to -0.179 | hurts |
| + SMT (US100 vs US500) | 262 | 37.4% | -0.213 | +0.003 | -0.362 to -0.050 | does nothing measurable |
| + entry windows 09:50-10:10 / 13:50-14:10 | 147 | 38.8% | -0.115 | +0.101 | -0.372 to +0.178 | does nothing measurable |
| + pressure candle at entry | 666 | 35.9% | -0.225 | -0.009 | -0.338 to -0.106 | does nothing measurable |
| + avoid FOMC ±15 min | 943 | 35.7% | -0.218 | -0.002 | -0.317 to -0.116 | does nothing measurable |
| sweep source: session highs/lows only | 486 | 38.1% | -0.153 | +0.063 | -0.285 to -0.019 | does nothing measurable |
| sweep source: PDH/PDL only | 211 | 26.1% | -0.333 | -0.117 | -0.542 to -0.076 | hurts |
| sweep source: 1h/4h swings only | 392 | 35.7% | -0.285 | -0.069 | -0.454 to -0.120 | hurts |
| sweep source: equal highs/lows only | 15 | 33.3% | +0.446 | +0.662 | -1.063 to +2.733 | does nothing measurable |

## Exits and stops (each U; avg R after costs, trades)

| Strategy | as written | 2R | 3R | ATR trail | opposite liquidity | T1-half + BE | 1× ATR stop | 2× ATR stop | 3× ATR stop | other |
|---|---|---|---|---|---|---|---|---|---|---|
| U1 | -0.246 (235) | -0.085 (636) | -0.096 (636) | -0.122 (636) | -0.377 (115) | – | -0.302 (427) | -0.128 (287) | -0.107 (150) | tf_1m: -0.307 (367) |
| U2 | -0.418 (169) | -0.218 (386) | -0.248 (386) | -0.318 (386) | -0.628 (132) | – | -0.192 (218) | -0.131 (155) | -0.117 (96) | entry_ob_mid: -0.668 (108), tf_1m: -0.365 (239) |
| U3 | -0.532 (52) | -0.451 (149) | -0.435 (149) | -0.424 (149) | -0.802 (39) | – | -0.079 (82) | -0.100 (58) | -0.155 (31) | entry_fvg_ce: -0.260 (45), tf_1m: -0.679 (103) |
| U4 | -0.568 (81) | -0.236 (172) | -0.247 (172) | -0.338 (172) | -0.773 (74) | – | -0.220 (91) | -0.228 (73) | -0.120 (45) | tf_1m: -0.142 (122) |
| U5 | -1.348 (30) | -0.324 (121) | -0.309 (121) | -0.374 (121) | -2.070 (15) | – | -0.773 (100) | -0.498 (82) | -0.270 (62) | – |
| U6 | -0.265 (77) | -0.192 (212) | -0.185 (212) | -0.208 (212) | -0.498 (29) | – | -0.056 (37) | -0.331 (2) | – | – |
| U7 | – | +0.063 (175) | +0.059 (175) | +0.069 (175) | – | – | -0.604 (1) | – | – | – |
| U8 | -0.701 (1291) | -0.284 (2130) | -0.295 (2093) | -0.316 (2185) | -0.940 (972) | – | -0.251 (1807) | -0.199 (1274) | -0.175 (841) | tf_1m: -0.820 (1957) |
| U9 | -0.154 (18) | -1.661 (72) | -1.677 (72) | -1.659 (72) | -0.334 (19) | – | -0.529 (33) | -0.446 (32) | -0.462 (26) | entry_5m: -1.090 (55) |
| U10 | -0.130 (1186) | -0.123 (2351) | -0.112 (2313) | -0.121 (2617) | -0.107 (704) | – | -0.344 (1789) | -0.167 (1344) | -0.087 (938) | trade_leader: -0.215 (920) |
| U11 | -0.628 (1499) | -0.469 (2441) | -0.476 (2354) | -0.458 (2575) | -0.188 (1046) | – | -0.463 (1692) | -0.160 (1146) | -0.049 (753) | – |
| U12 | -0.115 (1220) | -0.095 (2198) | -0.082 (2169) | -0.092 (2517) | -0.548 (214) | – | -936898756.260 (1953) | -0.117 (1423) | -0.059 (923) | – |
| U13 | -0.513 (2111) | -0.353 (3717) | -0.345 (3615) | -0.346 (3984) | -0.697 (1278) | – | -0.396 (2593) | -0.107 (1816) | -0.041 (1262) | – |
| U14 | -0.189 (2452) | -0.184 (2520) | -0.174 (2464) | -0.229 (2516) | -0.184 (2520) | – | -0.129 (2188) | -0.057 (1395) | -0.054 (903) | entry_ce: -0.309 (2107), stop_run_start: -0.086 (2402) |
| U15 | -0.151 (8) | -0.295 (73) | -0.306 (73) | -0.269 (73) | -1.476 (3) | – | -0.219 (20) | -0.305 (3) | – | profile_ab: -1.351 (5) |
| U16 | -0.860 (937) | -0.361 (1997) | -0.384 (1977) | -0.398 (2029) | – | -0.690 (1181) | -0.309 (1230) | -0.223 (736) | -0.154 (410) | – |
| U17 | +0.007 (3492) | – | +0.022 (3492) | -0.021 (3492) | -0.096 (667) | -0.085 (2246) | -0.335 (3305) | -0.025 (3484) | +0.021 (3499) | stop_mid: -0.141 (3425) |
| U18 | -1.605 (2) | – | -1.605 (2) | -1.605 (2) | -1.605 (2) | -1.605 (2) | -1.217 (2) | -1.109 (2) | -1.073 (2) | – |
| U19 | -0.933 (132) | -0.238 (452) | -0.214 (449) | -0.308 (478) | -1.258 (86) | – | -1.185 (299) | -0.267 (251) | -0.215 (207) | entry_5m: -0.485 (310) |

The exit and stop columns are whole-sample (in-sample) comparisons: they show sensitivity, and picking from them is a new hypothesis that Phase 3 walk-forwards before anything is believed.

## By market (as written)

| Strategy | QQQ (US100) | SPY (US500) | GLD (GOLD) |
|---|---|---|---|
| U1 | 103 trades, 38.8%, -0.384R | 132 trades, 41.7%, -0.138R | – |
| U2 | 69 trades, 33.3%, -0.848R | 100 trades, 39.0%, -0.122R | – |
| U3 | 24 trades, 37.5%, -0.662R | 28 trades, 35.7%, -0.421R | – |
| U4 | 26 trades, 23.1%, -1.520R | 55 trades, 38.2%, -0.118R | – |
| U5 | 15 trades, 20.0%, -0.374R | 15 trades, 33.3%, -2.322R | – |
| U6 | – | 77 trades, 39.0%, -0.265R | – |
| U7 | – | – | – |
| U8 | 673 trades, 28.1%, -0.748R | 618 trades, 30.3%, -0.649R | – |
| U9 | 9 trades, 33.3%, -0.321R | 9 trades, 55.6%, +0.014R | – |
| U10 | 621 trades, 42.5%, -0.120R | 565 trades, 38.1%, -0.141R | – |
| U11 | 729 trades, 34.7%, -0.161R | 770 trades, 33.1%, -1.071R | – |
| U12 | 596 trades, 45.0%, -0.026R | 624 trades, 43.9%, -0.201R | – |
| U13 | 1052 trades, 37.2%, -0.253R | 1059 trades, 36.4%, -0.772R | – |
| U14 | 1220 trades, 36.6%, -0.164R | 1232 trades, 37.1%, -0.214R | – |
| U15 | 4 trades, 50.0%, +0.209R | 4 trades, 50.0%, -0.511R | – |
| U16 | 476 trades, 20.8%, -1.014R | 461 trades, 24.3%, -0.701R | – |
| U17 | 1751 trades, 46.7%, +0.022R | 1741 trades, 44.4%, -0.008R | – |
| U18 | – | 2 trades, 0.0%, -1.605R | – |
| U19 | 28 trades, 32.1%, -0.201R | 39 trades, 28.2%, -0.355R | 65 trades, 38.5%, -1.596R |

## Why each is not PASS

- U17: 95% interval includes zero; profit factor 1.014 < 1.2; not positive at 1.5x costs; 12-month drawdown p95 28.4% > 10%; deflated Sharpe 0.005 < 0.95
- U12: loses after costs (-0.115R); 95% interval includes zero; profit factor 0.78 < 1.2; not positive at 1.5x costs; 12-month drawdown p95 29.6% > 10%; deflated Sharpe 0.001 < 0.95
- U10: loses after costs (-0.130R); 95% interval includes zero; profit factor 0.788 < 1.2; not positive at 1.5x costs; 12-month drawdown p95 39.2% > 10%; deflated Sharpe 0.0 < 0.95
- U15: loses after costs (-0.151R); 8 trades (< 100); 95% interval includes zero; profit factor 0.85 < 1.2; not positive at 1.5x costs; 12-month drawdown p95 None% > 10%; deflated Sharpe 0.001 < 0.95
- U9: loses after costs (-0.154R); 18 trades (< 100); 95% interval includes zero; profit factor 0.621 < 1.2; not positive at 1.5x costs; 12-month drawdown p95 None% > 10%; deflated Sharpe 0.0 < 0.95
- U14: loses after costs (-0.189R); 95% interval includes zero; profit factor 0.753 < 1.2; not positive at 1.5x costs; 12-month drawdown p95 59.6% > 10%; deflated Sharpe 0.0 < 0.95
- U1: loses after costs (-0.246R); 95% interval includes zero; profit factor 0.608 < 1.2; not positive at 1.5x costs; 12-month drawdown p95 13.5% > 10%; deflated Sharpe 0.0 < 0.95
- U6: loses after costs (-0.265R); 77 trades (< 100); 95% interval includes zero; profit factor 0.619 < 1.2; not positive at 1.5x costs; deflated Sharpe 0.0 < 0.95
- U2: loses after costs (-0.418R); 95% interval includes zero; profit factor 0.581 < 1.2; not positive at 1.5x costs; 12-month drawdown p95 20.8% > 10%; deflated Sharpe 0.0 < 0.95
- U13: loses after costs (-0.513R); 95% interval includes zero; profit factor 0.484 < 1.2; not positive at 1.5x costs; 12-month drawdown p95 272.4% > 10%; deflated Sharpe 0.0 < 0.95
- U3: loses after costs (-0.532R); 52 trades (< 100); 95% interval includes zero; profit factor 0.416 < 1.2; not positive at 1.5x costs; deflated Sharpe 0.0 < 0.95
- U4: loses after costs (-0.568R); 81 trades (< 100); 95% interval includes zero; profit factor 0.508 < 1.2; not positive at 1.5x costs; 12-month drawdown p95 17.5% > 10%; deflated Sharpe 0.0 < 0.95
- U11: loses after costs (-0.628R); 95% interval includes zero; profit factor 0.475 < 1.2; not positive at 1.5x costs; 12-month drawdown p95 339.4% > 10%; deflated Sharpe 0.0 < 0.95
- U8: loses after costs (-0.701R); 95% interval includes zero; profit factor 0.433 < 1.2; not positive at 1.5x costs; 12-month drawdown p95 159.6% > 10%; deflated Sharpe 0.0 < 0.95
- U16: loses after costs (-0.860R); 95% interval includes zero; profit factor 0.424 < 1.2; not positive at 1.5x costs; 12-month drawdown p95 150.9% > 10%; deflated Sharpe 0.0 < 0.95
- U19: loses after costs (-0.933R); 95% interval includes zero; profit factor 0.387 < 1.2; not positive at 1.5x costs; 12-month drawdown p95 100.6% > 10%; deflated Sharpe 0.0 < 0.95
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

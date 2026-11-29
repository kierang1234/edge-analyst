# Your strategies with more backtest trades (registry amendment 4)

Each U as written (and H1-H4 as registered), rules unchanged, on data none of them had seen: US100 / US500 2016-2019, US30 (DIA) and US2000 (IWM) 2016-2026. 'All data' adds the Phase 2 trades (2020-2026). After Trading 212 costs.

| Strategy | New-data trades | New avg R | All-data trades | Won | Avg R | At 1.5x costs | 95% interval | Longest losing run | Status |
|---|---|---|---|---|---|---|---|---|---|
| U1 Sweep + BOS (BOS close) | 397 | -0.388 | 629 | 41.2% | -0.339 | -0.463 | -0.560 to -0.161 | 13 | **FAIL** |
| U2 Sweep + BOS + OB retest | 296 | -0.206 | 462 | 35.5% | -0.295 | -0.430 | -0.512 to -0.071 | 12 | **FAIL** |
| U3 Sweep + BOS + FVG retest | 141 | -0.549 | 193 | 31.1% | -0.544 | -0.772 | -0.898 to -0.111 | 10 | **FAIL** |
| U4 OB/FVG in discount | 138 | -0.135 | 218 | 31.7% | -0.314 | -0.485 | -0.772 to +0.155 | 8 | **FAIL** |
| U5 Multi-timeframe bias model | 59 | -0.521 | 89 | 30.3% | -0.800 | -1.033 | -1.393 to -0.296 | 10 | **FAIL** |
| U6 Session range S/R (30m) | 34 | -0.691 | 111 | 35.1% | -0.395 | -0.491 | -0.605 to -0.171 | 6 | **FAIL** |
| U7 Weekly/daily level sweep (1h) | 2 | -1.342 | 2 | 0.0% | -1.342 | -1.473 | – to – | 2 | **FAIL** |
| U8 Inverse FVG reversal | 2769 | -0.405 | 4042 | 31.0% | -0.499 | -0.710 | -0.657 to -0.373 | 25 | **FAIL** |
| U9 NY PM session model | 40 | -0.354 | 58 | 34.5% | -0.292 | -0.377 | -0.559 to -0.012 | 13 | **FAIL** |
| U10 SMT divergence | 692 | -0.262 | 1867 | 39.2% | -0.177 | -0.263 | -0.259 to -0.106 | 16 | **FAIL** |
| U11 BPR return | 4177 | -0.523 | 5650 | 33.0% | -0.556 | -0.803 | -0.832 to -0.352 | 16 | **FAIL** |
| U12 Fib golden zone + FVG | 3140 | -0.271 | 4346 | 42.0% | -0.227 | -0.322 | -0.325 to -0.150 | 13 | **FAIL** |
| U13 Breaker continuation | 4435 | -0.185 | 6519 | 35.7% | -0.291 | -0.466 | -0.506 to -0.037 | 21 | **FAIL** |
| U14 Liquidity run continuation | 6196 | -0.272 | 8617 | 36.9% | -0.248 | -0.390 | -0.289 to -0.207 | 30 | **FAIL** |
| U15 Power of 3 | 8 | -0.495 | 16 | 43.8% | -0.323 | -0.488 | -1.161 to +0.586 | 2 | **FAIL** |
| U16 HTF draw -> LTF reversal | 2154 | -0.516 | 3083 | 25.0% | -0.619 | -0.879 | -0.811 to -0.454 | 32 | **FAIL** |
| U17 15m opening range breakout | 7411 | -0.059 | 10857 | 43.6% | -0.039 | -0.072 | -0.069 to -0.008 | 17 | **FAIL** |
| U18 AMD + RSI + SMT | 0 | – | 2 | 0.0% | -1.605 | -1.834 | – to – | 2 | **FAIL** |
| U19 Asia/London sweep | 70 | -0.476 | 197 | 33.5% | -0.775 | -1.131 | -1.958 to -0.087 | 18 | **FAIL** |
| H1 U17 + SMT confirmation | 1209 | -0.067 | 3405 | 45.6% | +0.005 | -0.029 | -0.043 to +0.052 | 13 | **PROMISING** |
| H2 U19 + entry windows + daily bias | 42 | +0.037 | 71 | 43.7% | +0.064 | +0.020 | -0.240 to +0.364 | 7 | **PROMISING** |
| H3 U10 on 15m, FVG entry | 110 | -0.168 | 336 | 42.3% | -0.138 | -0.181 | -0.240 to -0.038 | 7 | **FAIL** |
| H4 U12 with the trend | 1331 | -0.222 | 1896 | 40.6% | -0.192 | -0.265 | -0.251 to -0.136 | 15 | **FAIL** |

## Still under 30 trades, and why

- U7: 2 trades in all; its setups appeared 60 times on the new data, but only 2 met every rule (the 2R minimum to the opposite liquidity).
- U15: 16 trades in all; its setups appeared 130 times on the new data, but only 8 met every rule (the 2R minimum to the opposite liquidity).
- U18: 2 trades in all; the full combination of its rules never occurred on the new data.

Loosening a rule to get more trades would be a new version (e.g. U18 v2): your call.

# Root cause of the engine's losses on the CFD markets

Replay 20261201-2159: 6925 filled trades, SPY QQQ DIA IWM GLD SLV USO UNG 15m, 2016-03 to 2026-11. Engine result -0.204R net (-0.097R before 0.107R costs). Diagnosis only: nothing here is a strategy; a new idea must be pre-registered and tested on fresh data.

## 1. Direction after the fill (gross, signed so + means the trade's way)

| Bars after fill | Setups (R) | Random (R) | Setups (ATR) | Random (ATR) |
|---|---|---|---|---|
| 1 | -0.046 (t -3.41) | +0.002 (t 0.2) | -0.031 (t -4.23) | +0.005 (t 0.65) |
| 2 | -0.048 (t -3.45) | -0.011 (t -0.62) | -0.045 (t -4.09) | +0.008 (t 0.72) |
| 4 | -0.042 (t -2.34) | +0.004 (t 0.19) | -0.044 (t -2.98) | +0.011 (t 0.73) |
| 8 | -0.067 (t -2.84) | +0.011 (t 0.32) | -0.057 (t -2.88) | +0.013 (t 0.65) |
| 16 | -0.082 (t -2.45) | +0.019 (t 0.46) | -0.070 (t -2.89) | +0.004 (t 0.15) |
| close | -0.071 (t -2.07) | -0.025 (t -0.49) | -0.057 (t -2.18) | -0.015 (t -0.56) |

## 2. How far trades get before the stop

| Reached | Setups | Random |
|---|---|---|
| +0.5R | 59.6% | 61.9% |
| +1.0R | 37.2% | 40.1% |
| +1.5R | 24.6% | 26.4% |
| +2.0R | 16.6% | 17.9% |
| +3.0R | 7.6% | 8.6% |

Stop distance: median 1.16 ATR (quartiles 0.89-1.56).
Chasing: price had already moved +0.057R (median +0.180R) the trade's way from the signal bar's close to the fill.

## 3. Same entries, every stop x target (net R per trade, in units of each cell's own risk)

| Stop x engine | 0.5R | 1.0R | 1.5R | 2.0R | 3.0R | close |
|---|---|---|---|---|---|---|
| 0.5 | -0.488 | -0.446 | -0.433 | -0.437 | -0.422 | -0.434 |
| 1.0 | -0.178 | -0.175 | -0.159 | -0.160 | -0.168 | -0.176 |
| 1.5 | -0.120 | -0.108 | -0.113 | -0.113 | -0.112 | -0.115 |
| 2.0 | -0.093 | -0.086 | -0.089 | -0.089 | -0.087 | -0.094 |
| 3.0 | -0.057 | -0.060 | -0.059 | -0.058 | -0.059 | -0.060 |

Best cell: stop x3.0, target 0.5: -0.057 (t -9.65).

Opposite side (same entries, short instead of long and vice versa):

| Stop x engine | 0.5R | 1.0R | 1.5R | 2.0R | 3.0R | close |
|---|---|---|---|---|---|---|
| 0.5 | -0.188 | -0.129 | -0.144 | -0.150 | -0.141 | -0.127 |
| 1.0 | -0.036 | -0.061 | -0.054 | -0.045 | -0.043 | -0.041 |
| 1.5 | -0.046 | -0.047 | -0.041 | -0.036 | -0.035 | -0.034 |
| 2.0 | -0.036 | -0.028 | -0.025 | -0.021 | -0.022 | -0.020 |
| 3.0 | -0.019 | -0.014 | -0.013 | -0.012 | -0.010 | -0.009 |

Random entries, same grid:

| Stop x engine | 0.5R | 1.0R | 1.5R | 2.0R | 3.0R | close |
|---|---|---|---|---|---|---|
| 0.5 | -0.334 | -0.275 | -0.242 | -0.219 | -0.212 | -0.139 |
| 1.0 | -0.139 | -0.117 | -0.110 | -0.108 | -0.106 | -0.070 |
| 1.5 | -0.093 | -0.080 | -0.073 | -0.077 | -0.069 | -0.050 |
| 2.0 | -0.065 | -0.064 | -0.060 | -0.058 | -0.049 | -0.042 |
| 3.0 | -0.043 | -0.044 | -0.039 | -0.033 | -0.028 | -0.032 |

## 4. By group (direction to the close, gross; best exit cell net)

| Group | Trades | Move to close (R) | Move +4 bars (ATR) | Best exit cell |
|---|---|---|---|---|
| ALL | 6925 | -0.071 (t -2.07) | -0.044 (t -2.98) | 3.0|0.5: -0.057 |
| setup_id=level_break_retest | 1849 | -0.026 (t -0.58) | -0.018 (t -0.55) | 3.0|0.5: -0.028 |
| setup_id=level_break_retest_reentry | 326 | -0.252 (t -1.74) | -0.087 (t -1.53) | 3.0|0.5: -0.080 |
| setup_id=opening_range_breakout | 247 | -0.098 (t -0.48) | -0.018 (t -0.25) | 3.0|3.0: -0.049 |
| setup_id=opening_range_breakout_reentry | 76 | -0.394 (t -0.97) | +0.084 (t 0.78) | 0.5|3.0: +0.045 |
| setup_id=range_reversion | 758 | -0.093 (t -1.42) | -0.124 (t -3.45) | 3.0|0.5: -0.066 |
| setup_id=range_reversion_reentry | 616 | -0.129 (t -1.16) | -0.082 (t -1.81) | 3.0|1.0: -0.062 |
| setup_id=squeeze_breakout | 81 | -0.025 (t -0.21) | -0.267 (t -1.38) | 3.0|1.0: -0.040 |
| setup_id=squeeze_breakout_reentry | 80 | +0.277 (t 1.49) | +0.124 (t 0.68) | 1.5|3.0: +0.095 |
| setup_id=sweep_reclaim | 949 | -0.087 (t -1.52) | -0.054 (t -1.44) | 3.0|1.5: -0.070 |
| setup_id=sweep_reclaim_reentry | 840 | -0.084 (t -0.47) | -0.029 (t -0.77) | 3.0|3.0: -0.067 |
| setup_id=trend_pullback | 304 | -0.119 (t -1.78) | -0.019 (t -0.27) | 3.0|0.5: -0.056 |
| setup_id=trend_pullback_reentry | 258 | +0.341 (t 1.36) | +0.021 (t 0.28) | 3.0|None: -0.015 |
| setup_id=vwap_reclaim | 228 | +0.091 (t 0.81) | -0.000 (t -0.0) | 3.0|0.5: -0.002 |
| setup_id=vwap_reclaim_reentry | 313 | -0.318 (t -1.33) | -0.049 (t -0.61) | 3.0|0.5: -0.051 |
| side=long | 3262 | +0.011 (t 0.19) | -0.007 (t -0.33) | 3.0|0.5: -0.033 |
| side=short | 3663 | -0.144 (t -3.57) | -0.077 (t -3.83) | 3.0|1.0: -0.076 |
| symbol=DIA | 1021 | -0.004 (t -0.03) | -0.073 (t -2.0) | 3.0|None: -0.061 |
| symbol=GLD | 720 | -0.077 (t -1.05) | +0.030 (t 0.64) | 3.0|0.5: -0.053 |
| symbol=IWM | 871 | -0.183 (t -2.8) | -0.102 (t -2.87) | 3.0|0.5: -0.063 |
| symbol=QQQ | 1000 | +0.039 (t 0.41) | -0.056 (t -1.55) | 3.0|2.0: -0.041 |
| symbol=SLV | 536 | +0.091 (t 1.14) | +0.062 (t 0.99) | 3.0|2.0: -0.020 |
| symbol=SPY | 1091 | -0.184 (t -2.12) | -0.090 (t -2.41) | 3.0|2.0: -0.063 |
| symbol=UNG | 791 | -0.126 (t -1.57) | -0.023 (t -0.49) | 3.0|0.5: -0.039 |
| symbol=USO | 895 | -0.068 (t -0.75) | -0.029 (t -0.64) | 3.0|0.5: -0.054 |

## 5. Engine result by chasing and by stop distance

| Chase quartile (R) | Trades | Net R |
|---|---|---|
| (-123.643, 0.0634] | 1732 | -0.273 |
| (0.0634, 0.18] | 1731 | -0.159 |
| (0.18, 0.327] | 1731 | -0.208 |
| (0.327, 0.866] | 1731 | -0.177 |

| Stop distance quartile (ATR) | Trades | Net R | Won % |
|---|---|---|---|
| (0.00453, 0.891] | 1732 | -0.354 | 30.3 |
| (0.891, 1.158] | 1731 | -0.203 | 35.9 |
| (1.158, 1.564] | 1731 | -0.163 | 38.4 |
| (1.564, 5.772] | 1731 | -0.097 | 42.5 |

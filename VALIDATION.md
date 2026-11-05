# Validation (Prompt 5)

Every setup starts as **Rejected**. The rules for Approved / Watch / Rejected were committed in `validation/criteria.json` before any validation run and before the holdout was read. Approved needs all of: ≥100 holdout trades (≥100 weeks for the rotation); 95% bootstrap lower bound on holdout net expectancy > 0; Deflated Sharpe ≥ 0.95 counting every variant ever tried; PBO < 0.5 over nearby parameters; still positive with costs doubled; and a universe without survivorship bias (today's Nasdaq-100 stocks are capped at Watch). Watch = positive in the holdout but failing a rule. Units: R per trade after share-trading costs (the rotation: % a week above QQQ, after costs).


## Development-data checks

| Setup | Folds positive (of 5) | Entry one bar later | Nearby variants positive | PBO |
|---|---|---|---|---|
| `daily_pullback_uptrend` | 5 | QQQ +0.113 (was +0.063); stocks +0.115 (was +0.140) | 16 of 16 | +0.22 |
| `failed_breakout_15m` | 0 | QQQ -0.422 (was -0.382); stocks -0.784 (was -0.109) | 0 of 6 | – |
| `failed_breakout_1h` | 0 | QQQ -0.045 (was -0.094); stocks -3.690 (was -0.099) | 0 of 6 | +0.00 |
| `orb_15m` | 1 | QQQ -0.155 (was -0.074); stocks -0.074 (was -0.053) | 0 of 8 | – |
| `orb_1h` | 0 | QQQ +0.015 (was +0.050); stocks -0.051 (was -0.033) | 0 of 8 | +0.64 |
| `stochrsi_vol_15m` | 1 | QQQ -0.327 (was -0.155); stocks -0.189 (was -0.182) | 0 of 22 | – |
| `stochrsi_vol_1h` | 3 | QQQ -0.014 (was +0.020); stocks -0.010 (was +0.001) | 12 of 22 | +0.86 |
| `tight_base_breakout` | 5 | QQQ +0.218 (was +0.193); stocks -2.793 (was +0.198) | 16 of 16 | +0.06 |
| `vwap_pullback_15m` | 1 | QQQ +0.069 (was -0.103); stocks -0.287 (was -0.147) | 0 of 8 | – |
| `vwap_pullback_1h` | 0 | QQQ -0.140 (was -0.083); stocks -0.350 (was -0.175) | 0 of 8 | +0.00 |
| `weekly_momentum_rotation` | 5 | stocks (portfolio) +0.005 (was +0.005) | 4 of 4 | +0.86 |

PBO from one set of variants is noisy (on pure noise it ranges 0.05-0.9 around 0.5): read it alongside how many nearby variants stayed positive.

## Holdout use log

0 holdout uses recorded in `backtests/holdout.json`; 0 forced repeats.

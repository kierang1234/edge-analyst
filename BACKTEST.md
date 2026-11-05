# Backtest results (Prompt 4)

**Development data only.** The newest 30% of every timeframe is held out, untouched, for validation (Prompt 5); start dates are in `backtests/holdout.json`. Setups were written in `setups/` and committed before any run. Nothing was tuned after seeing results; any change is a new variant in `backtests/registry.csv`.

Cells read *trades · win rate · expectancy per trade (R)*. Net = after costs. Costs:
- `shares`: QQQ / stock share-trading costs from data/costs.csv (estimates, unconfirmed). No overnight fee. Before 9 Apr 2001 (fractional prices): 0.30% of price round trip.
- `us100_cfd_est`: US Tech 100 CFD: the US100 spread estimate from data/costs.csv scaled to QQQ's price, plus overnight funding of 7%/yr long, 2%/yr short. ASSUMPTION: replace with your Trading 212 figures.

Rules: signals use completed bars; entries fill on a later bar; a bar touching both stop and target counts as stopped; gaps through a stop fill at the open; one trade at a time per symbol; intraday trades are flat at the session close. Random-entry baseline: the same number of trades per market on random eligible bars, same sides, stop distances (in ATRs), targets and exits, 200 runs; the percentile is where the setup's net expectancy sits among them.

Caveats: stocks are today's Nasdaq-100 members (survivorship bias). QQQ stands in for your US Tech 100 CFD. 15-minute history is about 60 days, so 15m results are thin. Under 30 trades means too few to judge.

## Summary

| Setup | TF | Dev data | Gross | Net (shares) | Net (US100 CFD est., QQQ only) | vs random (net) | Verdict |
|---|---|---|---|---|---|---|---|
| `daily_pullback_uptrend` | 1d | 1972-06-01 → 2018-07-17 | 4334 · 53% · +0.150R | 4334 · 52% · +0.125R | 133 · 47% · -0.053R | 94th pct | Made money after costs but no better than random entries (94th percentile) |
| `edge_breakout_score` | 1d | 1972-07-24 → 2018-07-17 | see below | see below | – | – | Too few 'Primed' signals on this universe to compare |
| `failed_breakout_15m` | 15m | 2026-08-13 → 2026-10-09 | 711 · 44% · -0.019R | 711 · 43% · -0.116R | 19 · 21% · -0.390R | 36th pct | Lost money after costs |
| `failed_breakout_1h` | 1h | 2023-12-08 → 2025-12-19 | 7810 · 46% · -0.027R | 7810 · 43% · -0.099R | 257 · 40% · -0.105R | 1st pct | Lost money after costs |
| `orb_15m` | 15m | 2026-08-13 → 2026-10-09 | 1002 · 48% · -0.016R | 1002 · 46% · -0.055R | 40 · 45% · -0.103R | 24th pct | Lost money after costs |
| `orb_1h` | 1h | 2023-12-08 → 2025-12-19 | 11500 · 49% · +0.005R | 11500 · 47% · -0.039R | 437 · 51% · +0.023R | 91st pct | Lost money after costs |
| `stochrsi_vol_15m` | 15m | 2026-08-13 → 2026-10-09 | 141 · 40% · -0.089R | 141 · 39% · -0.180R | 7 · 43% · -0.167R | 12th pct | Lost money after costs |
| `stochrsi_vol_1h` | 1h | 2023-12-08 → 2025-12-19 | 445 · 52% · +0.044R | 445 · 48% · +0.003R | 16 · 50% · +0.016R | 98th pct | Made money after costs and beat 98% of random-entry runs: a candidate for validation (Prompt 5) |
| `tight_base_breakout` | 1d | 1972-06-01 → 2018-07-17 | 1175 · 52% · +0.210R | 1175 · 51% · +0.185R | 13 · 46% · +0.033R | 73rd pct | Made money after costs but no better than random entries (73rd percentile) |
| `vwap_pullback_15m` | 15m | 2026-08-13 → 2026-10-09 | 756 · 42% · +0.067R | 756 · 42% · -0.145R | 38 · 32% · -0.124R | 99th pct | Lost money after costs |
| `vwap_pullback_1h` | 1h | 2023-12-08 → 2025-12-19 | 2155 · 47% · -0.049R | 2155 · 42% · -0.173R | 58 · 47% · -0.096R | 2nd pct | Lost money after costs |
| `weekly_momentum_rotation` | 1w | 1999-03-08 → 2018-06-25 | see below | see below | – | – | Beat QQQ buy-and-hold after costs (39.4% vs 8.1% a year); 100th percentile of random baskets |

## `daily_pullback_uptrend` (1d)

*In an uptrend (above the 200-SMA, rising 50-SMA), a dip that touches the 21-EMA and closes above it resumes the trend.*

Run `daily_pullback_uptrend-20261105-165110` · config `b08d5bbdd470` · 30 markets · holdout from 2018-07-18 · variants of this setup tried so far: 17

| Market | Gross | Net (shares) | Net (CFD est.) |
|---|---|---|---|
| QQQ | 133 · 48% · +0.084R | 133 · 48% · +0.062R | 133 · 47% · -0.053R |
| stocks (pooled) | 4201 · 53% · +0.152R | 4201 · 52% · +0.127R | – |

All: max drawdown 54.99R net, longest losing run 19, profit factor 1.3. Sides: long 4334 · 52% · +0.125R. Exits: stop 1732, tp1+time 1576, time 728, tp2 283, end_of_data 8, tp1+end_of_data 7.
Random entries with the same exits: gross +0.126R, net +0.101R per trade (setup at the 95th percentile gross, 94th net).
Buy-and-hold over the same window: QQQ +298.2%, median stock +10911.5%; average 15-bar return +1.664% (median stock).

## `edge_breakout_score` (1d)

*Edge Breakout's 'Primed' stocks (score 65+) do better than 'Building' (45-64) and 'Weak' (<45) on the app's own swing plan.*

Run `edge_breakout_score-20261105-165114` · config `39e6702f9055` · 39 markets · holdout from 2018-07-18 · variants of this setup tried so far: 1

| Bucket | Signals | Trades | Gross | Net | Next day (net %) | 5 days (net %) | 5 days up |
|---|---|---|---|---|---|---|---|
| Primed | 0 | 0 | – | – | – | – | –% |
| Building | 64 | 41 | 41 · 61% · +0.471R | 41 · 61% · +0.449R | 0.224 | 1.304 | 56.2% |
| Weak | 56638 | 5022 | 5022 · 50% · +0.182R | 5022 · 50% · +0.160R | -0.046 | 0.123 | 51.0% |

Left out (can't be rebuilt from history): 30-min volume acceleration, 5-min volume spikes, short interest, earnings dates. Caveats: share count is today's (look-ahead); VWAP only where hourly bars exist (~last 3 years); fixed list of large US stocks, not the app's whole-market movers (survivorship bias).

## `failed_breakout_15m` (15m)

*A break of the prior day's high (low) that closes back inside within 2 bars reverses.*

Run `failed_breakout_15m-20261105-165125` · config `6fb870ec5e1c` · 31 markets · holdout from 2026-10-11 · variants of this setup tried so far: 7

| Market | Gross | Net (shares) | Net (CFD est.) |
|---|---|---|---|
| QQQ | 19 · 21% · -0.368R | 19 · 21% · -0.382R | 19 · 21% · -0.390R |
| stocks (pooled) | 692 · 44% · -0.010R | 692 · 43% · -0.109R | – |

All: max drawdown 87.96R net, longest losing run 11, profit factor 0.74. Sides: long 350 · 47% · -0.038R, short 361 · 38% · -0.192R. Exits: session_close 271, stop 248, tp1+session_close 123, tp2 69.
Random entries with the same exits: gross -0.006R, net -0.102R per trade (setup at the 36th percentile gross, 36th net).
Buy-and-hold over the same window: QQQ +3.2%, median stock +2.7%; average 18-bar return +0.051% (median stock).

## `failed_breakout_1h` (1h)

*Same as failed_breakout_15m on hourly bars.*

Run `failed_breakout_1h-20261105-165255` · config `9fcdc35a511c` · 31 markets · holdout from 2025-12-21 · variants of this setup tried so far: 7

| Market | Gross | Net (shares) | Net (CFD est.) |
|---|---|---|---|
| QQQ | 257 · 41% · -0.082R | 257 · 40% · -0.096R | 257 · 40% · -0.105R |
| stocks (pooled) | 7553 · 46% · -0.025R | 7553 · 43% · -0.099R | – |

All: max drawdown 786.68R net, longest losing run 17, profit factor 0.71. Sides: long 3710 · 44% · -0.091R, short 4100 · 42% · -0.107R. Exits: session_close 4905, stop 1591, tp1+session_close 917, tp2 397.
Random entries with the same exits: gross -0.006R, net -0.076R per trade (setup at the 0th percentile gross, 1st net).
Buy-and-hold over the same window: QQQ +57.4%, median stock +58.4%; average 5-bar return +0.075% (median stock).

## `orb_15m` (15m)

*A break of the 09:30-10:00 opening range keeps going in the break's direction.*

Run `orb_15m-20261105-165308` · config `9e6299a7ab6f` · 31 markets · holdout from 2026-10-11 · variants of this setup tried so far: 9

| Market | Gross | Net (shares) | Net (CFD est.) |
|---|---|---|---|
| QQQ | 40 · 45% · -0.089R | 40 · 45% · -0.098R | 40 · 45% · -0.103R |
| stocks (pooled) | 962 · 48% · -0.013R | 962 · 46% · -0.054R | – |

All: max drawdown 64.64R net, longest losing run 16, profit factor 0.82. Sides: long 492 · 49% · -0.017R, short 510 · 43% · -0.093R. Exits: session_close 655, stop 178, tp1+session_close 138, tp2 29, oco_both_sides 2.
Random entries with the same exits: gross -0.005R, net -0.041R per trade (setup at the 28th percentile gross, 24th net).
Buy-and-hold over the same window: QQQ +3.2%, median stock +2.7%; average 23-bar return +0.070% (median stock).

## `orb_1h` (1h)

*A break of the first hour's range keeps going in the break's direction.*

Run `orb_1h-20261105-171245` · config `609d7bf210d5` · 31 markets · holdout from 2025-12-21 · variants of this setup tried so far: 9

| Market | Gross | Net (shares) | Net (CFD est.) |
|---|---|---|---|
| QQQ | 437 · 51% · +0.039R | 437 · 51% · +0.029R | 437 · 51% · +0.023R |
| stocks (pooled) | 11063 · 49% · +0.004R | 11063 · 46% · -0.041R | – |

All: max drawdown 459.54R net, longest losing run 38, profit factor 0.87. Sides: long 6040 · 48% · -0.042R, short 5460 · 45% · -0.034R. Exits: session_close 7902, stop 1587, tp1+session_close 1537, tp2 337, oco_both_sides 137.
Random entries with the same exits: gross -0.002R, net -0.047R per trade (setup at the 84th percentile gross, 91st net).
Buy-and-hold over the same window: QQQ +57.4%, median stock +58.4%; average 6-bar return +0.090% (median stock).

## `stochrsi_vol_15m` (15m)

*Stoch RSI turning up from oversold, with the trend (above the 50-EMA) and on above-normal volume for the time of day, leads to a bounce. Standard version, chosen by the user before testing.*

Run `stochrsi_vol_15m-20261105-171251` · config `ca902fb18af6` · 31 markets · holdout from 2026-10-11 · variants of this setup tried so far: 23

| Market | Gross | Net (shares) | Net (CFD est.) |
|---|---|---|---|
| QQQ | 7 · 43% · -0.137R | 7 · 43% · -0.155R | 7 · 43% · -0.167R |
| stocks (pooled) | 134 · 40% · -0.087R | 134 · 39% · -0.182R | – |

All: max drawdown 25.42R net, longest losing run 8, profit factor 0.65. Sides: long 77 · 34% · -0.254R, short 64 · 45% · -0.092R. Exits: session_close 59, stop 52, time 20, tp1 10.
Random entries with the same exits: gross -0.005R, net -0.096R per trade (setup at the 13th percentile gross, 12th net).
Buy-and-hold over the same window: QQQ +3.2%, median stock +2.7%; average 6-bar return +0.018% (median stock).

## `stochrsi_vol_1h` (1h)

*Same as stochrsi_vol_15m on hourly bars.*

Run `stochrsi_vol_1h-20261105-171307` · config `706a93994c58` · 31 markets · holdout from 2025-12-21 · variants of this setup tried so far: 23

| Market | Gross | Net (shares) | Net (CFD est.) |
|---|---|---|---|
| QQQ | 16 · 50% · +0.027R | 16 · 50% · +0.020R | 16 · 50% · +0.016R |
| stocks (pooled) | 429 · 52% · +0.044R | 429 · 48% · +0.003R | – |

All: max drawdown 21.21R net, longest losing run 13, profit factor 1.01. Sides: long 206 · 43% · -0.043R, short 239 · 52% · +0.043R. Exits: session_close 357, stop 74, tp1 14.
Random entries with the same exits: gross -0.004R, net -0.052R per trade (setup at the 96th percentile gross, 98th net).
Buy-and-hold over the same window: QQQ +57.4%, median stock +58.4%; average 4-bar return +0.060% (median stock).

## `tight_base_breakout` (1d)

*A close above a tight 15-day base on 1.5x normal volume, above the 50-SMA, starts a move.*

Run `tight_base_breakout-20261105-174446` · config `de42685ac948` · 30 markets · holdout from 2018-07-18 · variants of this setup tried so far: 17

| Market | Gross | Net (shares) | Net (CFD est.) |
|---|---|---|---|
| QQQ | 13 · 54% · +0.208R | 13 · 54% · +0.193R | 13 · 46% · +0.033R |
| stocks (pooled) | 1162 · 52% · +0.210R | 1162 · 51% · +0.185R | – |

All: max drawdown 17.97R net, longest losing run 14, profit factor 1.43. Sides: long 1175 · 51% · +0.185R. Exits: time 540, stop 431, tp1+time 166, tp2 36, end_of_data 2.
Random entries with the same exits: gross +0.183R, net +0.161R per trade (setup at the 76th percentile gross, 73rd net).
Buy-and-hold over the same window: QQQ +298.2%, median stock +10911.5%; average 20-bar return +2.208% (median stock).

## `vwap_pullback_15m` (15m)

*In a session trending above (below) VWAP, a pullback that touches VWAP and holds resumes the trend.*

Run `vwap_pullback_15m-20261105-180045` · config `1f3aee9f182d` · 31 markets · holdout from 2026-10-11 · variants of this setup tried so far: 9

| Market | Gross | Net (shares) | Net (CFD est.) |
|---|---|---|---|
| QQQ | 38 · 34% · -0.069R | 38 · 34% · -0.103R | 38 · 32% · -0.124R |
| stocks (pooled) | 718 · 42% · +0.075R | 718 · 42% · -0.147R | – |

All: max drawdown 116.82R net, longest losing run 12, profit factor 0.75. Sides: long 374 · 44% · -0.113R, short 382 · 39% · -0.176R. Exits: stop 419, tp2 216, tp1+session_close 77, session_close 44.
Random entries with the same exits: gross -0.013R, net -0.221R per trade (setup at the 100th percentile gross, 99th net).
Buy-and-hold over the same window: QQQ +3.2%, median stock +2.7%; average 4-bar return +0.012% (median stock).

## `vwap_pullback_1h` (1h)

*Same as vwap_pullback_15m on hourly bars.*

Run `vwap_pullback_1h-20261105-181041` · config `49b8374f327d` · 31 markets · holdout from 2025-12-21 · variants of this setup tried so far: 9

| Market | Gross | Net (shares) | Net (CFD est.) |
|---|---|---|---|
| QQQ | 58 · 53% · -0.062R | 58 · 47% · -0.083R | 58 · 47% · -0.096R |
| stocks (pooled) | 2097 · 46% · -0.048R | 2097 · 41% · -0.175R | – |

All: max drawdown 372.8R net, longest losing run 14, profit factor 0.58. Sides: long 1102 · 44% · -0.148R, short 1053 · 39% · -0.199R. Exits: session_close 1225, stop 521, tp1+session_close 317, tp2 92.
Random entries with the same exits: gross -0.009R, net -0.132R per trade (setup at the 2nd percentile gross, 2nd net).
Buy-and-hold over the same window: QQQ +57.4%, median stock +58.4%; average 1-bar return +0.015% (median stock).

## `weekly_momentum_rotation` (1w)

*Holding the 5 stocks with the strongest 26-week return (skipping the last week), rebalanced weekly, beats holding QQQ.*

Run `weekly_momentum_rotation-20261105-181132` · config `cf12f85ac07c` · 29 markets · holdout from 2018-07-12 · variants of this setup tried so far: 5

| | CAGR | Volatility | Sharpe | Max drawdown | Total |
|---|---|---|---|---|---|
| Strategy, gross | 40.1% | 33.2% | 1.19 | 59.4% | 56727% |
| Strategy, net | 39.4% | 33.2% | 1.17 | 59.9% | 51742% |
| QQQ buy-and-hold | 8.1% | 25.7% | 0.44 | 82.9% | 336% |

Random 5-stock baskets from the same list (200 runs): median CAGR 19.3%, 5th-95th 12.8% to 27.3%. The strategy sits at the 100th percentile. Weeks beating QQQ: 57.3%. Average turnover 0.16 of the portfolio a week.

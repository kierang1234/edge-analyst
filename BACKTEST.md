# Backtest results (Prompt 4)

**Development data only.** The newest 30% of every timeframe is held out, untouched, for validation (Prompt 5); start dates are in `backtests/holdout.json`. Setups were written in `setups/` and committed before any run. Nothing was tuned after seeing results; any change is a new variant in `backtests/registry.csv`.

Cells read *trades · win rate · expectancy per trade (R)*. Net = after costs. Costs:
- `shares`: QQQ / stock share-trading costs from data/costs.csv (estimates, unconfirmed). No overnight fee.
- `us100_cfd_est`: US Tech 100 CFD: the US100 spread estimate from data/costs.csv scaled to QQQ's price, plus overnight funding of 7%/yr long, 2%/yr short. ASSUMPTION: replace with your Trading 212 figures.

Rules: signals use completed bars; entries fill on a later bar; a bar touching both stop and target counts as stopped; gaps through a stop fill at the open; one trade at a time per symbol; intraday trades are flat at the session close. Random-entry baseline: the same number of trades per market on random eligible bars, same sides, stop distances (in ATRs), targets and exits, 200 runs; the percentile is where the setup's net expectancy sits among them.

Caveats: stocks are today's Nasdaq-100 members (survivorship bias). QQQ stands in for your US Tech 100 CFD. 15-minute history is about 60 days, so 15m results are thin. Under 30 trades means too few to judge.

## Summary

| Setup | TF | Dev data | Gross | Net (shares) | Net (US100 CFD est., QQQ only) | vs random (net) | Verdict |
|---|---|---|---|---|---|---|---|
| `daily_pullback_uptrend` | 1d | 1972-06-01 → 2018-07-17 | 4334 · 53% · +0.150R | 4334 · 52% · +0.138R | 133 · 47% · -0.052R | 100th pct | Made money after costs and beat 100% of random-entry runs: a candidate for validation (Prompt 5) |
| `edge_breakout_score` | 1d | 1972-07-24 → 2018-07-17 | see below | see below | – | – | Too few 'Primed' signals on this universe to compare |
| `failed_breakout_15m` | 15m | 2026-08-13 → 2026-10-09 | 711 · 44% · -0.019R | 711 · 43% · -0.116R | 19 · 21% · -0.390R | 42nd pct | Lost money after costs |
| `failed_breakout_1h` | 1h | 2023-12-08 → 2025-12-19 | 7818 · 46% · -0.028R | 7818 · 43% · -0.099R | 259 · 40% · -0.103R | 2nd pct | Lost money after costs |
| `orb_15m` | 15m | 2026-08-13 → 2026-10-09 | 1000 · 48% · -0.014R | 1000 · 46% · -0.054R | 39 · 46% · -0.080R | 22nd pct | Lost money after costs |
| `orb_1h` | 1h | 2023-12-08 → 2025-12-19 | 11363 · 49% · +0.014R | 11363 · 47% · -0.030R | 425 · 52% · +0.044R | 99th pct | Lost money after costs |
| `stochrsi_vol_15m` | 15m | 2026-08-13 → 2026-10-09 | 141 · 40% · -0.089R | 141 · 39% · -0.180R | 7 · 43% · -0.167R | 20th pct | Lost money after costs |
| `stochrsi_vol_1h` | 1h | 2023-12-08 → 2025-12-19 | 448 · 51% · +0.042R | 448 · 48% · +0.002R | 16 · 50% · +0.016R | 98th pct | Made money after costs and beat 98% of random-entry runs: a candidate for validation (Prompt 5) |
| `tight_base_breakout` | 1d | 1972-06-01 → 2018-07-17 | 1175 · 52% · +0.210R | 1175 · 51% · +0.198R | 13 · 46% · +0.033R | 76th pct | Made money after costs but no better than random entries (76th percentile) |
| `vwap_pullback_15m` | 15m | 2026-08-13 → 2026-10-09 | 756 · 42% · +0.067R | 756 · 42% · -0.145R | 38 · 32% · -0.124R | 98th pct | Lost money after costs |
| `vwap_pullback_1h` | 1h | 2023-12-08 → 2025-12-19 | 2176 · 47% · -0.049R | 2176 · 42% · -0.172R | 58 · 47% · -0.096R | 3rd pct | Lost money after costs |
| `weekly_momentum_rotation` | 1w | 1999-03-08 → 2018-06-25 | see below | see below | – | – | Beat QQQ buy-and-hold after costs (39.4% vs 8.1% a year); 100th percentile of random baskets |

## `daily_pullback_uptrend` (1d)

*In an uptrend (above the 200-SMA, rising 50-SMA), a dip that touches the 21-EMA and closes above it resumes the trend.*

Run `daily_pullback_uptrend-20261105-155943` · config `b08d5bbdd470` · 30 markets · holdout from 2018-07-18 · variants of this setup tried so far: 1

| Market | Gross | Net (shares) | Net (CFD est.) |
|---|---|---|---|
| QQQ | 133 · 48% · +0.084R | 133 · 48% · +0.063R | 133 · 47% · -0.052R |
| stocks (pooled) | 4201 · 53% · +0.152R | 4201 · 53% · +0.140R | – |

All: max drawdown 53.09R net, longest losing run 19, profit factor 1.33. Sides: long 4334 · 52% · +0.138R. Exits: stop 1732, tp1+time 1576, time 728, tp2 283, end_of_data 8, tp1+end_of_data 7.
Random entries with the same exits: gross +0.116R, net +0.107R per trade (setup at the 100th percentile gross, 100th net).
Buy-and-hold over the same window: QQQ +298.2%, median stock +10911.5%; average 15-bar return +1.664% (median stock).

## `edge_breakout_score` (1d)

*Edge Breakout's 'Primed' stocks (score 65+) do better than 'Building' (45-64) and 'Weak' (<45) on the app's own swing plan.*

Run `edge_breakout_score-20261105-160103` · config `39e6702f9055` · 39 markets · holdout from 2018-07-18 · variants of this setup tried so far: 1

| Bucket | Signals | Trades | Gross | Net | Next day (net %) | 5 days (net %) | 5 days up |
|---|---|---|---|---|---|---|---|
| Primed | 0 | 0 | – | – | – | – | –% |
| Building | 64 | 41 | 41 · 61% · +0.471R | 41 · 61% · +0.462R | 0.224 | 1.304 | 56.2% |
| Weak | 56638 | 5022 | 5022 · 50% · +0.182R | 5022 · 50% · +0.172R | -0.046 | 0.123 | 51.0% |

Left out (can't be rebuilt from history): 30-min volume acceleration, 5-min volume spikes, short interest, earnings dates. Caveats: share count is today's (look-ahead); VWAP only where hourly bars exist (~last 3 years); fixed list of large US stocks, not the app's whole-market movers (survivorship bias).

## `failed_breakout_15m` (15m)

*A break of the prior day's high (low) that closes back inside within 2 bars reverses.*

Run `failed_breakout_15m-20261105-160111` · config `6fb870ec5e1c` · 31 markets · holdout from 2026-10-11 · variants of this setup tried so far: 1

| Market | Gross | Net (shares) | Net (CFD est.) |
|---|---|---|---|
| QQQ | 19 · 21% · -0.368R | 19 · 21% · -0.382R | 19 · 21% · -0.390R |
| stocks (pooled) | 692 · 44% · -0.010R | 692 · 43% · -0.109R | – |

All: max drawdown 87.96R net, longest losing run 11, profit factor 0.74. Sides: long 350 · 47% · -0.038R, short 361 · 38% · -0.192R. Exits: session_close 271, stop 248, tp1+session_close 123, tp2 69.
Random entries with the same exits: gross -0.014R, net -0.110R per trade (setup at the 44th percentile gross, 42nd net).
Buy-and-hold over the same window: QQQ +3.2%, median stock +2.7%; average 18-bar return +0.051% (median stock).

## `failed_breakout_1h` (1h)

*Same as failed_breakout_15m on hourly bars.*

Run `failed_breakout_1h-20261105-160221` · config `9fcdc35a511c` · 31 markets · holdout from 2025-12-21 · variants of this setup tried so far: 1

| Market | Gross | Net (shares) | Net (CFD est.) |
|---|---|---|---|
| QQQ | 259 · 41% · -0.080R | 259 · 40% · -0.094R | 259 · 40% · -0.103R |
| stocks (pooled) | 7559 · 46% · -0.026R | 7559 · 43% · -0.099R | – |

All: max drawdown 787.84R net, longest losing run 17, profit factor 0.71. Sides: long 3710 · 44% · -0.091R, short 4108 · 42% · -0.107R. Exits: session_close 4893, stop 1607, tp1+session_close 913, tp2 405.
Random entries with the same exits: gross -0.006R, net -0.080R per trade (setup at the 0th percentile gross, 2nd net).
Buy-and-hold over the same window: QQQ +57.4%, median stock +58.4%; average 5-bar return +0.075% (median stock).

## `orb_15m` (15m)

*A break of the 09:30-10:00 opening range keeps going in the break's direction.*

Run `orb_15m-20261105-160232` · config `9e6299a7ab6f` · 31 markets · holdout from 2026-10-11 · variants of this setup tried so far: 1

| Market | Gross | Net (shares) | Net (CFD est.) |
|---|---|---|---|
| QQQ | 39 · 46% · -0.066R | 39 · 46% · -0.074R | 39 · 46% · -0.080R |
| stocks (pooled) | 961 · 48% · -0.012R | 961 · 46% · -0.053R | – |

All: max drawdown 62.58R net, longest losing run 12, profit factor 0.82. Sides: long 490 · 49% · -0.013R, short 510 · 43% · -0.093R. Exits: session_close 655, stop 178, tp1+session_close 138, tp2 29.
Random entries with the same exits: gross -0.006R, net -0.042R per trade (setup at the 29th percentile gross, 22nd net).
Buy-and-hold over the same window: QQQ +3.2%, median stock +2.7%; average 23-bar return +0.070% (median stock).

## `orb_1h` (1h)

*A break of the first hour's range keeps going in the break's direction.*

Run `orb_1h-20261105-160407` · config `609d7bf210d5` · 31 markets · holdout from 2025-12-21 · variants of this setup tried so far: 1

| Market | Gross | Net (shares) | Net (CFD est.) |
|---|---|---|---|
| QQQ | 425 · 52% · +0.060R | 425 · 52% · +0.050R | 425 · 52% · +0.044R |
| stocks (pooled) | 10938 · 49% · +0.012R | 10938 · 47% · -0.033R | – |

All: max drawdown 354.74R net, longest losing run 36, profit factor 0.9. Sides: long 5903 · 48% · -0.025R, short 5460 · 45% · -0.034R. Exits: session_close 7834, stop 1640, tp1+session_close 1544, tp2 345.
Random entries with the same exits: gross -0.000R, net -0.045R per trade (setup at the 98th percentile gross, 99th net).
Buy-and-hold over the same window: QQQ +57.4%, median stock +58.4%; average 6-bar return +0.090% (median stock).

## `stochrsi_vol_15m` (15m)

*Stoch RSI turning up from oversold, with the trend (above the 50-EMA) and on above-normal volume for the time of day, leads to a bounce. Standard version, chosen by the user before testing.*

Run `stochrsi_vol_15m-20261105-160411` · config `ca902fb18af6` · 31 markets · holdout from 2026-10-11 · variants of this setup tried so far: 1

| Market | Gross | Net (shares) | Net (CFD est.) |
|---|---|---|---|
| QQQ | 7 · 43% · -0.137R | 7 · 43% · -0.155R | 7 · 43% · -0.167R |
| stocks (pooled) | 134 · 40% · -0.087R | 134 · 39% · -0.182R | – |

All: max drawdown 25.42R net, longest losing run 8, profit factor 0.65. Sides: long 77 · 34% · -0.254R, short 64 · 45% · -0.092R. Exits: session_close 59, stop 52, time 20, tp1 10.
Random entries with the same exits: gross -0.025R, net -0.117R per trade (setup at the 20th percentile gross, 20th net).
Buy-and-hold over the same window: QQQ +3.2%, median stock +2.7%; average 6-bar return +0.018% (median stock).

## `stochrsi_vol_1h` (1h)

*Same as stochrsi_vol_15m on hourly bars.*

Run `stochrsi_vol_1h-20261105-160419` · config `706a93994c58` · 31 markets · holdout from 2025-12-21 · variants of this setup tried so far: 1

| Market | Gross | Net (shares) | Net (CFD est.) |
|---|---|---|---|
| QQQ | 16 · 50% · +0.027R | 16 · 50% · +0.020R | 16 · 50% · +0.016R |
| stocks (pooled) | 432 · 51% · +0.043R | 432 · 48% · +0.001R | – |

All: max drawdown 21.59R net, longest losing run 13, profit factor 1.01. Sides: long 207 · 42% · -0.043R, short 241 · 52% · +0.041R. Exits: session_close 359, stop 75, tp1 14.
Random entries with the same exits: gross +0.001R, net -0.052R per trade (setup at the 93rd percentile gross, 98th net).
Buy-and-hold over the same window: QQQ +57.4%, median stock +58.4%; average 4-bar return +0.060% (median stock).

## `tight_base_breakout` (1d)

*A close above a tight 15-day base on 1.5x normal volume, above the 50-SMA, starts a move.*

Run `tight_base_breakout-20261105-160439` · config `de42685ac948` · 30 markets · holdout from 2018-07-18 · variants of this setup tried so far: 1

| Market | Gross | Net (shares) | Net (CFD est.) |
|---|---|---|---|
| QQQ | 13 · 54% · +0.208R | 13 · 54% · +0.193R | 13 · 46% · +0.033R |
| stocks (pooled) | 1162 · 52% · +0.210R | 1162 · 51% · +0.198R | – |

All: max drawdown 17.97R net, longest losing run 14, profit factor 1.46. Sides: long 1175 · 51% · +0.198R. Exits: time 540, stop 431, tp1+time 166, tp2 36, end_of_data 2.
Random entries with the same exits: gross +0.188R, net +0.180R per trade (setup at the 78th percentile gross, 76th net).
Buy-and-hold over the same window: QQQ +298.2%, median stock +10911.5%; average 20-bar return +2.208% (median stock).

## `vwap_pullback_15m` (15m)

*In a session trending above (below) VWAP, a pullback that touches VWAP and holds resumes the trend.*

Run `vwap_pullback_15m-20261105-160447` · config `1f3aee9f182d` · 31 markets · holdout from 2026-10-11 · variants of this setup tried so far: 1

| Market | Gross | Net (shares) | Net (CFD est.) |
|---|---|---|---|
| QQQ | 38 · 34% · -0.069R | 38 · 34% · -0.103R | 38 · 32% · -0.124R |
| stocks (pooled) | 718 · 42% · +0.075R | 718 · 42% · -0.147R | – |

All: max drawdown 116.82R net, longest losing run 12, profit factor 0.75. Sides: long 374 · 44% · -0.113R, short 382 · 39% · -0.176R. Exits: stop 419, tp2 216, tp1+session_close 77, session_close 44.
Random entries with the same exits: gross -0.021R, net -0.227R per trade (setup at the 99th percentile gross, 98th net).
Buy-and-hold over the same window: QQQ +3.2%, median stock +2.7%; average 4-bar return +0.012% (median stock).

## `vwap_pullback_1h` (1h)

*Same as vwap_pullback_15m on hourly bars.*

Run `vwap_pullback_1h-20261105-160513` · config `49b8374f327d` · 31 markets · holdout from 2025-12-21 · variants of this setup tried so far: 1

| Market | Gross | Net (shares) | Net (CFD est.) |
|---|---|---|---|
| QQQ | 58 · 53% · -0.062R | 58 · 47% · -0.083R | 58 · 47% · -0.096R |
| stocks (pooled) | 2118 · 46% · -0.049R | 2118 · 41% · -0.175R | – |

All: max drawdown 374.78R net, longest losing run 14, profit factor 0.57. Sides: long 1121 · 44% · -0.148R, short 1055 · 39% · -0.198R. Exits: session_close 1240, stop 524, tp1+session_close 321, tp2 91.
Random entries with the same exits: gross -0.006R, net -0.136R per trade (setup at the 1st percentile gross, 3rd net).
Buy-and-hold over the same window: QQQ +57.4%, median stock +58.4%; average 1-bar return +0.015% (median stock).

## `weekly_momentum_rotation` (1w)

*Holding the 5 stocks with the strongest 26-week return (skipping the last week), rebalanced weekly, beats holding QQQ.*

Run `weekly_momentum_rotation-20261105-160603` · config `cf12f85ac07c` · 29 markets · holdout from 2018-07-12 · variants of this setup tried so far: 1

| | CAGR | Volatility | Sharpe | Max drawdown | Total |
|---|---|---|---|---|---|
| Strategy, gross | 40.1% | 33.2% | 1.19 | 59.4% | 56727% |
| Strategy, net | 39.4% | 33.2% | 1.17 | 59.9% | 51742% |
| QQQ buy-and-hold | 8.1% | 25.7% | 0.44 | 82.9% | 336% |

Random 5-stock baskets from the same list (200 runs): median CAGR 19.3%, 5th-95th 12.8% to 27.3%. The strategy sits at the 100th percentile. Weeks beating QQQ: 57.3%. Average turnover 0.16 of the portfolio a week.

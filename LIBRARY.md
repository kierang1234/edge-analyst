# Backtest library (QQQ as the US100 proxy)

1018 trades from the pre-registered setups' development runs: **in-sample (development)**, costs: estimated US100 CFD costs (unconfirmed, data/costs.csv). QQQ is a labelled proxy for the Trading 212 US Tech 100 CFD. Dates: 15m 2026-08-13 to 2026-10-09, 1h 2023-12-08 to 2025-12-19, 1d 1999-03-10 to 2018-07-17.

Browse every trade with its chart on the site: **Library** button. Rebuild: `python -m quantscreen.bt library`.

## Confluence study (pooled, all setups)

In-sample (development data), 61 comparisons: at a 95% interval about 3 would look 'clear' by chance alone. A confluence that helps here must be written into a new pre-registered setup and proven on fresh data (the forward test) before it counts.

| Confluence | Trades with / without | Win % with / without | Expectancy with / without | Difference (95% interval) |
|---|---|---|---|---|
| VWAP | 692 / 180 | 46.0 / 43.3 | -0.038 / -0.076 | +0.038 (-0.110 to +0.193) |
| Prior-day high/low | 275 / 741 | 45.8 / 45.5 | -0.060 / -0.041 | -0.019 (-0.135 to +0.094) |
| Opening range | 142 / 729 | 43.0 / 46.0 | -0.120 / -0.030 | -0.090 (-0.215 to +0.038) |
| Higher-timeframe trend | 551 / 391 | 49.5 / 42.2 | -0.002 / -0.067 | +0.064 (-0.037 to +0.169) |
| Order block / FVG | 369 / 647 | 50.7 / 42.7 | -0.012 / -0.066 | +0.054 (-0.054 to +0.166) |
| Liquidity sweep | 294 / 720 | 42.9 / 46.7 | -0.074 / -0.035 | -0.038 (-0.150 to +0.073) |
| Volume / RVOL | 100 / 900 | 49.0 / 45.2 | +0.019 / -0.054 | +0.074 (-0.090 to +0.239) |
| Key level | 282 / 736 | 39.7 / 48.0 | -0.091 / -0.028 | -0.063 (-0.169 to +0.048) |
| EMA stack | 453 / 553 | 48.3 / 42.7 | -0.035 / -0.065 | +0.030 (-0.074 to +0.133) |

## By setup

| Setup | Trades | Win % | Expectancy (R) |
|---|---|---|---|
| orb_15m | 40 | 45.0 | -0.103 |
| vwap_pullback_15m | 38 | 31.6 | -0.124 |
| failed_breakout_15m | 19 | 21.1 | -0.391 |
| stochrsi_vol_15m | 7 | 42.9 | -0.167 |
| orb_1h | 437 | 50.8 | +0.023 |
| failed_breakout_1h | 257 | 39.7 | -0.105 |
| stochrsi_vol_1h | 16 | 50.0 | +0.016 |
| vwap_pullback_1h | 58 | 46.6 | -0.096 |
| daily_pullback_uptrend | 133 | 47.4 | -0.053 |
| tight_base_breakout | 13 | 46.2 | +0.033 |

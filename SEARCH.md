# Strategy search

Trying many ideas until one looks good finds luck. So: every idea is built and judged on development data only (bars before 2024-01-01); every strategy x market group tried is logged in research/search/ledger.csv and the bar rises with the count; finalists get ONE look at the locked data (2024-01-01 to 2026-11-20).

Development data: bars before 2024-01-01. Locked: 2024-01-01 to 2026-11-21 (one look per finalist).

## Round 1 (19 cells in the search so far; strict level 0.99737)

| ID | Strategy | Markets | Trades | Win % | Gross R | Net R | 95% interval | Strict interval | Random pctl | Finalist |
|---|---|---|---|---|---|---|---|---|---|---|
| X101 | Opening-range breakout with the trend, wide stop | cfd_proxies | 0 | | | | | | | no |
| X101 | Opening-range breakout with the trend, wide stop | cfd_new | 0 | | | | | | | no |
| X101 | Opening-range breakout with the trend, wide stop | nasdaq_stocks | 0 | | | | | | | no |
| X102 | Previous day's high/low break with the trend, wide stop | cfd_proxies | 0 | | | | | | | no |
| X102 | Previous day's high/low break with the trend, wide stop | cfd_new | 0 | | | | | | | no |
| X102 | Previous day's high/low break with the trend, wide stop | nasdaq_stocks | 0 | | | | | | | no |
| X103 | Gap and go with the trend, wide stop | cfd_proxies | 23 | 26.1 | -0.127 | -0.170 | -0.641 to +0.504 | -0.760 to +0.897 | 23.0 | no |
| X103 | Gap and go with the trend, wide stop | cfd_new | 0 | | | | | | | no |
| X103 | Gap and go with the trend, wide stop | nasdaq_stocks | 0 | | | | | | | no |
| X104 | Gap fade, wide stop | cfd_proxies | 0 | | | | | | | no |
| X104 | Gap fade, wide stop | cfd_new | 0 | | | | | | | no |
| X104 | Gap fade, wide stop | nasdaq_stocks | 0 | | | | | | | no |
| X105 | VWAP trend at 10:45, wide stop | cfd_proxies | 0 | | | | | | | no |
| X105 | VWAP trend at 10:45, wide stop | cfd_new | 0 | | | | | | | no |
| X105 | VWAP trend at 10:45, wide stop | nasdaq_stocks | 0 | | | | | | | no |
| X106 | Time-series momentum: above the 200-day average (Invest) | etfs | 1630 | 25.2 | +0.115 | +0.069 | -0.005 to +0.150 | -0.030 to +0.197 | 96.0 | no |
| X106 | Time-series momentum: above the 200-day average (Invest) | stocks | 18635 | 25.5 | +0.243 | +0.213 | +0.168 to +0.262 | +0.137 to +0.289 | 100.0 | YES |
| X107 | 52-week-high breakout (Invest) | etfs | 143 | 27.3 | -0.207 | -0.270 | -0.465 to -0.053 | -0.549 to +0.049 | 0.0 | no |
| X107 | 52-week-high breakout (Invest) | stocks | 24992 | 38.6 | +0.136 | +0.088 | +0.056 to +0.119 | +0.040 to +0.136 | 0.0 | no |

## Round 10 (57 cells in the search so far; strict level 0.99912)

| ID | Strategy | Markets | Trades | Win % | Gross R | Net R | 95% interval | Strict interval | Random pctl | Finalist |
|---|---|---|---|---|---|---|---|---|---|---|
| X1001 | Deep entry (79%), only setups with a stop at least 1 ATR from the entry | cfd_proxies | 18 | 27.8 | -0.147 | -0.287 | -0.769 to +0.428 | -0.942 to +0.751 | 22.0 | no |
| X1001 | Deep entry (79%), only setups with a stop at least 1 ATR from the entry | cfd_new | 0 | | | | | | | no |

## Round 11 (58 cells in the search so far; strict level 0.99914)

| ID | Strategy | Markets | Trades | Win % | Gross R | Net R | 95% interval | Strict interval | Random pctl | Finalist |
|---|---|---|---|---|---|---|---|---|---|---|
| X1101 | Down-day reversal day trade (CFD proxies) | cfd_proxies | 0 | | | | | | | no |

## Round 12 (60 cells in the search so far; strict level 0.99917)

| ID | Strategy | Markets | Trades | Win % | Gross R | Net R | 95% interval | Strict interval | Random pctl | Finalist |
|---|---|---|---|---|---|---|---|---|---|---|
| X1201 | S43 at market: next-bar open entry, 1R/2R or FVG-equilibrium target (CFD proxies) | cfd_proxies | 0 | | | | | | | no |
| X1202 | S25 at market: next-bar open entry, 1R/2R or FVG-equilibrium target (CFD proxies) | cfd_proxies | 0 | | | | | | | no |

## Round 14 (61 cells in the search so far; strict level 0.99918)

| ID | Strategy | Markets | Trades | Win % | Gross R | Net R | 95% interval | Strict interval | Random pctl | Finalist |
|---|---|---|---|---|---|---|---|---|---|---|
| X1401 | S43 with a wider stop floor (1 ATR minimum), limit entry unchanged (CFD proxies) | cfd_proxies | 187 | 47.6 | +0.162 | +0.066 | -0.090 to +0.218 | -0.192 to +0.306 | 100.0 | no |

## Round 15 (62 cells in the search so far; strict level 0.99919)

| ID | Strategy | Markets | Trades | Win % | Gross R | Net R | 95% interval | Strict interval | Random pctl | Finalist |
|---|---|---|---|---|---|---|---|---|---|---|
| X1501 | The user's key-level break and retest (CFD proxies, 15m) | cfd_proxies | 0 | | | | | | | no |

## Round 16 (65 cells in the search so far; strict level 0.99923)

| ID | Strategy | Markets | Trades | Win % | Gross R | Net R | 95% interval | Strict interval | Random pctl | Finalist |
|---|---|---|---|---|---|---|---|---|---|---|
| X1601 | The user's sweep + FVG equilibrium model, quick exits (15m, stop at least 1 ATR, CFD proxies) | cfd_proxies | 201 | 57.7 | +0.138 | +0.072 | -0.044 to +0.188 | -0.109 to +0.269 | 100.0 | no |
| X1602 | The user's sweep + FVG equilibrium model, quick exits (5m, stop at least 1 ATR, CFD proxies) | cfd_proxies | 0 | | | | | | | no |
| X1603 | The user's sweep + FVG equilibrium model, quick exits (15m, stop at least 0.5 ATR, CFD proxies) | cfd_proxies | 148 | 61.5 | +0.231 | +0.154 | +0.021 to +0.277 | -0.085 to +0.375 | 100.0 | no |

## Round 17 (68 cells in the search so far; strict level 0.99926)

| ID | Strategy | Markets | Trades | Win % | Gross R | Net R | 95% interval | Strict interval | Random pctl | Finalist |
|---|---|---|---|---|---|---|---|---|---|---|
| X1701 | Big-move opening drive with the daily trend, wide stop, hold or trail (15m, CFD proxies) | cfd_proxies | 0 | | | | | | | no |
| X1702 | Big-move midday trend-day continuation with the daily trend, wide stop, hold or trail (15m, CFD proxies) | cfd_proxies | 33 | 36.4 | -0.160 | -0.241 | -0.449 to -0.008 | -0.565 to +0.144 | 20.0 | no |
| X1703 | The user's key-level break and retest with the user's own trade management: cut a trade not in profit after 2 bars, quick target (15m, CFD proxies) | cfd_proxies | 0 | | | | | | | no |

## Round 18 (69 cells in the search so far; strict level 0.99928)

| ID | Strategy | Markets | Trades | Win % | Gross R | Net R | 95% interval | Strict interval | Random pctl | Finalist |
|---|---|---|---|---|---|---|---|---|---|---|
| X1801 | Decision engine signals with stable entries and larger stops (15m, CFD proxies) | cfd_proxies | 0 | | | | | | | no |

## Round 19 (70 cells in the search so far; strict level 0.99929)

| ID | Strategy | Markets | Trades | Win % | Gross R | Net R | 95% interval | Strict interval | Random pctl | Finalist |
|---|---|---|---|---|---|---|---|---|---|---|
| X1901 | Dip-buy in an uptrend on 180 ETFs (E20's frozen rule, Invest shares) | etfs_180 | 0 | | | | | | | no |

## Round 2 (27 cells in the search so far; strict level 0.99815)

| ID | Strategy | Markets | Trades | Win % | Gross R | Net R | 95% interval | Strict interval | Random pctl | Finalist |
|---|---|---|---|---|---|---|---|---|---|---|
| X201 | Turn-of-the-month day trade | cfd_proxies | 0 | | | | | | | no |
| X201 | Turn-of-the-month day trade | cfd_new | 0 | | | | | | | no |
| X201 | Turn-of-the-month day trade | nasdaq_stocks | 0 | | | | | | | no |
| X202 | Day before a US market holiday, day trade | cfd_proxies | 32 | 50.0 | -0.154 | -0.176 | -0.530 to +0.178 | -0.682 to +0.198 | 3.0 | no |
| X202 | Day before a US market holiday, day trade | cfd_new | 135 | 51.9 | +0.044 | +0.009 | -0.151 to +0.156 | -0.263 to +0.226 | 92.0 | no |
| X202 | Day before a US market holiday, day trade | nasdaq_stocks | 0 | | | | | | | no |
| X203 | Monthly trend: above the 10-month average and up on the year (Invest) | etfs | 420 | 36.9 | +0.411 | +0.367 | +0.073 to +0.703 | -0.079 to +0.942 | 96.0 | no |
| X203 | Monthly trend: above the 10-month average and up on the year (Invest) | asset_classes | 130 | 35.4 | +0.448 | +0.403 | -0.019 to +0.853 | -0.254 to +1.068 | 80.0 | no |

## Round 20 (71 cells in the search so far; strict level 0.9993)

| ID | Strategy | Markets | Trades | Win % | Gross R | Net R | 95% interval | Strict interval | Random pctl | Finalist |
|---|---|---|---|---|---|---|---|---|---|---|
| X2001 | The engine's re-entry cards traded the way the user's winning trades were: early New York session, quick target, out within 75 minutes (15m, CFD proxies) | cfd_proxies | 0 | | | | | | | no |

## Round 21 (72 cells in the search so far; strict level 0.99931)

| ID | Strategy | Markets | Trades | Win % | Gross R | Net R | 95% interval | Strict interval | Random pctl | Finalist |
|---|---|---|---|---|---|---|---|---|---|---|
| X2101 | Momentum rotation, top 3 of 18 commodities (B3's frozen rule) | commodities | 36 | 33.3 | -0.176 | -0.252 | -0.502 to +0.037 | -0.670 to +0.235 | 11.0 | no |

## Round 22 (74 cells in the search so far; strict level 0.99932)

| ID | Strategy | Markets | Trades | Win % | Gross R | Net R | 95% interval | Strict interval | Random pctl | Finalist |
|---|---|---|---|---|---|---|---|---|---|---|
| X2201 | Gold channel breakout swing (20-day, 3 ATR trail, long and short) | gold | 0 | | | | | | | no |
| X2202 | Gold weekly swing with a weakening dollar (long and short) | gold | 0 | | | | | | | no |

## Round 23 (76 cells in the search so far; strict level 0.99934)

| ID | Strategy | Markets | Trades | Win % | Gross R | Net R | 95% interval | Strict interval | Random pctl | Finalist |
|---|---|---|---|---|---|---|---|---|---|---|
| X2301 | Gold channel breakout, 3-session hold (long and short) | gold | 0 | | | | | | | no |
| X2302 | Gold weekly signal with a weakening dollar, 3-session hold (long and short) | gold | 0 | | | | | | | no |

## Round 24 (78 cells in the search so far; strict level 0.99936)

| ID | Strategy | Markets | Trades | Win % | Gross R | Net R | 95% interval | Strict interval | Random pctl | Finalist |
|---|---|---|---|---|---|---|---|---|---|---|
| X2401 | Gold channel breakout, long hold as Invest shares (3 ATR stop, 4 ATR trail, up to a year) | gold | 48 | 45.8 | +0.335 | +0.242 | -0.128 to +0.628 | -0.348 to +0.912 | 89.0 | no |
| X2402 | Gold monthly trend (above the 10-month average and up on the year), Invest shares | gold | 0 | | | | | | | no |

## Round 25 (80 cells in the search so far; strict level 0.99938)

| ID | Strategy | Markets | Trades | Win % | Gross R | Net R | 95% interval | Strict interval | Random pctl | Finalist |
|---|---|---|---|---|---|---|---|---|---|---|
| X2501 | Channel breakout long hold on ETFs as Invest shares (X2401's rule unchanged) | etfs | 1785 | 41.0 | +0.211 | +0.145 | +0.044 to +0.244 | -0.012 to +0.335 | 98.0 | no |
| X2501 | Channel breakout long hold on ETFs as Invest shares (X2401's rule unchanged) | etfs_wide | 5990 | 39.9 | +0.315 | +0.182 | +0.072 to +0.308 | +0.004 to +0.432 | 100.0 | YES |

## Round 26 (81 cells in the search so far; strict level 0.99938)

| ID | Strategy | Markets | Trades | Win % | Gross R | Net R | 95% interval | Strict interval | Random pctl | Finalist |
|---|---|---|---|---|---|---|---|---|---|---|
| X2601 | Momentum rotation, top 10 of 176 ETFs as Invest shares (B3's rule) | etfs_176 | 554 | 45.1 | +0.141 | +0.095 | -0.059 to +0.256 | -0.175 to +0.361 | 40.0 | no |

## Round 27 (82 cells in the search so far; strict level 0.99939)

| ID | Strategy | Markets | Trades | Win % | Gross R | Net R | 95% interval | Strict interval | Random pctl | Finalist |
|---|---|---|---|---|---|---|---|---|---|---|
| X2701 | Breakout long hold on US stocks as Invest shares (X2501's rule unchanged) | stocks | 58874 | 40.2 | +0.187 | +0.145 | +0.109 to +0.179 | +0.083 to +0.208 | 10.0 | no |

## Round 28 (86 cells in the search so far; strict level 0.99942)

| ID | Strategy | Markets | Trades | Win % | Gross R | Net R | 95% interval | Strict interval | Random pctl | Finalist |
|---|---|---|---|---|---|---|---|---|---|---|
| X2801 | ETF breakout, one week hold, Invest shares | etfs | 0 | | | | | | | no |
| X2801 | ETF breakout, one week hold, Invest shares | etfs_wide | 0 | | | | | | | no |
| X2802 | ETF breakout, two weeks hold, Invest shares | etfs | 0 | | | | | | | no |
| X2802 | ETF breakout, two weeks hold, Invest shares | etfs_wide | 0 | | | | | | | no |

## Round 29 (87 cells in the search so far; strict level 0.99943)

| ID | Strategy | Markets | Trades | Win % | Gross R | Net R | 95% interval | Strict interval | Random pctl | Finalist |
|---|---|---|---|---|---|---|---|---|---|---|
| X2901 | Low-volatility rotation, the 10 calmest of the equity ETFs, as Invest shares | etfs_equity | 90 | 36.7 | -0.021 | -0.076 | -0.415 to +0.293 | -0.617 to +0.558 | 15.0 | no |

## Round 3 (29 cells in the search so far; strict level 0.99828)

| ID | Strategy | Markets | Trades | Win % | Gross R | Net R | 95% interval | Strict interval | Random pctl | Finalist |
|---|---|---|---|---|---|---|---|---|---|---|
| X301 | Monthly trend on ETFs, history from the early 2000s (Invest) | etfs | 425 | 36.7 | +0.403 | +0.360 | +0.065 to +0.669 | -0.117 to +0.886 | 95.0 | no |
| X301 | Monthly trend on ETFs, history from the early 2000s (Invest) | asset_classes | 143 | 37.1 | +0.564 | +0.521 | +0.126 to +0.978 | -0.096 to +1.204 | 89.0 | no |

## Round 30 (88 cells in the search so far; strict level 0.99943)

| ID | Strategy | Markets | Trades | Win % | Gross R | Net R | 95% interval | Strict interval | Random pctl | Finalist |
|---|---|---|---|---|---|---|---|---|---|---|
| X3001 | US payrolls day on European index CFDs (open to close, long) | eu_indices | 479 | 47.6 | -0.058 | -0.065 | -0.182 to +0.052 | -0.258 to +0.135 | 0.0 | no |

## Round 31 (89 cells in the search so far; strict level 0.99944)

| ID | Strategy | Markets | Trades | Win % | Gross R | Net R | 95% interval | Strict interval | Random pctl | Finalist |
|---|---|---|---|---|---|---|---|---|---|---|
| X3101 | Missed-move re-entry: equilibrium retrace + break of structure with an FVG / IFVG, target the previous liquidity (15m, CFD proxies) | cfd_proxies | 0 | | | | | | | no |

## Round 33 (98 cells in the search so far; strict level 0.99949)

| ID | Strategy | Markets | Trades | Win % | Gross R | Net R | 95% interval | Strict interval | Random pctl | Finalist |
|---|---|---|---|---|---|---|---|---|---|---|
| X3301 | Month-end pension rebalancing on US index CFDs (stocks vs bonds over the month, 4 sessions to month-end, long or short) | us_indices | 260 | 58.1 | +0.161 | +0.138 | -0.004 to +0.278 | -0.102 to +0.375 | 100.0 | no |

## Round 34 (105 cells in the search so far; strict level 0.99952)

| ID | Strategy | Markets | Trades | Win % | Gross R | Net R | 95% interval | Strict interval | Random pctl | Finalist |
|---|---|---|---|---|---|---|---|---|---|---|
| X3401 | Return-seasonality rotation on 19 world index CFDs (hold the 3 indices with the best past returns in the coming calendar month) | world_indices | 138 | 48.6 | -0.080 | -0.130 | -0.251 to -0.006 | -0.374 to +0.101 | 0.0 | no |

## Round 37 (116 cells in the search so far; strict level 0.99957)

| ID | Strategy | Markets | Trades | Win % | Gross R | Net R | 95% interval | Strict interval | Random pctl | Finalist |
|---|---|---|---|---|---|---|---|---|---|---|
| X3701 | Weekly cross-sectional reversal on 19 world index CFDs (hold the 3 indices with the worst past week) | world_indices | 1097 | 53.1 | +0.007 | -0.015 | -0.058 to +0.030 | -0.089 to +0.056 | 11.0 | no |

## Round 38 (117 cells in the search so far; strict level 0.99957)

| ID | Strategy | Markets | Trades | Win % | Gross R | Net R | 95% interval | Strict interval | Random pctl | Finalist |
|---|---|---|---|---|---|---|---|---|---|---|
| X3801 | Commodity hedging pressure from CFTC COT: long the 4 most hedger-short, short the 4 most hedger-long of 17 commodity CFDs, weekly | commodities_cot | 0 | | | | | | | no |

## Round 39 (118 cells in the search so far; strict level 0.99958)

| ID | Strategy | Markets | Trades | Win % | Gross R | Net R | 95% interval | Strict interval | Random pctl | Finalist |
|---|---|---|---|---|---|---|---|---|---|---|
| X3901 | Post-earnings drift held a quarter on Nasdaq-100 stocks as Invest shares (buy day +2 after a 1+ ATR earnings jump, hold 60 sessions) | nasdaq100 | 1234 | 61.0 | +0.294 | +0.268 | +0.197 to +0.337 | +0.139 to +0.389 | 20.0 | no |

## Round 4 (30 cells in the search so far; strict level 0.99833)

| ID | Strategy | Markets | Trades | Win % | Gross R | Net R | 95% interval | Strict interval | Random pctl | Finalist |
|---|---|---|---|---|---|---|---|---|---|---|
| X401 | Monthly trend on 140 more ETFs (Invest) | etfs_wide | 1396 | 36.1 | +0.588 | +0.478 | +0.098 to +0.892 | -0.095 to +1.182 | 100.0 | no |

## Round 40 (119 cells in the search so far; strict level 0.99958)

| ID | Strategy | Markets | Trades | Win % | Gross R | Net R | 95% interval | Strict interval | Random pctl | Finalist |
|---|---|---|---|---|---|---|---|---|---|---|
| X4001 | US lead, monthly: hold 12 non-US index CFDs after an up month in the S&P 500 | intl_indices | 48 | 37.5 | -0.142 | -0.229 | -0.470 to +0.087 | -0.559 to +0.245 | 26.0 | no |

## Round 41 (120 cells in the search so far; strict level 0.99958)

| ID | Strategy | Markets | Trades | Win % | Gross R | Net R | 95% interval | Strict interval | Random pctl | Finalist |
|---|---|---|---|---|---|---|---|---|---|---|
| X4101 | FOMC cycle: hold 16 index CFDs over the even weeks of the Fed meeting cycle | indices_16 | 1080 | 53.2 | +0.004 | -0.017 | -0.116 to +0.081 | -0.187 to +0.169 | 3.0 | no |

## Round 42 (121 cells in the search so far; strict level 0.99959)

| ID | Strategy | Markets | Trades | Win % | Gross R | Net R | 95% interval | Strict interval | Random pctl | Finalist |
|---|---|---|---|---|---|---|---|---|---|---|
| X4201 | Striking oil: hold 16 index CFDs long after a month in which crude oil fell, short after it rose (monthly) | indices_16 | 0 | | | | | | | no |

## Round 43 (122 cells in the search so far; strict level 0.99959)

| ID | Strategy | Markets | Trades | Win % | Gross R | Net R | 95% interval | Strict interval | Random pctl | Finalist |
|---|---|---|---|---|---|---|---|---|---|---|
| X4301 | Bonds lead stocks: hold 16 index CFDs long after 12 months in which Treasuries gained, short after they lost (monthly) | indices_16 | 248 | 46.0 | -0.070 | -0.101 | -0.354 to +0.177 | -0.529 to +0.407 | 0.0 | no |

## Round 44 (123 cells in the search so far; strict level 0.99959)

| ID | Strategy | Markets | Trades | Win % | Gross R | Net R | 95% interval | Strict interval | Random pctl | Finalist |
|---|---|---|---|---|---|---|---|---|---|---|
| X4401 | Earnings-announcement premium on Nasdaq-100 stocks as Invest shares (buy 5 sessions before the report date predicted from a year earlier, sell after the report) | nasdaq100 | 4103 | 54.8 | +0.096 | +0.068 | +0.046 to +0.089 | +0.031 to +0.104 | 100.0 | YES |

## Round 45 (124 cells in the search so far; strict level 0.9996)

| ID | Strategy | Markets | Trades | Win % | Gross R | Net R | 95% interval | Strict interval | Random pctl | Finalist |
|---|---|---|---|---|---|---|---|---|---|---|
| X4501 | Long-term reversal ('value everywhere'): the 10 equity ETFs with the worst returns from 5 years to 1 year ago, monthly, as Invest shares | etfs_equity | 0 | | | | | | | no |

## Round 47 (125 cells in the search so far; strict level 0.9996)

| ID | Strategy | Markets | Trades | Win % | Gross R | Net R | 95% interval | Strict interval | Random pctl | Finalist |
|---|---|---|---|---|---|---|---|---|---|---|
| X4701 | High-volume return premium on Nasdaq-100 stocks as Invest shares (buy after a 50-session volume high, hold 20 sessions) | nasdaq100 | 2083 | 54.2 | +0.091 | +0.065 | +0.029 to +0.101 | -0.002 to +0.124 | 0.0 | no |

## Round 48 (126 cells in the search so far; strict level 0.9996)

| ID | Strategy | Markets | Trades | Win % | Gross R | Net R | 95% interval | Strict interval | Random pctl | Finalist |
|---|---|---|---|---|---|---|---|---|---|---|
| X4801 | Dip-buy in an uptrend held to recovery on 180 ETFs as Invest shares (E20's entry, 4 ATR stop, out on a 10-session high, up to 40 sessions) | etfs_180 | 2137 | 61.3 | +0.044 | -0.069 | -0.174 to +0.030 | -0.243 to +0.106 | 16.7 | no |

## Round 49 (127 cells in the search so far; strict level 0.99961)

| ID | Strategy | Markets | Trades | Win % | Gross R | Net R | 95% interval | Strict interval | Random pctl | Finalist |
|---|---|---|---|---|---|---|---|---|---|---|
| X4901 | Lunar cycle: hold 16 index CFDs over the 15 days around each new moon | indices_16 | 1807 | 54.5 | +0.063 | +0.024 | -0.071 to +0.121 | -0.135 to +0.182 | 51.0 | no |

## Round 5 (36 cells in the search so far; strict level 0.99861)

| ID | Strategy | Markets | Trades | Win % | Gross R | Net R | 95% interval | Strict interval | Random pctl | Finalist |
|---|---|---|---|---|---|---|---|---|---|---|
| X501 | Break of structure + volume to liquidity (15m) | us100 | 0 | | | | | | | no |
| X501 | Break of structure + volume to liquidity (15m) | cfd_proxies | 0 | | | | | | | no |
| X501 | Break of structure + volume to liquidity (15m) | nasdaq_stocks | 0 | | | | | | | no |
| X502 | Break of structure + volume to liquidity (5m) | us100 | 0 | | | | | | | no |
| X502 | Break of structure + volume to liquidity (5m) | cfd_proxies | 0 | | | | | | | no |
| X502 | Break of structure + volume to liquidity (5m) | nasdaq_stocks | 0 | | | | | | | no |

## Round 50 (128 cells in the search so far; strict level 0.99961)

| ID | Strategy | Markets | Trades | Win % | Gross R | Net R | 95% interval | Strict interval | Random pctl | Finalist |
|---|---|---|---|---|---|---|---|---|---|---|
| X5001 | US lead, daily: trade 10 European and Asian index CFDs open to close in the direction of a large S&P 500 session | intl_indices_10 | 3313 | 50.3 | +0.020 | +0.011 | -0.028 to +0.051 | -0.059 to +0.082 | 98.0 | no |

## Round 51 (129 cells in the search so far; strict level 0.99961)

| ID | Strategy | Markets | Trades | Win % | Gross R | Net R | 95% interval | Strict interval | Random pctl | Finalist |
|---|---|---|---|---|---|---|---|---|---|---|
| X5101 | 52-week-high momentum on 176 ETFs as Invest shares (C2's frozen rule: buy within 3% of the 52-week high, out when it leaves the band, 5 ATR stop) | etfs_176 | 7545 | 26.5 | +0.027 | -0.022 | -0.046 to +0.004 | -0.061 to +0.021 | 0.0 | no |

## Round 52 (130 cells in the search so far; strict level 0.99962)

| ID | Strategy | Markets | Trades | Win % | Gross R | Net R | 95% interval | Strict interval | Random pctl | Finalist |
|---|---|---|---|---|---|---|---|---|---|---|
| X5201 | Halloween (Nov-Apr) on 120 equity ETFs as Invest shares (N4's frozen rule: buy the first November open, out at the last April close, 5 ATR stop) | etfs_equity | 862 | 55.1 | +0.647 | +0.591 | -0.224 to +1.421 | -0.755 to +2.057 | 100.0 | no |

## Round 53 (132 cells in the search so far; strict level 0.99962)

| ID | Strategy | Markets | Trades | Win % | Gross R | Net R | 95% interval | Strict interval | Random pctl | Finalist |
|---|---|---|---|---|---|---|---|---|---|---|
| X5301 | Momentum rotation, top 3 of 120 ETFs as Invest shares (B3's frozen rule) | etfs_equity | 0 | | | | | | | no |
| X5302 | Momentum rotation, top 3 of 176 ETFs as Invest shares (B3's frozen rule) | etfs_176 | 0 | | | | | | | no |

## Round 54 (133 cells in the search so far; strict level 0.99962)

| ID | Strategy | Markets | Trades | Win % | Gross R | Net R | 95% interval | Strict interval | Random pctl | Finalist |
|---|---|---|---|---|---|---|---|---|---|---|
| X5401 | Dip-buy in an uptrend on 18 commodity futures (E20's frozen rule, commodity CFDs) | commodities | 0 | | | | | | | no |

## Round 55 (134 cells in the search so far; strict level 0.99963)

| ID | Strategy | Markets | Trades | Win % | Gross R | Net R | 95% interval | Strict interval | Random pctl | Finalist |
|---|---|---|---|---|---|---|---|---|---|---|
| X5501 | Dip-buy in an uptrend on 16 index CFDs, with or without the Halloween season (E20's frozen rule; Nov-Apr flag) | indices_16 | 855 | 64.6 | +0.051 | +0.037 | -0.029 to +0.099 | -0.073 to +0.145 | 99.0 | no |

## Round 6 (42 cells in the search so far; strict level 0.99881)

| ID | Strategy | Markets | Trades | Win % | Gross R | Net R | 95% interval | Strict interval | Random pctl | Finalist |
|---|---|---|---|---|---|---|---|---|---|---|
| X601 | Break of structure + volume, break-and-retest entry, reachable liquidity (15m) | us100 | 0 | | | | | | | no |
| X601 | Break of structure + volume, break-and-retest entry, reachable liquidity (15m) | cfd_proxies | 0 | | | | | | | no |
| X601 | Break of structure + volume, break-and-retest entry, reachable liquidity (15m) | nasdaq_stocks | 0 | | | | | | | no |
| X602 | Break of structure + volume, half off at 1R, rest at reachable liquidity (15m) | us100 | 0 | | | | | | | no |
| X602 | Break of structure + volume, half off at 1R, rest at reachable liquidity (15m) | cfd_proxies | 0 | | | | | | | no |
| X602 | Break of structure + volume, half off at 1R, rest at reachable liquidity (15m) | nasdaq_stocks | 0 | | | | | | | no |

## Round 7 (47 cells in the search so far; strict level 0.99894)

| ID | Strategy | Markets | Trades | Win % | Gross R | Net R | 95% interval | Strict interval | Random pctl | Finalist |
|---|---|---|---|---|---|---|---|---|---|---|
| X700 | S43 unchanged (control) | cfd_proxies | 175 | 48.6 | +0.308 | +0.173 | +0.025 to +0.323 | -0.055 to +0.424 | 100.0 | no |
| X701 | S43 with a shallower entry (62% retracement) | cfd_proxies | 257 | 51.8 | +0.233 | +0.134 | +0.016 to +0.254 | -0.048 to +0.311 | 100.0 | no |
| X702 | S43 with a deeper entry (79% retracement) | cfd_proxies | 132 | 51.5 | +0.552 | +0.337 | +0.157 to +0.512 | +0.044 to +0.603 | 100.0 | YES |
| X703 | S43 with more time (16 bars to break and to fill) | cfd_proxies | 331 | 47.7 | +0.235 | +0.138 | +0.024 to +0.248 | -0.051 to +0.315 | 100.0 | no |
| X704 | S43 with half off at 1R and the rest held to the close | cfd_proxies | 178 | 38.2 | +0.198 | +0.055 | -0.105 to +0.226 | -0.183 to +0.341 | 100.0 | no |

## Round 8 (51 cells in the search so far; strict level 0.99902)

| ID | Strategy | Markets | Trades | Win % | Gross R | Net R | 95% interval | Strict interval | Random pctl | Finalist |
|---|---|---|---|---|---|---|---|---|---|---|
| X801 | Deep OTE entry (79%) on 5m candles | cfd_proxies | 0 | | | | | | | no |
| X802 | Deep OTE entry (79%) on 11 new markets (replication) | cfd_new | 0 | | | | | | | no |
| X803 | Deep FVG entry (79% into the gap) | cfd_proxies | 113 | 49.6 | +0.030 | -0.045 | -0.196 to +0.098 | -0.291 to +0.248 | 69.0 | no |
| X804 | Deep OTE entry (79%) on 1h candles | cfd_proxies | 0 | | | | | | | no |

## Round 9 (55 cells in the search so far; strict level 0.99909)

| ID | Strategy | Markets | Trades | Win % | Gross R | Net R | 95% interval | Strict interval | Random pctl | Finalist |
|---|---|---|---|---|---|---|---|---|---|---|
| X901 | Deep entry (79%), US100 + US500, stop 0.1 ATR beyond the sweep | us100_us500 | 77 | 39.0 | +0.248 | +0.164 | -0.099 to +0.426 | -0.260 to +0.576 | 97.0 | no |
| X902 | Deep entry (79%), US100 + US500, stop 0.5 ATR beyond the sweep | us100_us500 | 2 | 100.0 | +1.239 | +1.201 | +0.940 to +1.463 | +0.940 to +1.463 | 86.0 | no |
| X903 | Deep entry (79%), US100 + US500, stop 1 ATR beyond the sweep | us100_us500 | 43 | 46.5 | +0.072 | +0.049 | -0.242 to +0.345 | -0.412 to +0.512 | 69.0 | no |
| X904 | Deep entry (79%) on 5m, US100 + US500, stop 0.5 ATR beyond the sweep | us100_us500 | 0 | | | | | | | no |

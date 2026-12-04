# Edge research report (weekly)

Validation: `research/validation_v3.json` (anchored walk-forward, purge/embargo, Trading 212 CFD costs and financing, retail fill delay, stop slippage, 1.5x cost stress, random / flipped / buy-and-hold baselines, deflated Sharpe on monthly R over every counted trial). Rules and grids: `research/registry.md`, committed before the runs. Development data only: no new historical holdout exists (see validation_v3); the untouched test is the forward paper record from 30 Nov 2026.

## Plain-English summary

- **Nothing passes.** 51 strategy × market cells were tested (521 counted trials); 0 PASS, 16 PROMISING, 35 FAIL. The answer for every strategy is still **no trade** for real money; PROMISING ones go to the virtual trader from 30 Nov 2026.
- **Best (highest lower bound):** E34 Ensemble confluence (E20/E22/E24/E48) (indices): 497 walk-forward trades 2008-01-02 to 2026-11-25, won 65.0%, +0.118R a trade after Trading 212 costs (+0.106R at 1.5x costs), 95% interval [0.0405, 0.1937], profit factor 1.569. It fails the multiple-testing bar: deflated Sharpe 0.3305 (needs 0.95).
- **What works a little:** buying short dips in US index uptrends and holding a few days (E20, E22, the turn of the month, month-end rebalancing). E20 won 66.8% of 548 trades at +0.068R: a high win rate, a longest losing run of 7, and every multi-day variant positive (a plateau, not a peak). Their same-day versions are about zero: the edge is overnight, so it pays CFD financing (charged here, every night).
- **What doesn't work:** every intraday strategy on the CFD proxies (noise-boundary pooled, first-to-last half hour, day-type switch, prior-day high/low reversal, gap fades, opex pinning, credit lead, the 4h squeeze), the gold Asian-range breakout, daily trend as a <=5-day trade outside indices, the long-hold trend rule, NR7, the daily squeeze, post-gap drift on stocks and insider clusters. Several are positive before costs and lose after them.
- **Watch:** noise-boundary momentum is market-specific: in the whole-history variant table it made money on QQQ and lost on DIA/IWM, so the pre-registered pooled index test fails (0 walk-forward trades). QQQ alone was the market the original 21 Nov hypothesis named; its forward test (validation/forward_noise_boundary.json) is the judge, not this table.
- **Grades:** meta-labelling found no skill (Brier 0.2287 vs 0.2188 for the base rate, lower is better), and A+ did not beat C out of sample; its filtered subsets (E35) are PROMISING only because their parents are, and add nothing. The engine's own A+/C grades also failed calibration (Edge Report). Recommendation: remove the grades from the cards (needs your OK: it changes the live engine's display).
- **Filters:** trend, VIX level, VIX term structure, event days and RVOL were applied to every PROMISING record; none raised avg R with an interval clear of zero. Insider, congress and contract data stay 'context only (untested)'.

## Leaderboard (every strategy tested; walk-forward, after costs)

| # | Strategy | Markets | Hold | Trades | Won | Avg R | Avg R 1.5x costs | 95% interval | PF | Max DD | MC DD 12m p95 | Losing run | Deflated Sharpe | Status |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | N4 Halloween (Nov-Apr) | indices | Long hold (expected 123 days, max 130 days) | 60 | 61.7% | +0.646R | +0.541R | -0.120 to +1.400 | 2.478 | 8.64R | 1.8% | 6 | 0.0263 | **PROMISING** |
| 2 | E35_E22_p0.6 Meta-labelled E22 (P >= 0.6) | indices | Multi-day (up to 5 days) | 114 | 59.6% | +0.128R | +0.114R | -0.111 to +0.363 | 1.387 | 10.94R | 2.2% | 9 | 0.0366 | **PROMISING** |
| 3 | E34 Ensemble confluence (E20/E22/E24/E48) | indices | Multi-day (up to 5 days) | 497 | 65.0% | +0.118R | +0.106R | +0.041 to +0.194 | 1.569 | 10.65R | 2.7% | 9 | 0.3305 | **PROMISING** |
| 4 | E22 Weekly trend, daily pullback | indices | Multi-day (up to 5 days) | 558 | 56.1% | +0.089R | +0.074R | -0.005 to +0.183 | 1.301 | 23.11R | 3.9% | 11 | 0.1189 | **PROMISING** |
| 5 | E35_E20_p0.5 Meta-labelled E20 (P >= 0.5) | indices | Multi-day (up to 5 days) | 465 | 68.0% | +0.074R | +0.065R | +0.007 to +0.136 | 1.407 | 7.95R | 2.6% | 5 | 0.2066 | **PROMISING** |
| 6 | E35_E22_p0.5 Meta-labelled E22 (P >= 0.5) | indices | Multi-day (up to 5 days) | 316 | 57.3% | +0.074R | +0.060R | -0.063 to +0.200 | 1.23 | 14.69R | 3.5% | 9 | 0.0332 | **PROMISING** |
| 7 | E35_E20_p0.6 Meta-labelled E20 (P >= 0.6) | indices | Multi-day (up to 5 days) | 370 | 67.6% | +0.074R | +0.064R | -0.005 to +0.147 | 1.394 | 8.44R | 2.4% | 5 | 0.1659 | **PROMISING** |
| 8 | E35_E22_p0.55 Meta-labelled E22 (P >= 0.55) | indices | Multi-day (up to 5 days) | 227 | 59.5% | +0.072R | +0.058R | -0.088 to +0.222 | 1.215 | 13.77R | 3.0% | 9 | 0.0204 | **PROMISING** |
| 9 | E35_E20_p0.55 Meta-labelled E20 (P >= 0.55) | indices | Multi-day (up to 5 days) | 432 | 67.4% | +0.070R | +0.060R | +0.001 to +0.138 | 1.369 | 7.86R | 2.7% | 5 | 0.1586 | **PROMISING** |
| 10 | E20 Index dip-buy in an uptrend | indices | Multi-day (up to 5 days) | 548 | 66.8% | +0.068R | +0.058R | +0.007 to +0.128 | 1.377 | 7.71R | 2.4% | 7 | 0.194 | **PROMISING** |
| 11 | N3 Turnaround Tuesday | indices | Multi-day (up to 1 days) | 502 | 58.2% | +0.064R | +0.060R | +0.024 to +0.100 | 1.887 | 3.14R | 0.9% | 9 | 0.5249 | **PROMISING** |
| 12 | E48 Month-end rebalancing | spy_qqq | Multi-day (up to 3 days) | 154 | 56.5% | +0.061R | +0.050R | -0.067 to +0.186 | 1.308 | 4.91R | 2.0% | 6 | 0.0194 | **PROMISING** |
| 13 | E24 Turn of the month | indices | Multi-day (up to 5 days) | 860 | 57.7% | +0.023R | +0.013R | -0.045 to +0.090 | 1.112 | 15.37R | 3.6% | 16 | 0.0087 | **PROMISING** |
| 14 | N2 Double seven | indices | Multi-day (up to 5 days) | 396 | 55.6% | +0.023R | +0.015R | -0.043 to +0.091 | 1.119 | 17.76R | 3.3% | 10 | 0.0069 | **PROMISING** |
| 15 | N1 IBS mean reversion | indices | Multi-day (up to 5 days) | 1053 | 60.6% | +0.014R | +0.004R | -0.030 to +0.055 | 1.075 | 23.51R | 4.0% | 10 | 0.0102 | **PROMISING** |
| 16 | E21a Daily trend, <=5-day trade | indices | Multi-day (up to 5 days) | 1228 | 53.1% | +0.007R | -0.005R | -0.060 to +0.077 | 1.023 | 26.86R | 6.5% | 15 | 0.0023 | **PROMISING** |
| 17 | E20 Index dip-buy in an uptrend | commod_fut | Intraday | 93 | 45.2% | +0.000R | -0.005R | -0.053 to +0.050 | 1.0 | 1.59R | 0.6% | 5 | 0.0011 | **FAIL** |
| 18 | E44 Opex pinning | indices | Intraday | 32 | 40.6% | -0.022R | -0.040R | -0.347 to +0.358 | 0.922 | 7.09R | 2.8% | 15 | 0.0012 | **FAIL** |
| 19 | N5 VIX spike dip | indices | Multi-day (up to 5 days) | 52 | 32.7% | -0.281R | -0.289R | -0.535 to -0.009 | 0.304 | 16.01R | 1.7% | 15 | 0.0 | **FAIL** |
| 20 | E31 Gap fade by size | indices | Intraday | 12 | 33.3% | -0.337R | -0.347R | -0.843 to +0.124 | 0.288 | 4.04R | – | 5 | – | **FAIL** |
| 21 | E19 Noise-boundary momentum | indices | Intraday | 0 | – | – | – | – | – | – | – | – | – | **FAIL** |
| 22 | E19 Noise-boundary momentum | commod_etf | Intraday | 0 | – | – | – | – | – | – | – | – | – | **FAIL** |
| 23 | E21a Daily trend, <=5-day trade | commod_fut | Intraday | 0 | – | – | – | – | – | – | – | – | – | **FAIL** |
| 24 | E21a Daily trend, <=5-day trade | fx | Intraday | 0 | – | – | – | – | – | – | – | – | – | **FAIL** |
| 25 | E21b Daily trend, long hold | indices | Intraday | 0 | – | – | – | – | – | – | – | – | – | **FAIL** |
| 26 | E21b Daily trend, long hold | commod_fut | Intraday | 0 | – | – | – | – | – | – | – | – | – | **FAIL** |
| 27 | E21b Daily trend, long hold | fx | Intraday | 0 | – | – | – | – | – | – | – | – | – | **FAIL** |
| 28 | E22 Weekly trend, daily pullback | commod_fut | Intraday | 0 | – | – | – | – | – | – | – | – | – | **FAIL** |
| 29 | E23 Intraday momentum, first to last half hour | indices | Intraday | 0 | – | – | – | – | – | – | – | – | – | **FAIL** |
| 30 | E23 Intraday momentum, first to last half hour | commod_etf | Intraday | 0 | – | – | – | – | – | – | – | – | – | **FAIL** |
| 31 | E25 Post-gap drift (high volume) | stocks | Intraday | 0 | – | – | – | – | – | – | – | – | – | **FAIL** |
| 32 | E25L Post-gap drift, 10-day hold | stocks | Intraday | 0 | – | – | – | – | – | – | – | – | – | **FAIL** |
| 33 | E26 Day-type switch | indices | Intraday | 0 | – | – | – | – | – | – | – | – | – | **FAIL** |
| 34 | E26 Day-type switch | commod_etf | Intraday | 0 | – | – | – | – | – | – | – | – | – | **FAIL** |
| 35 | E27 Prior-day high/low stop-run reversal (1h) | indices | Intraday | 0 | – | – | – | – | – | – | – | – | – | **FAIL** |
| 36 | E27 Prior-day high/low stop-run reversal (1h) | commod_etf | Intraday | 0 | – | – | – | – | – | – | – | – | – | **FAIL** |
| 37 | E28 NR7 breakout | indices | Intraday | 0 | – | – | – | – | – | – | – | – | – | **FAIL** |
| 38 | E28 NR7 breakout | commod_fut | Intraday | 0 | – | – | – | – | – | – | – | – | – | **FAIL** |
| 39 | E28 NR7 breakout | fx | Intraday | 0 | – | – | – | – | – | – | – | – | – | **FAIL** |
| 40 | E29d Volatility squeeze (daily) | indices | Intraday | 0 | – | – | – | – | – | – | – | – | – | **FAIL** |
| 41 | E29d Volatility squeeze (daily) | commod_fut | Intraday | 0 | – | – | – | – | – | – | – | – | – | **FAIL** |
| 42 | E29h Volatility squeeze (4h) | indices | Intraday | 0 | – | – | – | – | – | – | – | – | – | **FAIL** |
| 43 | E29h Volatility squeeze (4h) | commod_etf | Intraday | 0 | – | – | – | – | – | – | – | – | – | **FAIL** |
| 44 | E30 London Asian-range breakout (gold) | gold_fut | Intraday | 0 | – | – | – | – | – | – | – | – | – | **FAIL** |
| 45 | E32 Overnight hold vs day session | spy_qqq | Intraday | 0 | – | – | – | – | – | – | – | – | – | **FAIL** |
| 46 | E40 Insider cluster buys | stocks | Intraday | 0 | – | – | – | – | – | – | – | – | – | **FAIL** |
| 47 | E40b Insider cluster buys (346 large caps) | us_large | Intraday | 0 | – | – | – | – | – | – | – | – | – | **FAIL** |
| 48 | E49 Credit lead (HYG) | spy_qqq | Intraday | 0 | – | – | – | – | – | – | – | – | – | **FAIL** |
| 49 | N1 IBS mean reversion | commod_fut | Intraday | 0 | – | – | – | – | – | – | – | – | – | **FAIL** |
| 50 | N2 Double seven | commod_fut | Intraday | 0 | – | – | – | – | – | – | – | – | – | **FAIL** |
| 51 | N6 VWAP extreme fade (quiet days) | indices | Intraday | 0 | – | – | – | – | – | – | – | – | – | **FAIL** |

## Holding period

| Strategy | Markets | Tag | Median hold (h) | Max hold (h) | Held overnight |
|---|---|---|---|---|---|
| N4 | indices | Long hold (expected 123 days, max 130 days) | 4272.0 | 4344.0 | 100.0% |
| E35_E22_p0.6 | indices | Multi-day (up to 5 days) | 144.0 | – | 96.5% |
| E34 | indices | Multi-day (up to 5 days) | 144.0 | – | 99.0% |
| E22 | indices | Multi-day (up to 5 days) | 144.0 | 168.0 | 98.0% |
| E35_E20_p0.5 | indices | Multi-day (up to 5 days) | 96.0 | – | 98.9% |
| E35_E22_p0.5 | indices | Multi-day (up to 5 days) | 144.0 | – | 96.5% |
| E35_E20_p0.6 | indices | Multi-day (up to 5 days) | 96.0 | – | 98.6% |
| E35_E22_p0.55 | indices | Multi-day (up to 5 days) | 144.0 | – | 96.5% |
| E35_E20_p0.55 | indices | Multi-day (up to 5 days) | 96.0 | – | 98.8% |
| E20 | indices | Multi-day (up to 5 days) | 96.0 | 192.0 | 99.1% |
| N3 | indices | Multi-day (up to 1 days) | 24.0 | 24.0 | 100.0% |
| E48 | spy_qqq | Multi-day (up to 3 days) | 48.0 | 120.0 | 98.7% |
| E24 | indices | Multi-day (up to 5 days) | 144.0 | 240.0 | 100.0% |
| N2 | indices | Multi-day (up to 5 days) | 144.0 | 168.0 | 99.7% |
| N1 | indices | Multi-day (up to 5 days) | 72.0 | 192.0 | 99.9% |
| E21a | indices | Multi-day (up to 5 days) | 96.0 | 168.0 | 98.4% |
| E20 | commod_fut | Intraday | 0.0 | 0.0 | 0.0% |
| E44 | indices | Intraday | 4.2 | 4.2 | 0.0% |
| N5 | indices | Multi-day (up to 5 days) | 144.0 | 168.0 | 92.3% |
| E31 | indices | Intraday | 5.5 | 5.5 | 0.0% |

## Why each is not PASS

- N4 indices (PROMISING): 60 trades (< 100); 95% interval includes zero; deflated Sharpe 0.026 < 0.95 after 514 trials
- E35_E22_p0.6 indices (PROMISING): 95% interval includes zero; deflated Sharpe 0.037 < 0.95 after 521 trials
- E34 indices (PROMISING): deflated Sharpe 0.331 < 0.95 after 521 trials
- E22 indices (PROMISING): 95% interval includes zero; deflated Sharpe 0.119 < 0.95 after 514 trials
- E35_E20_p0.5 indices (PROMISING): deflated Sharpe 0.207 < 0.95 after 521 trials
- E35_E22_p0.5 indices (PROMISING): 95% interval includes zero; deflated Sharpe 0.033 < 0.95 after 521 trials
- E35_E20_p0.6 indices (PROMISING): 95% interval includes zero; deflated Sharpe 0.166 < 0.95 after 521 trials
- E35_E22_p0.55 indices (PROMISING): 95% interval includes zero; deflated Sharpe 0.02 < 0.95 after 521 trials
- E35_E20_p0.55 indices (PROMISING): deflated Sharpe 0.159 < 0.95 after 521 trials
- E20 indices (PROMISING): deflated Sharpe 0.194 < 0.95 after 514 trials
- N3 indices (PROMISING): deflated Sharpe 0.525 < 0.95 after 514 trials
- E48 spy_qqq (PROMISING): 95% interval includes zero; deflated Sharpe 0.019 < 0.95 after 514 trials; random-entry percentile 93.0 < 95
- E24 indices (PROMISING): 95% interval includes zero; deflated Sharpe 0.009 < 0.95 after 514 trials; profit factor 1.112 < 1.2; random-entry percentile 65.5 < 95; does not beat buy-and-hold over the same exposure (77.31% vs 149.7%)
- N2 indices (PROMISING): 95% interval includes zero; deflated Sharpe 0.007 < 0.95 after 514 trials; profit factor 1.119 < 1.2; random-entry percentile 62.5 < 95; does not beat buy-and-hold over the same exposure (64.07% vs 65.44%)
- N1 indices (PROMISING): 95% interval includes zero; deflated Sharpe 0.01 < 0.95 after 514 trials; profit factor 1.075 < 1.2; random-entry percentile 60.5 < 95; does not beat buy-and-hold over the same exposure (49.6% vs 123.76%)
- E21a indices (PROMISING): 95% interval includes zero; deflated Sharpe 0.002 < 0.95 after 514 trials; profit factor 1.023 < 1.2; not positive at 1.5x costs (-0.0048); random-entry percentile 48.5 < 95; does not beat buy-and-hold over the same exposure (-30.31% vs 208.98%)
- E20 commod_fut (FAIL): loses after costs (+0.000R a trade); 93 trades (< 100); 95% interval includes zero; deflated Sharpe 0.001 < 0.95 after 514 trials; profit factor 1.0 < 1.2; not positive at 1.5x costs (-0.0054); random-entry percentile 61.5 < 95; does not beat buy-and-hold over the same exposure (-3.12% vs 3.08%)
- E44 indices (FAIL): loses after costs (-0.022R a trade); 32 trades (< 100); 95% interval includes zero; deflated Sharpe 0.001 < 0.95 after 514 trials; profit factor 0.922 < 1.2; not positive at 1.5x costs (-0.0403); random-entry percentile 52.0 < 95; flipped signal does as well (+0.052R); does not beat buy-and-hold over the same exposure (-1.58% vs 0.91%)
- N5 indices (FAIL): loses after costs (-0.281R a trade); 52 trades (< 100); 95% interval includes zero; deflated Sharpe 0.0 < 0.95 after 514 trials; profit factor 0.304 < 1.2; not positive at 1.5x costs (-0.2891); random-entry percentile 0.0 < 95; flipped signal does as well (-0.107R); does not beat buy-and-hold over the same exposure (-78.29% vs 8.6%)
- E31 indices (FAIL): loses after costs (-0.337R a trade); 12 trades (< 100); 95% interval includes zero; deflated Sharpe None < 0.95 after 514 trials; profit factor 0.288 < 1.2; 12-month MC drawdown p95 None% > 10.0%; not positive at 1.5x costs (-0.347); random-entry percentile None < 95; flipped signal does as well (-0.042R); does not beat buy-and-hold over the same exposure (-2.61% vs 0.52%)
- E19 indices (FAIL): no walk-forward trades (no variant was positive on its training years)
- E19 commod_etf (FAIL): no walk-forward trades (no variant was positive on its training years)
- E21a commod_fut (FAIL): no walk-forward trades (no variant was positive on its training years)
- E21a fx (FAIL): no walk-forward trades (no variant was positive on its training years)
- E21b indices (FAIL): no walk-forward trades (no variant was positive on its training years)
- E21b commod_fut (FAIL): no walk-forward trades (no variant was positive on its training years)
- E21b fx (FAIL): no walk-forward trades (no variant was positive on its training years)
- E22 commod_fut (FAIL): no walk-forward trades (no variant was positive on its training years)
- E23 indices (FAIL): no walk-forward trades (no variant was positive on its training years)
- E23 commod_etf (FAIL): no walk-forward trades (no variant was positive on its training years)
- E25 stocks (FAIL): no walk-forward trades (no variant was positive on its training years)
- E25L stocks (FAIL): no walk-forward trades (no variant was positive on its training years)
- E26 indices (FAIL): no walk-forward trades (no variant was positive on its training years)
- E26 commod_etf (FAIL): no walk-forward trades (no variant was positive on its training years)
- E27 indices (FAIL): no walk-forward trades (no variant was positive on its training years)
- E27 commod_etf (FAIL): no walk-forward trades (no variant was positive on its training years)
- E28 indices (FAIL): no walk-forward trades (no variant was positive on its training years)
- E28 commod_fut (FAIL): no walk-forward trades (no variant was positive on its training years)
- E28 fx (FAIL): no walk-forward trades (no variant was positive on its training years)
- E29d indices (FAIL): no walk-forward trades (no variant was positive on its training years)
- E29d commod_fut (FAIL): no walk-forward trades (no variant was positive on its training years)
- E29h indices (FAIL): no walk-forward trades (no variant was positive on its training years)
- E29h commod_etf (FAIL): no walk-forward trades (no variant was positive on its training years)
- E30 gold_fut (FAIL): no walk-forward trades (no variant was positive on its training years)
- E32 spy_qqq (FAIL): no walk-forward trades (no variant was positive on its training years)
- E40 stocks (FAIL): no walk-forward trades (no variant was positive on its training years)
- E40b us_large (FAIL): no walk-forward trades (no variant was positive on its training years)
- E49 spy_qqq (FAIL): no walk-forward trades (no variant was positive on its training years)
- N1 commod_fut (FAIL): no walk-forward trades (no variant was positive on its training years)
- N2 commod_fut (FAIL): no walk-forward trades (no variant was positive on its training years)
- N6 indices (FAIL): no walk-forward trades (no variant was positive on its training years)

## Grades (meta-labelling, E35)

- E35_e20_dip_buy: 495 scored trades, Brier 0.2287 vs base rate 0.2188. Grades: A 112 trades won 68.8% +0.079R, A+ 258 trades won 67.1% +0.071R, B 62 trades won 66.1% +0.046R, C 63 trades won 69.8% +0.154R
- E35_e22_weekly_pullback: 493 scored trades, Brier 0.2575 vs base rate 0.2462. Grades: A 52 trades won 63.5% +0.182R, A+ 62 trades won 56.5% +0.082R, B 113 trades won 59.3% +0.016R, C 266 trades won 53.4% +0.112R

## Not tested today

- E37 News-catalyst momentum, E38 Overreaction fade, E39 8-K reaction, E42 Earnings gap + catalyst: no timestamped historical news archive; a forward record starts with the news ingester
- E43 Gamma regime switch, E45 Unusual options activity: needs historical options chains (open interest, greeks): not free
- E50 COT extremes: CFTC history not loaded yet (free): TODO
- E51 Defended institutional levels: no precise enough pre-registered definition yet: TODO
- E46 Breadth: today's index members only (survivorship): TODO as a filter
- E33 Relative-strength leaders: needs every stock's 15m bars at once (~1 GB a worker); stock CFD costs already sink intraday stock tests: TODO
- Section 5A: the 17 engine setups on 1h/4h with 2-3x ATR stops: engine replay ~3 h a run; the book's S6-S9 already walk-forward 1h ORB / VWAP / failed breakout / StochRSI: TODO

## Caveats

- Intraday results use Alpaca SIP 15m/1h bars of the ETF proxies (2016 on); live cards use Yahoo, so every intraday signal is labelled 'delayed data'.
- Costs: Trading 212's published average spreads (22 Nov 2026) where read; WTI, FX, US30 and US2000 spreads and some financing rates are estimates (data/costs.csv confirmed=false).
- Stock results are today's index members (survivorship: biased upward). Futures are Yahoo continuous contracts (roll gaps).
- Per-strategy detail (by market, year, regime, hour, filters, walk-forward picks, parameter plateau): the `<id>_<group>.md` files in this folder.

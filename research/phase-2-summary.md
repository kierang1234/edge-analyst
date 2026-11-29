# Phase 2 summary (strategy research, 2026-11-29)

Tested: 43 strategy × market cells, 451 counted trials (every grid variant × group, every filter test, Tier 3).

- **Nothing passes.** 43 strategy × market cells were tested (451 counted trials); 0 PASS, 12 PROMISING, 31 FAIL. The answer for every strategy is still **no trade** for real money; PROMISING ones go to the virtual trader from 30 Nov 2026.
- **Best (highest lower bound):** E34 Ensemble confluence (E20/E22/E24/E48) (indices): 493 walk-forward trades 2008-01-02 to 2026-11-17, won 65.3%, +0.108R a trade after Trading 212 costs (+0.096R at 1.5x costs), 95% interval [0.0355, 0.1815], profit factor 1.531. It fails the multiple-testing bar: deflated Sharpe 0.3021 (needs 0.95).
- **What works a little:** buying short dips in US index uptrends and holding a few days (E20, E22, the turn of the month, month-end rebalancing). E20 won 66.8% of 548 trades at +0.068R: a high win rate, a longest losing run of 7, and every multi-day variant positive (a plateau, not a peak). Their same-day versions are about zero: the edge is overnight, so it pays CFD financing (charged here, every night).
- **What doesn't work:** every intraday strategy on the CFD proxies (noise-boundary pooled, first-to-last half hour, day-type switch, prior-day high/low reversal, gap fades, opex pinning, credit lead, the 4h squeeze), the gold Asian-range breakout, daily trend as a <=5-day trade outside indices, the long-hold trend rule, NR7, the daily squeeze, post-gap drift on stocks and insider clusters. Several are positive before costs and lose after them.
- **Watch:** noise-boundary momentum is market-specific: in the whole-history variant table it made money on QQQ and lost on DIA/IWM, so the pre-registered pooled index test fails (0 walk-forward trades). QQQ alone was the market the original 21 Nov hypothesis named; its forward test (validation/forward_noise_boundary.json) is the judge, not this table.
- **Grades:** meta-labelling found no skill (Brier 0.2287 vs 0.2188 for the base rate, lower is better), and A+ did not beat C out of sample; its filtered subsets (E35) are PROMISING only because their parents are, and add nothing. The engine's own A+/C grades also failed calibration (Edge Report). Recommendation: remove the grades from the cards (needs your OK: it changes the live engine's display).
- **Filters:** trend, VIX level, VIX term structure, event days and RVOL were applied to every PROMISING record; none raised avg R with an interval clear of zero. Insider, congress and contract data stay 'context only (untested)'.

Full leaderboard and caveats: `research/results/2026-11-29/REPORT.md`.

## Recommended next

- Paper-trade the PROMISING daily index strategies (E34, E20, E22, E24, E48) from 30 Nov 2026 and judge each once at 100 forward trades.
- Data that would give a fair chance: confirmed T212 spreads by time of day; longer intraday history for the CFDs themselves (futures, not ETF proxies); point-in-time index membership; historical options data for the gamma/opex ideas.
- Remove the engine's grades from the cards, or recalibrate them (needs your OK).

# The best strategies for profit: one ranked list (30 Nov 2026)

Every strategy tested here, from the research harness, your rulebook, the strategy book and the two new batches, was judged in two steps:

1. A backtest after Trading 212 costs and overnight financing.
2. A one-look test on data it had never seen: US indices 1962-92, 15 international indices, new markets or years.

Only the ones that **held up on unseen data** are ranked. Everything in "Dropped" failed one of the two steps.
Figures are in R (1R = the risk of one trade) and come from the results files cited.

## Ranked: what still works recently

Ranked by how steady the edge has been in 2010-2026, because several older edges have faded since 2010.

| # | Strategy | Hold | Unseen-data result | 2010-2026 (R a year, 0.5% a signal) | What to do |
|---|---|---|---|---|---|
| 1 | **Index momentum rotation** (B3): each month-end, hold the 3 strongest of US500, US100, US30, US2000, DE40, UK100, JP225, EU50 by 1-year return, only if above their 210-day average | months | +0.36R a trade CFD / +0.52R shares, 286 trades, interval +0.14 to +0.62, positive every decade | **+1.67** (as strong as before 2010) | Virtual from 1 Dec; monthly callout |
| 2 | **Index dip-buy** (E20): RSI(2) under 10 in an uptrend, out on strength, max 5 days | 1-5 days | +0.030R, 3,757 international trades, won 64% (failed US 1962-92) | **+1.51** | Virtual since 30 Nov |
| 3 | **Turnaround Tuesday** (N3): after a Monday close 1%+ down, buy at the close, sell Tuesday's close | 1 day | +0.025R, 4,049 international trades, won 58%, 93% of markets positive (failed US 1962-92) | **+0.68** | Virtual from 1 Dec; Monday heads-up email |
| 4 | **Monthly index trend**: hold an index above its 210-day average and above its year-ago level | months | +0.93R, 407 trades | +0.14 (faded; 7.12 before 2010) | Virtual; monthly email |
| 5 | **Halloween** (N4): long November-April | 6 months | +0.66R, 493 trades; US 1962-92 +1.22R | +0.14 (faded) | Virtual from next November |
| 6 | **Turn of the month** (E24): long from the 2nd-last trading day to day 3 | ~4 days | +0.078R international, +0.209R US 1962-92 | −0.02 (faded) | Virtual; day-before email |

**All six combined** (0.5% risk per signal, split across markets; `PORTFOLIO.md`):
- **1980-2026:** about +5.5% a year, worst drawdown 10.9%.
- **2010-2026:** about +2.1% a year.

They barely move together (monthly correlations 0.00-0.29), which is why combining helps.

## Positive, but not proven on unseen data (watch only)

| Strategy | Backtest | Why only watch |
|---|---|---|
| E22 weekly trend, daily pullback | +0.089R walk-forward; +0.03 to +0.06R unseen | interval touches zero |
| E21a daily trend, ≤5 days | +0.006R; +0.03 to +0.06R unseen | interval touches zero |
| E48 month-end rebalancing | +0.051R, 152 trades | needs TLT, can't be replicated |
| B2 options-expiry week | +0.02 to +0.05R | intervals touch zero, negative in the 2020s |
| B1 pre-holiday | +0.10R US 1962-92, +0.016R since 1993 | faded |
| H1 (your U17 + SMT) | +0.005R, 3,405 trades | break-even |
| Noise-boundary momentum, US100 only | +0.20R, 648 trades | US100 only: SPY, US30, US2000 and stocks lose |
| S1-S4 stock strategies (Invest) | +0.03 to +0.09R | today's index members (survivorship) |

## Dropped (lost after costs, or failed on unseen data)

- **All 17 losing U strategies from your rulebook.** U17 is −0.039R over 10,857 trades.
- **Every ICT model** in the strategy book: S43 / S25 / S26 failed on new markets.
- **Every intraday strategy** on the index and commodity CFDs. That includes noise-boundary on other markets, the first-to-last half hour, opening range, gap fades, the VWAP fade and the 4h squeeze.
- **E34 ensemble** and **E35 meta-labelling.**
- **S21 insider day trade** (negative with Trading 212's spreads).
- **IBS mean reversion** (N1) and **double seven** (N2).
- **VIX spike dip** (N5).
- **Trend on commodity CFDs** (B4: overnight financing and futures roll gaps).

## Honest caveats

- **No strategy has a live record yet.** Virtual trades started on 30 Nov / 1 Dec. The first meaningful read comes at 30 closed trades.
- **The long holds pay overnight financing** on CFDs. The as-shares figures (Invest, index ETFs) are higher.
- **The markets are cash indices** standing in for the Trading 212 CFDs. Costs are today's spreads as a % of price; older eras had wider spreads.
- **The edges are small.** At 0.5% risk, about +2% a year since 2010 is the realistic expectation for the set, not a large return.

This is evidence about strategies, not personal financial advice.

# How the big money works, and what a retail trader can actually see (29 Nov 2026)

This is a research note for the "Big money" panel. For each method it records:

- whether you can get it (free, paid, or not at all);
- how late the data is;
- the nearest public proxy;
- what Edge Analyst does with it.

Practitioner claims are labelled as claims. Only signals tested in the backtest harness (`research/bigmoney_filters.json`) may feed a
card's conviction. Everything else is **context only (untested)**. Public information only: never non-public information.

## 1. How institutions get information

| What they use | Retail access | Delay | Closest public proxy | Edge Analyst |
|---|---|---|---|---|
| Bloomberg / Refinitiv terminals, sell-side research | Paid (~$25k/yr), research mostly not | Real time | Free news wires, company IR pages, SEC EDGAR | EDGAR filings by public date (Filings tab) |
| Their own order flow and the order book (who is buying) | **Not available** | – | Volume, VWAP, buy/sell volume estimate from bars | Estimated order flow (labelled an estimate) |
| Co-location, sub-millisecond news | **Not available** | – | None: the first move after a headline is gone before a retail trader sees it | Not attempted |
| Options positioning (dealer gamma, walls) | Partly: chains are free with a delay; vendors sell gamma estimates | 15 min to end of day | Free option chains (open interest by strike) | Context only. Gamma exposure is a *model* of dealer books, not observed inventory ([FlashAlpha](https://flashalpha.com/research/gamma-exposure), [SpotGamma](https://spotgamma.com/gamma-exposure)) |
| Volatility structure (VIX, term structure, skew) | Free | End of day / delayed intraday | ^VIX, ^VIX3M, ^VVIX, ^SKEW | **Tested** as a filter (section 4) |
| Positioning reports (CFTC Commitments of Traders) | Free | Tuesday positions, published Friday (3-day lag) | CFTC Traders in Financial Futures for NQ / ES | Context only, not loaded yet. The evidence is mostly from commodities and mixed ([AEA 2019](https://aeaweb.org/conference/2019/preliminary/paper/KkfN9BAN) finds managed-money informativeness; [farmdoc](https://farmdoc.illinois.edu/publications/smart-money-the-forecasting-ability-of-cftc-large-traders) finds little forecasting power) |
| 13F holdings | Free (SEC) | Up to 45 days after quarter-end | 13F filings | Context only. Long positions only, stale for high-turnover funds; selected long-horizon managers may still carry information ([Imperial](https://spiral.imperial.ac.uk/entities/publication/59bae988-0303-450f-8b11-62ebe5d8cb03); confidential holdings: [Columbia](https://business.columbia.edu/sites/default/files-efs/pubfiles/6037/Hedge_fund_skill.pdf)) |
| Short-sale volume / off-exchange trading | Free (FINRA) | Daily by 6 pm ET; short interest twice a month | FINRA daily short-sale volume | Context only. FINRA warns the files miss the offsetting buys and are not short interest ([FINRA](https://www.finra.org/finra-data/short-sale-volume-daily)) |
| Insider and congressional trades, government contracts | Free | Form 4 ≤ 2 business days; congress up to 45 days; contracts after the news | EDGAR, House PTRs, USAspending | Already in the Filings tab and tested in the strategy book (S3, S5, S21; only the insider day trade passed) |
| Economic calendar, central bank watching | Free | Scheduled | BLS, BEA, Fed, Forex Factory feed | Already used: event risk on every card, news blackout in the rulebook checklist |
| Alternative data (cards, satellites, web traffic) | Mostly paid and expensive | – | None worth it | Not attempted |

## 2. How they decide when to trade

- **Thesis, catalyst, level.** A view, a dated reason it should happen, and a price that proves it wrong. Edge Analyst's cards already
  carry the plan, the invalidation level and event risk. The brief's "trade case" puts these in that order.
- **Expected value, not hit rate.** Size and take trades on expectancy after costs, with risk limits fixed in advance. This is what the
  harness measures, and what your Part A risk rules enforce (0.5%, −2R day, −5R week).
- **Volatility-scaled sizing.** Constant risk per trade, sized from the stop distance (already in place).
- **Pre-mortem and post-trade review.** The card's "case against", plus the journal, which tags each trade with its strategy ID.

## 3. Footprints a retail trader can see

These are the institutional flows that leave visible marks, each with the evidence behind it:

- **Calendar rebalancing.** Harvey, Mazzoleni & Melone find that 60/40 rebalancers sell equities after stocks outperform bonds,
  linked to about −17 bp the next day, with the signal strongest at month-end ([AFA](https://afajof.org/management/viewp.php?n=144452),
  [Duke Fuqua](https://www.fuqua.duke.edu/duke-fuqua-insights/what-do-pensions-lose-from-rebalancing)). A Review of Financial Studies
  paper documents month-end cash-need pressure and a reversal afterwards ([RFS](https://academic.oup.com/rfs/article/33/1/75/5494694)).
  In Edge Analyst:
  - E48 (month-end rebalancing) was PROMISING but can't be replicated, because TLT starts in 2002.
  - **E24 turn of the month, the same calendar family, replicated on 19 indices.**
- **Volatility regime.** The VIX term structure's slope predicts next-quarter index returns better than the VIX level
  (Johnson: adjusted R² 5.2%, [paper](https://www.bauer.uh.edu/departments/finance/documents/seminars/Johnson_020712.pdf); see also
  [JRFM](https://mdpi.com/1911-8074/12/3/113)). Backwardation is rare: Cboe puts contango at more than 80% of the time since 2010
  ([Cboe](https://www.cboe.com/insights/posts/inside-volatility-trading-is-vix-backwardation-necessarily-a-sign-of-a-future-down-market/)).
  Short-horizon predictability is weak.
- **Trend followers (CTAs).** Systematic trend funds add to positions when prices cross their moving averages. That's the same idea as
  the monthly index trend rule, which **replicated** (+0.93R over 407 unseen international trades). Their exact trigger levels are
  vendor estimates; none were found in published research.
- **Dealer gamma.** When dealers are long gamma they sell rallies and buy dips, which dampens moves. When they're short gamma, they do
  the opposite. This rests on vendors' models of dealer books, and the gamma flip level differs from vendor to vendor
  ([Barchart](https://www.barchart.com/story/news/35528101/learn-how-gamma-exposure-reveals-volatility-fa)). Not testable for free
  historically: context only.

## 4. What Edge Analyst does with this

- **The "Big money" panel** shows free, daily-updated readings on every card:
  - VIX level and term structure (VIX / VIX3M);
  - VVIX and SKEW;
  - 10-year yield and dollar direction;
  - credit (HYG vs LQD);
  - oil and gold trend;
  - breadth (the share of the 30 liquid Nasdaq-100 stocks above their 50- and 200-day averages; today's members, so biased).

  It ends with one line, "with or against the big money", that says plainly when the readings disagree.
- **Tested before trusted.** Each reading is pre-registered as a filter on the strategies that held up (turn of the month, index trend,
  dip-buy) and judged once on their walk-forward / replication records. A reading that adds edge is labelled "tested: adds +X R"; the
  rest are labelled "context only (untested)". Results: `research/results/2026-11-29/BIGMONEY.md`.
- **Out of reach and not attempted:** real order-book flow, co-location, expert networks, non-public information of any kind, and paid
  alternative data. Paid options data (for gamma) would need your approval first.

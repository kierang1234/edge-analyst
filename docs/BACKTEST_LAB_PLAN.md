# Short-term backtest lab: what's already been tested, what's new, and where the brief conflicts (5 Dec 2026)

This answers "Edge Analyst — Short-Term Strategy Backtest Lab", the 112-strategy brief. It is written before any new run.

## 1. The repo, in 5 lines
- `quantscreen/` is the Python library: data providers (Yahoo, Alpaca SIP), the bar store (`data/bars.db`, 6.3 GB), the backtest engine (`bt/`: next-bar fills, stop first, gaps fill at the open, costs in R, tested), the decision engine, the journal and the alerts.
- `app/` is the FastAPI site on Render (free plan, 512 MB). It already has a Strategies page, a +R leaderboard, a test ladder, paper-trade logs, edge-decay demotion, email and push alerts, and risk limits.
- `research/` holds the harness, which already covers most of section 5: anchored walk-forward with purge and embargo, Trading 212 costs and financing, a 1.5x cost stress test, random, flipped and buy-and-hold baselines, and a deflated Sharpe ratio. It also holds about 30 strategy plug-ins, the pre-registered registry (`registry.md`), one-look replications and forward tests.
- GitHub Actions runs scans every 15 minutes, a nightly book run, and weekly runs of the walk-forward, research and edge jobs.
- About 900 tests (`pytest tests -q`).

## 2. The catalogue against what's already been tested
**Tested** means there is a results file and the verdict is final. Re-running a tested strategy on the same years is no longer out-of-sample: those years have already been seen, and several were one-look holdouts.

| # | Strategy | Status here | Result (source) |
|---|---|---|---|
| 1 | ORB | Tested | orb_1h was Rejected in Prompt 5. U17 ORB: −0.039R over 10,857 trades (RULEBOOK_EXTENDED). X101 failed. The engine's ORB loses on the CFD proxies. |
| 2 | ORB, stocks in play | Partly | Every intraday stock rule loses after the 0.27% stock-CFD spread (book S24-S60). This exact rule has not been run. |
| 3 | First → last half hour | Tested | E23 failed. eod_momentum failed (Phase 4). |
| 4 | Noise boundary | Tested | E19: QQQ +0.204R in development, failed on SPY and stocks. Forward test running. |
| 5 | Gap and Go | Tested | X103 and search_gap_go: no edge after costs. |
| 6 | Initial Balance breakout | **New** | |
| 7 | Opening-drive pullback | Partly | X1701 opening drive failed its replication (−0.258R over 3,299 trades). The 9-EMA pullback entry is new. |
| 8 | VWAP trend continuation | Tested | S7 vwap_pullback_1h, X105 and the engine's vwap_reclaim: none proven. vwap_reclaim lost on the CFD proxies. |
| 9 | Power hour | **New** | It is close to E23, which failed. |
| 10, 11, 15, 21 | RSI(2), cumulative RSI, %b, %R(2) | Partly | E20 (index dip-buy in an uptrend) is the same family. It replicated internationally at +0.030R over 3,757 trades and failed on the US in 1963-92. These exact indicators are new. |
| 12 | IBS | Tested | N1 failed. |
| 13 | Double 7s | Tested | N2 failed. |
| 14 | 3 down days | Tested | X1101 (down-day reversal) failed. |
| 16 | Turnaround Tuesday | Tested | N3 held up internationally (+0.025R) and failed on the US in 1962-92. It is in the short-term trial. |
| 17, 18 | Gap-down buy, small-gap fill | Tested | E31 (gap fade by size) and X104: no edge after costs. |
| 19 | VWAP band reversion | Tested | N6 failed. |
| 20 | Oops | Tested | C1 failed. |
| 22 | Stoch RSI cross | Tested | S9 stochrsi_vol_1h and email checks v2 and v3: none proven. |
| 23 | 1-week losers | **New** | Stocks only, so it carries survivorship bias. |
| 24 | Squeeze | Tested | E29 (4h and daily) and the engine's squeeze_breakout: none proven. |
| 25 | NR7 | Tested | E28 failed. X1701's NR7 / inside-day variant failed its replication. |
| 26 | Williams volatility breakout | **New** | |
| 27 | Donchian on 1h | **New** | |
| 28 | Inside bar breakout | Partly | It was one filter inside X1701. The standalone rule is new. |
| 29 | VIX spike | Tested | N5 failed. |
| 30 | Turn of month | Tested | E24 replicated (international +0.078R over 6,012 trades) but is ~0 since 2010. It is in the trial. |
| 31 | Overnight drift | Tested | E32. CFD financing kills it. |
| 32 | Pre-FOMC drift | **New** | |
| 33 | Pre-holiday | Tested | B1 was weak. D1 replicated internationally (+0.040R over 3,808 trades). Both are in the trial. |
| 34 | OPEX week | Tested | B2 was weak. E44 (opex pinning) was also tested. |
| 35 | Day-of-week / time map | **New** | A filter only. |
| 36-43 | ICT: Asia sweep, PDH/PDL sweep, Silver Bullet, Judas, OB retest, SMT, FVG continuation, London killzone | Tested | U1-U19, S24-S60 on 5m, 15m, 1h and 4h, the X7xx-X9xx searches and X1601-X1603. Nothing passes. S43 OTE was the best (+0.167R over 215 trades), then failed its replication (−0.218R). X1603 failed its one look at 2024-26. |
| 44 | 20-EMA pullback | Tested | S1 daily_pullback and the engine's trend_pullback: none proven. |
| 45 | HTF bias + LTF BOS | Tested | X501, X601 and U16 failed. |
| 46, 47, 48 | Supertrend, EMA 9/21 + VWAP, MACD | **New** | #47 is the sanity benchmark. |
| 49, 50 | Engulfing / pin bar at key levels | **New** | |
| 51 | 52-week / 20-day high with volume | Tested | C2 held up on unseen data but has faded since 2010. X107 and S2 tight base are also tested. |
| 52 | RVOL breakout | Tested | The original RVOL event study (`results/`) and E25: no edge. |
| 53 | PEAD, short hold | **New** | Yahoo's earnings dates only go back a few years. |
| 54 | Earnings gap fade | **New** | Was "not testable" (E42). Possible now with Alpaca News timestamps. |
| 55 | Insider cluster | Tested | E40, E40b, S3 and S21: nothing proven. S21 turned negative with real spreads. |
| 56 | Relative strength on weak days | **New** | E33 was planned, but memory limits stopped it. |
| 57 | Sector leader continuation | **New** | |
| 58 | EIA momentum | **New** | Uses USO 15m from Alpaca SIP, 2016 on. |
| 59 | Crude ORB | Tested | The ORB rules ran on USO among the CFD proxies. |
| 60 | Crude RSI(2) | **New** | |
| 61-63 | Large prints, CVD, absorption (IEX tape) | **New** | Needs a new loader for Alpaca trades, about 2-3% of the tape. |
| 64-67 | Volume profile, anchored VWAP, volume climax, OBV divergence | **New** | |
| 68 | FINRA short-volume ratio | **New** | Needs a new loader. |
| 69, 70, 73 | News shock, headline sentiment, analyst upgrades | **New** | Needs the Alpaca News API (Benzinga, 2015 on). Earlier these were "not testable". |
| 71, 76 | 8-K items, 13D filings | **New** | EDGAR acceptance timestamps. |
| 72 | Government contracts | Tested | S4 gov_contract_follow: nothing proven. |
| 74 | Macro release reaction | Partly | The news-drift forward test is running. Event filter E36 is also tested. |
| 75 | Congress, 2+ members | Partly | S5 and congress_buy_follow are tested (House only). Senate eFD needs a terms click-through, which is not allowed. |
| 77 | Index inclusion | **New** | Point-in-time announcement dates are hard to get for free. It may not be buildable. |
| 78-82 | Fundamental filters | **New** | Possible through SEC XBRL company facts, using filing dates. Before, these were skipped because Yahoo only gives today's figures. |
| 83 | Cross-sectional ranking | Partly | B3 index rotation held up. X106 (stocks) failed its locked years. |
| 84 | Pairs | Tested | C4 index pair reversion failed. Stock pairs are new. |
| 85, 86, 88, 90 | HMM regime, GARCH sizing, volatility seasonality, lead-lag | **New** | The Phase 5 playbook used rule-based regimes. |
| 87 | Meta-labelling | Tested | E35 and the factor audit: no skill. |
| 89 | Breadth | **New** | Point-in-time Nasdaq-100 membership exists (`data/n100_history.py`). |
| 91-94 | Options | Not testable | There is no free history. Build the daily collector now: status COLLECTING. |
| 95 | CTA time-series momentum | Tested | E21, TREND, X106 and B4 (on commodities, failed). The monthly trend replicated but has been negative since 2010. |
| 96, 97, 98, 100, 101 | CTA triggers, vol-control deleveraging, leveraged-ETF close, quarter-end, buyback blackout | **New** | |
| 99 | Month-end pension rebalancing | Tested | E48 was PROMISING in development. It is not in a forward test. |
| 102 | VIX term structure | Tested | E47 and the big-money filters: context only. |
| 103 | Cross-asset lead | Partly | E49 (credit) and the big-money filters (dollar, yields) didn't help. Gold vs the dollar is new. |
| 104, 106, 107, 108, 109, 110 | Fair-value gaps, commodity seasonality, gold vs real yields, dispersion, auction behaviour, market-maker fade | **New** | |
| 105 | Crude carry | Tested | The contango filter (big money) is context only. |
| 111 | Ensemble | Tested | E34 failed its replication. |
| 112 | Execution variants | Tested | X1801 (stable entries plus larger stops): all 6 lose before costs. |

Roughly 55 have been tested, about 50 are new and buildable on free data, and 4 (options) are collect-only.

## 3. Where the brief conflicts with the house rules or the facts
1. **Out-of-sample for the tested half.** The brief's 65/35 split would re-use 2016-2026 intraday and 1950-2026 daily data that those strategies were already judged on. Several of those years were one-look holdouts that have now been used. A re-run there is in-sample, whatever the split says.
2. **Dukascopy.** Its tick feed (datafeed.dukascopy.com) returned HTTP 503 to two plain requests today, 5 Dec 2026. Under the house rules, sites that refuse automated clients aren't scraped. The fallback is the data already here: Alpaca SIP 1m-1h on the 8 CFD proxies from 2016 (QQQ for US Tech 100, GLD for gold, USO for crude, and so on), Yahoo futures for 1h over ~2 years, and decades of daily cash-index data.
3. **Alpaca keys.** They are already in `.env`. The house rules say never ask for them or read them.
4. **Risk limits.** The brief says −3R a day, −6R a week and 3 open positions. Your rulebook, Part A, says 0.5% (max 1%) a trade, 2 trades a day, −2R a day and −5R a week, and that is what `engine/risk.py` enforces.
5. **Live alerts.** The brief wants alerts only on VALIDATED setups. That is already how trade calls work (proven only). The setup list also shows every setup with its record, by your call on 1 Dec. Any change to that waits for your say-so.
6. **Bars.** The brief says the "minimum OOS expectancy is +0.10R and the deflated Sharpe ratio must be above 0.95". That is stricter than the book's proof. Nothing tested here so far has cleared it. The best since 2010 is around +0.02-0.05R.

## 4. Your decisions (5 Dec 2026)
- Already-tested strategies: carry their existing results into the lab's leaderboard, with the source file. They are not re-run.
- Risk limits: keep the rulebook (0.5% per trade, 2 trades a day, −2R a day, −5R a week). `engine/risk.py` is unchanged.
- Order: the price-only new strategies come first, on bars already stored. The new data loaders (Alpaca News, the IEX tape, FINRA, EDGAR 8-K / 13D, XBRL) come in a second stage. The options collector starts with them.

## 5. Status (6 Dec 2026)
- Batch 2 has run: 14 event / flow / cross-market strategies, 57 variants (209 across both batches). None is VALIDATED or PROMISING;
  10 rejected, 4 too few trades. The closest were M62 CVD confirmation on the QQQ tape (+0.127R over 204 trades from 2025, interval
  includes 0, neighbours not positive) and M89 breadth (+0.064R over 296). Details in `research/RESULTS.md`.
- Stage 2 data loaders are built (EDGAR 8-K / 13D, XBRL quality, FINRA short volume, the QQQ SIP tape) and the options-chain collector
  runs nightly (test only after 12 months, new pre-registration).

### Earlier status (5 Dec 2026, evening)
- Batch 1 has run: 41 cells and 152 variants. None is VALIDATED. L10 RSI(2) is PROMISING and is paper-traded in the short-term
  trial. Details are in `research/RESULTS.md` and the run's `report.html`. The Strategies page has a "Backtest lab" card
  (`/api/research/lab`).
- Alerts are unchanged. Trade calls already need a proven setup, and nothing validated, so no new alert path was added.
- Still to do:
  - Stage 2 data loaders and the options collector: done 6 Dec 2026 (Alpaca News wasn't needed by any batch 2 rule).
  - Stage 3 overlays (regime, GARCH sizing, meta-labelling), which apply only to PROMISING strategies.
  - A monthly re-run job.

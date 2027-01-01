# Accuracy testing (2 Nov 2026)

Run from the project root: `.venv/bin/python research/consistency_audit.py`, `research/bias_study.py <15m|1h|4h|d_fut|d_stk|w>`, `research/rule_study.py <15m|1h>`.

## 1. Consistency audit (every market + 8 stocks)
Checks: stop on the right side of entry, TP1/TP2 beyond entry in order, R:R matches the prices shown, risk 0.5-4 ATR,
chart's last close vs the live price, today's high/low vs price, VWAP inside today's range, PDC inside PDH/PDL,
LONG/SHORT on the correct side of VWAP, data age, invest levels in order.
- Fixed: R:R was computed from unrounded prices (EURUSD showed 2.0 vs 2.13).
- Fixed: US index 5m/15m bias used futures bars ~15 min late; the newest cash bars are now appended in-session.
- Fixed: bad futures ticks (a 29,562 print in a 28,300 market) are capped before charts, levels and bias.
- Fixed: the live status said "STOP HIT" for breakout plans that had never triggered; it now tracks whether an entry happened.
- Known: DAX/FTSE/VIX run ~15-20 min late on Yahoo; CME futures 10-15 min. The app labels the delay.

## 2. Does the bias predict the next move? (forward return in ATRs, share of up moves)
| Timeframe | Strong Bear | Strong Bull | Verdict |
|---|---|---|---|
| 15m (60d, 12 markets), +16 bars | -0.23 ATR, 49.8% up | -0.13 ATR, 47.4% up | no edge |
| 1H (2y, 12 markets), +24 bars | +0.12, 53.7% | +0.23, 51.3% | no directional edge (slight mean reversion in hit rate) |
| 4H (2y), +30 bars | +0.44, 55.1% | +0.30, 52.6% | no edge, slight mean reversion |
| Daily markets, +20 days | +0.39, 56.5% | +0.63, 58.1% | weak trend edge |
| Daily stocks, +20 days | +0.68, 57.8% | +0.74, 57.8% | none |
| Weekly (markets + stocks), +13 weeks | +0.61, 60.9% | +1.07, 64.4% | modest trend edge |

Changes: invest bias weights moved to Weekly 45% / Daily 25% / Monthly 25% / 1H 5% (was 30/35/20/15). The site now
says intraday readings are for timing, not direction.

## 3. Day-trade direction rules as simulated trades (avg result in R per trade, standard error)
1H bars, 2 years, 12 markets, stop 1.2 ATR, TP 2R, 8-bar window:
| Rule | n | avg R |
|---|---|---|
| Current long (HTF>=2, LTF>=0, above VWAP) | 37,201 | +0.028 (±0.006) |
| ...and weekly not bearish | 29,892 | +0.032 |
| ...but weekly bearish | 7,309 | +0.013 |
| Current short (HTF<=-2, LTF<=0, below VWAP) | 27,051 | 0.000 |
| ...and weekly not bullish | 11,560 | +0.036 |
| ...but weekly bullish | 15,491 | -0.027 |

15m bars, 60 days: current short +0.036 -> +0.057 with the weekly filter; against the weekly trend -0.082 (longs).

Change: LONG/SHORT now also require the weekly trend not to be against the trade; otherwise the call is WAIT with
an explanation. The scan penalises counter-weekly setups and the live status downgrades them.

Honest bottom line: even the best intraday rules average only a few hundredths of an R per trade before spreads.
The day-trade signals are a disciplined framework, not a proven money-maker; position sizing and skipping
counter-trend trades matter more than any single signal.

## Trade plans after spreads, out-of-sample (plan_study.py, Nov 2026)

16 scan markets x 5 holding times. Rules: entry {trend continuation, pullback to 21-EMA, 20-bar breakout}
x {no filter, weekly trend not against} x stop {0.75, 1, 1.5, 2 ATR} x target {1, 1.5, 2, 3R}, both sides.
One trade at a time, entry next bar's open, typical CFD spread charged, gaps through the stop filled at the open.
Chosen on the first 60% of each history, judged on the last 40%.

| Hold | Old plan (trend, 1.5 ATR, 2R) | Best plan in-sample | Same plan out-of-sample |
|---|---|---|---|
| 15 min | -0.27R | breakout, 2 ATR, 3R: -0.18R | -0.20R |
| 1 hour | -0.15R | trend, 2 ATR, 3R: -0.11R | -0.10R |
| A few hours | -0.04R | breakout + weekly, 2 ATR, 3R: -0.01R | -0.03R |
| 1 day | -0.05R | breakout + weekly, 2 ATR, 3R: +0.01R | -0.05R |
| 1 week | +0.03R | breakout + weekly, 1 ATR, 3R: +0.12R | **+0.06R (longs +0.10R)** |

Before spreads the intraday rules were about 0R; the spread turns them negative (worst on 15m, where stops are small).
Tuning the plan per market looked great in-sample and lost out-of-sample (overfitting), so the scan now uses one plan
per holding time and only trusts a single market's record if it made money in both halves of its history.

## Email ordered check (confluence_v2), in-sample replay (research/email_v2_study.py, 10 Nov 2026)

Development data only, every bar closed before the holdout start (21 Dec 2025). Futures: Yahoo continuous front-month 1h bars,
Jul 2024 to Dec 2025 (rolls can leave gaps). Stocks: QQQ + 14 stocks from the bar store, regular session, Jan 2024 to Dec 2025
(today's large caps: survivorship bias). Settled like the forward test: next-bar fill, half at T1 and half at T2, stop first,
costs from data/costs.csv (unconfirmed estimates; corn, soybeans, wheat and bonds fall back to the generic stock row).
**In-sample, not out-of-sample.** Full = all 4 steps + 2 confirmations; close = a plan + 5 of 9 checks.

| Group | Markets | All trades | Won | Avg R | Full | Won | Avg R | Close | Won | Avg R |
|---|---|---|---|---|---|---|---|---|---|---|
| Index futures | 4 | 422 | 41.9% | -0.05 | 87 | 50.6% | +0.03 | 335 | 39.7% | -0.07 |
| Metals and energy | 7 | 671 | 45.9% | +0.01 | 94 | 46.8% | -0.01 | 577 | 45.8% | +0.01 |
| Agricultural | 6 | 332 | 47.3% | -0.01 | 51 | 43.1% | -0.12 | 281 | 48.0% | +0.01 |
| Bonds | 5 | 529 | 31.4% | -0.49 | 76 | 31.6% | -0.38 | 453 | 31.3% | -0.51 |
| Stocks | 15 | 649 | 42.5% | -0.05 | 118 | 46.6% | -0.08 | 531 | 41.6% | -0.05 |

Reading: no group shows an edge after estimated costs; most are near break-even and bonds lost clearly (possibly partly
because their costs use the generic stock row). Per-market figures are in backtests/email_v2_insample.json; most markets have
too few full setups to judge. The emails quote the group figure on each card. The forward test (validation/forward_confluence_v2.json)
is the real check.

## Email check v3 (confluence_v3), in-sample replay (research/email_v2_study.py --v3, 10 Nov 2026)

Same data, settlement and caveats as the v2 replay above, but v3's rules: liquidity sweep, 4H bias (structure + EMAs) with the sweep
against it, 1H break of structure, IFVG/FVG/order block, a target reachable before the 21:00 UK close-out, and 2 of 3 of Stochastic
RSI, volume and EMAs. Every trade closes the same day. **Without the Edge Analyst scan filter the emails add** (not replayable).
**In-sample, not out-of-sample.**

| Group | Trades | Won | Avg R |
|---|---|---|---|
| Index futures | 57 | 28.1% | -0.30 |
| Metals and energy | 114 | 34.2% | -0.19 |
| Agricultural | 45 | 57.8% | +0.33 |
| Bonds (not emailed) | 96 | 24.0% | -0.86 |
| Stocks | 98 | 42.9% | -0.11 |

Reading: on the index futures and metals and energy, v3 did worse in-sample than v2 (+0.03R and -0.01R for v2 full setups).
Fewer trades, and the same-day close-out cuts trades before the draw. Agricultural is positive but with 45 trades it is
within noise. Not tuned on these results: any change is a new pre-registered hypothesis.

## v4 split-half study (research/email_v4_study.py, 10 Nov 2026)

Variants, split date and selection rule pre-registered in setups/email/v4_variants.json before the run. Base: v2 full setups;
filters from v3 and session timing. Development data only (before 2025-12-21), bonds excluded; futures Jul 2024 to Dec 2025,
QQQ + 14 stocks Jan 2024 to Dec 2025. Part A = signals before 2025-06-01, part B = on or after. Costs are unconfirmed estimates.
**All in-sample (development); part B only guards against picking a part-A fluke.**

| Variant | Filters | A trades | A won | A avg R | B trades | B won | B avg R |
|---|---|---|---|---|---|---|---|
| v4a | 4H bias | 79 | 51.9% | +0.06 | 33 | 51.5% | -0.04 |
| v4b | 4H bias, session opens | 49 | 49.0% | +0.01 | 24 | 50.0% | -0.09 |
| v4c | 4H bias, same day | 68 | 51.5% | +0.08 | 27 | 48.1% | +0.01 |
| v4d | 4H bias, StochRSI + EMA | 12 | 75.0% | +0.38 | 1 | - | - |
| v4e | 4H bias, no order-block-only | 58 | 51.7% | +0.04 | 23 | 47.8% | -0.17 |
| v4f | 4H bias, opens, StochRSI + EMA | 7 | 71.4% | +0.41 | 1 | - | - |
| v4g | session opens | 289 | 52.6% | +0.01 | 136 | 51.5% | +0.07 |
| v4h | 4H bias, opens, same day | 49 | 49.0% | +0.05 | 24 | 45.8% | -0.03 |

Rule outcome: v4c chosen on part A, **not accepted** (27 part-B trades, under the 30 required). v4 is not used; the emails stay on
v2 + v3. Every average is within about one standard error of zero (A se 0.07 to 0.34, B se 0.09 to 0.21). v4d and v4f look strong
but on 12 and 7 trades. v4g is positive in both halves but by less than its error. None of this shows an edge; a variant worth
following needs a forward test, not a re-pick from this table.

## Backtest lab, batch 1 (5 Dec 2026): the 112-strategy brief's new price-only ideas

Pre-registered in `research/lab/PREREG.md` (commit c5f5430) before any run. There are 41 strategy cells and 152 variants. Each
cell's best in-sample variant was judged out-of-sample (intraday 2023 on, daily 2017 on) on the brief's ten fixed criteria
(`research/lab/criteria.json`), using Trading 212 CFD costs. The run is `results/lab/20261205-1628_c5f5430/` (`report.html`,
`leaderboard.csv`); the site's copy is `backtests/research/lab.json`.

- **VALIDATED: none.**
- **PROMISING: L10 RSI(2) dip in an uptrend** (indices, gold and oil, daily). Out-of-sample: 243 trades, +0.194R after costs
  (+0.231R before), 95% interval +0.046 to +0.334, profit factor 1.69. It failed the FDR correction, the deflated Sharpe (0.51) and
  the 60%-of-years check (37 of 62). It joins the short-term trial from 7 Dec (`research/forward_short_l10.json`), virtual only.
- **Close, but rejected:**
  - L48 MACD zero cross 1h: 736 trades, +0.130R; the interval includes 0 and it's positive in only 5 of 11 years.
  - L100 turn of the quarter: 234 trades, +0.113R; the interval includes 0.
  - L21 Williams %R(2): 402 trades, +0.098R.
- **Every other intraday idea loses after costs.** Most lose before costs too: initial balance, opening drive, power hour,
  EIA, gap reversal, EMA cross, Supertrend, engulfing/pin bars, value area, anchored VWAP, liquidity fade, inside bars, OBV,
  volume climax. L26, the Williams volatility breakout, can't be judged on daily bars: its stop is the day's open, so the worst
  case counts nearly every day as a loss.
- **Too few trades:** L107 gold vs the dollar and real yields (28 trades, +0.257R), L60, L97, L66h, L66d.
- Never re-run these on the same years. A refinement is a new id, pre-registered.
- Known flaw (found 6 Dec 2026 while building batch 2): the simulator skips a signal on the bar where the previous trade exits at
  its close, so L106's open-to-close seasonality trades counted every other day only (sample halved, not biased toward either
  side). L106 stays REJECTED and isn't re-run; batch 2 has an opt-in flag (`after_exit_ok`) for back-to-back day trades.

## Backtest lab, batch 2 (6 Dec 2026): event, flow and cross-market ideas

Pre-registered in `research/lab/PREREG2.md` (with its erratum) before any run: 14 strategies, 57 variants. The ten fixed criteria and
the FDR / deflated-Sharpe corrections now count all 209 variants the lab has tried (batches 1 and 2). Each strategy's best in-sample
variant was judged out-of-sample: daily 2017 on, intraday and FINRA 2023 on, QQQ tape 2025 on. Costs are Trading 212's CFD spreads. The
run is `results/lab/20261206-1659_1e6a30b_b2/` (`report.html`, `leaderboard.csv`); the site's copy is `backtests/research/lab.json`.

Data: EDGAR 8-K items and SC 13D filings by acceptance time (a filing after 09:30 New York counts from the next session), XBRL 10-K
quality by filing date, FINRA daily short volume (Aug 2018 on), and the QQQ trade tape from Alpaca SIP (2 Jan 2024 to 30 Nov 2026, all
731 sessions, reduced to 1-minute tick-rule features). A date-parsing bug had skipped 248 tape days; it was fixed and the days were
fetched before the run, so the run saw the whole tape. Stocks are today's members (survivorship).

- **VALIDATED: none. PROMISING: none.**
- **Closest, still rejected:**
  - M62 CVD confirmation on the QQQ tape (exit at the close): 204 trades from 2025, +0.127R after costs (+0.183R before); 95%
    interval -0.118 to +0.397. It fails the FDR correction and the deflated Sharpe, and its neighbouring settings aren't positive,
    so the best variant looks picked, not robust. Under two years of out-of-sample tape.
  - M89 breadth (share of the Nasdaq-100 above VWAP): 296 trades, +0.064R (+0.121R before costs); the interval includes 0, profit
    factor under 1.2, positive in 6 of 11 years.
- **Loses after costs, most of it real:** M101 buyback-blackout regime (2140 trades, -0.036R, interval below 0), M68 FINRA short
  volume (3555 trades, -0.050R, interval below 0; +0.009R before costs), M2 opening-range breakout on stocks in play (1637 trades,
  -0.079R), M76 SC 13D (206, -0.047R, interval below 0), M53 post-earnings drift short hold (342, -0.076R), M90 mega-cap lead-lag
  (152, -0.066R), M61 large-print imbalance (174, -0.114R), M56 relative strength on weak days (150, -0.330R).
- **Too few trades (under 50 out-of-sample), all negative:** M54 earnings gap fade (19), M71 8-K item reaction (11), M74 FOMC statement
  reaction (40, -0.756R), M63 absorption at key levels (49, -1.43R).
- Order flow from the tape (M61, M62, M63) can't be judged on 2025-26 alone: M62 is the only one that stayed positive, and its
  neighbours didn't. It isn't paper-traded: only a PROMISING status joins the trial, and re-picking it from this run would be
  hindsight. A refined tape rule needs a new id, a new pre-registration and tape data after 30 Nov 2026.
- Never re-run these on the same years.

## Strategy search round 22 (6 Dec 2026): gold swing trades (user's request)
Pre-registered before any run (commit 1ceec33): `setups/search/X2201_v1.json`, `X2202_v1.json`; gold only (GC=F, Yahoo daily,
priced as the Trading 212 gold CFD: GOLD row spread + its overnight fee, profile `gold_cfd`). Development data only (bars before
2024-01-01); the walk-forward picks each year's variant from earlier years only. Ledger now 74 cells.
- **X2201 channel breakout swing** (20-day breakout, long and short, 2 ATR stop, 3 ATR trail, up to 63 bars; menu: dollar filter x
  two exits): no walk-forward record (no variant was positive on its training years, so it sat out every fold). Whole development
  history, in-sample: 182 trades, **+0.083R before costs, -0.224R after** (best variant -0.195R).
- **X2202 weekly swing with a weakening dollar** (week's end: gold above its 50-day average and up over 10 sessions while the dollar
  index fell; one-week hold; long and short): no walk-forward record. Whole history: 350 trades, **+0.057R before costs, -0.050R after**.
- **Why they fail: the overnight fee, not the spread.** With a 2 ATR stop (~2.4% of price), T212's gold CFD costs about 0.008R for
  the spread, then about 0.017R a night long (0.041%) and 0.005R short: 3 nights 0.06R, 7 nights 0.13R, 30 nights 0.52R (long).
  A gold edge of +0.06 to +0.08R before costs survives only holds of about 3-4 nights on the CFD. No finalist, no locked-years look,
  nothing joins virtual trading. Never re-run; a shorter-hold or cheaper-instrument version is a new registration.
- **Round 23 (same day, user's request: a 2-3 night gold swing; registered before the run, commit 63278a8, noted as not independent of
  round 22):** X2301 (the channel breakout held 3 sessions; menu dollar filter x exit 3 sessions / all at 1R) and X2302 (the weekly
  dollar signal held 3 sessions): no walk-forward record (sat out every fold). Whole history, in-sample: X2301 395 trades, +0.049R
  before costs, -0.029R after (best variant -0.019R); X2302 504 trades, -0.014R before costs, -0.078R after. Shortening the hold
  cut the fee but also most of the edge: the gold swing's small gain before costs sits in the later days. No gold swing on the CFD
  clears costs. Ledger 76 cells. Never re-run.
- **Round 24 (6 Dec 2026, user's request: gold held long in Trading 212 Invest, no nightly fee; registered before the run, commit
  7b1beb0, noted as not independent of round 22 and X203):** costs 'shares' (0.31% round trip), no overnight fee, GC=F daily, 2010-2023.
  - X2401 gold channel breakout, long only (20-day high close, 3 ATR stop, 4 ATR trail, up to 252 bars; menu dollar filter x exits):
    walk-forward **48 trades 2010-01 to 2023-11, +0.24R after costs (+0.34R before), 46% won; 95% interval -0.13 to +0.63R, includes 0;
    89th percentile of random entries**. Not a finalist (needs 100+ trades, strict interval above 0, above the 90th percentile).
    Whole history in-sample: +0.38 to +0.47R over 66-83 trades per variant. About 0.3 trades a month: too few to prove anything.
  - X2402 gold monthly trend (X203's rule on gold alone): 18 trades in the whole development history, +1.96R in-sample; no
    walk-forward record (never 30 training trades, so it sat out every fold).
  - Removing the nightly fee turns the gold breakout from negative (round 22: -0.22R) to positive, but the sample is far too small for
    proof. No finalist, so no look at 2024-2026 (a gold rally that would flatter any long rule anyway). Nothing joins virtual trading.
    Ledger 78 cells. Never re-run.
- **Round 25 (6 Dec 2026, 'keep going'; registered before the run, commit 8b4ee8c, noted as not independent):** X2501 = round 24's gold
  breakout long hold, config unchanged (hash 5f88a1ed89b9: close above the 20-day high, buy next open, 3 ATR stop, 4 ATR trail, up to
  252 bars), on the monthly trend's two ETF groups as Invest shares (0.31% round trip, no nightly fee); menu SPY-trend filter x exits.
  - etfs (40): walk-forward 1785 trades 2010-2023, **+0.145R** after costs, 95% interval +0.04 to +0.24, strict interval includes 0,
    98th percentile of random entries. Not a finalist.
  - etfs_wide (140): walk-forward **5990 trades 2010-2023, +0.182R** (+0.315R before costs), 40% won, 95% interval +0.07 to +0.31,
    strict interval +0.004 to +0.43, 100th percentile: **FINALIST**. Current pick 'base' (no filter, trail exit).
  - **One look at 2024-01-01..2026-11-20 (holdout_X2501_etfs_wide.json): PASS** on the pre-registered test: 1286 closed trades,
    +0.418R, 95% interval +0.18 to +0.68. Trades still open on 2026-11-20 not counted (protocol default).
  - **Caveats found after the look (descriptive, not a new test):** BIL and SHV (T-bill ETFs; stops ~0.07% of price, so tiny price
    drifts are huge in R) gave 216R of the 538R. Without the 4 cash-like ETFs (BIL SHV SHY VCSH): +0.238R over 1267 trades, interval
    +0.06 to +0.45, still positive. By year (without them): 2024 -0.05R, **2025 +0.89R**, 2026 -0.07R: one year carries it. Random
    entries on the same years did as well (53rd percentile): 2024-2026 rewarded holding almost anything. Development years without the
    cash ETFs (whole history, base variant): +0.18R over 5907, but 6 of 14 years negative, including 2021, 2022 and 2023.
  - Verdict: passes the protocol's bar, but it is a trend-following rule that pays in trending years (2020, 2025) and loses in
    between; not shown to beat random holds on the locked years. Virtual trading from 7 Dec 2026 (`validation/forward_lab_r25.json`,
    both cells, variant base, judged once at 100 closed trades and 20 signal days). Not a trade call. Ledger 80 cells. Never re-run.
- **X2501 replication on unseen markets (6 Dec 2026, one look; plan research/replicate_x2501.json committed before the run, ec152cd;
  `research/replicate_x2501.py` -> backtests/research/replicate_x2501.json, research/results/2026-12-06-x2501/REPLICATE_X2501.md):**
  the rule frozen (variant base), shares cost 0.31%, against random entries with the same markets and holding lengths.
  - 15 international indices 1979-2026: 1717 trades, **+0.268R**, interval +0.17 to +0.36, 98th pct: replicates. Before 2010 +0.50R (885),
    **2010 on +0.024R (832)**. 14 of 15 markets positive (STOXX50E -0.31R).
  - US indices 1962-2009: 461 trades, **+0.492R**, interval +0.28 to +0.71, 100th pct: replicates (the 5 indices overlap heavily).
  - 17 commodity futures 1998-2026 (gold left out): 1564 trades, **+0.107R**, interval +0.02 to +0.19, 88th pct: replicates by the
    pre-registered rule (above the 50th). Before 2010 +0.21R (602), **2010 on +0.039R (962)**. Futures not back-adjusted.
  - Reading: a real trend-following effect that holds across markets and decades, but like the other trend rules here (TREND, turn of
    month) most of it is before 2010; on unseen markets since 2010 it is about +0.03R a trade, small next to cost errors. Its 2010-2026
    ETF record (+0.15 to +0.18R) is better, partly from bond and cash ETFs. Ladder: X2501 CONSISTENT (6 of 6), 7th in BEST_STRATEGIES.md,
    with the caveats on its row. Still no trade call: the forward test (from 7 Dec) is the judge.
- **X2501 by asset class and era (6-7 Dec 2026, descriptive, in-sample; `research/x2501_breakdown.py` ->
  research/results/2026-12-06-x2501/BREAKDOWN.md, backtests/research/x2501_breakdown.json):** variant base on all 180 ETFs' history.
  Where it made money since 2010: US broad / style funds +0.52R (2010-16), +0.51R (2017-23), +0.55R (2024-26); US sectors +0.28 to +0.34R;
  international stocks +0.08 to +0.25R; bonds positive until 2023, -0.09R in 2024-26; commodities -0.10R then +0.13R / +0.27R;
  **currencies lose every era since 2010 (-0.25 to -0.35R)**. Against random entries on the same ETFs with the same holding lengths
  (2010 on), every class except currencies (1st percentile) is at the 95th-100th percentile: the breakout timing, not just holding, adds.
  Cash ETFs are an artefact (tiny stops). Never pick a class from this table: a class-filtered version would be a new rule needing fresh data.
- **X2501 in the combined set (7 Dec 2026, descriptive; `research/portfolio_x2501.py` -> research/results/2026-12-06-x2501/PORTFOLIO_X2501.md,
  backtests/research/portfolio_x2501.json):** on the 15 international indices with PORTFOLIO.md's sizing (0.5% a signal, split across the
  day's markets). X2501 alone: +3.7%/yr since 1980 but **+0.6%/yr since 2010 with a 23% drawdown**. Added to the steady three (B3, E20, N3):
  since 2010 +1.9%/yr (max DD 7.6%) becomes +2.5%/yr (max DD 26.6%): a little more return for over three times the drawdown. Its monthly
  correlation with the others is near 0 (+0.55 with C2, the other momentum rule). On index markets since 2010 it does not earn its risk;
  its post-2010 case rests on US stock ETFs (BREAKDOWN.md). Not added to any recommended set.
- **Round 27 (7 Dec 2026; registered before the run, commit f094a32, noted as not independent): X2701 = X2501's breakout long hold,
  unchanged, on US stocks (today's S&P 1500 + Nasdaq-100, ~1500) as Invest shares.** Walk-forward 2010-2023: **58,874 trades, +0.145R**
  after costs (+0.187R before), 40% won, strict interval +0.08 to +0.21, BUT **10th percentile of random entries**: random buys on the same
  stocks with the same holding lengths did better. With today's members (survivorship) and a 2010-2023 bull market, holding almost any
  surviving stock paid; the breakout timing adds nothing on single stocks. Not a finalist: no PIT check, no look at 2024-2026, nothing joins
  virtual trading. Contrast: on ETFs the same rule beat random entries (95th-100th pct). Ledger 82 cells. Never re-run.
- **Round 28 (7 Dec 2026; registered before the run, commit 733feb5, not independent): X2801 / X2802 = X2501's ETF breakout held one week /
  two weeks (5 / 10 sessions; same stop and trail), Invest shares, 180 ETFs.** No walk-forward record (no variant ever positive on earlier
  years). Whole development history: one week +0.01 to +0.03R before costs, **-0.06R (40 ETFs) / -0.15R (140 ETFs) after**; two weeks +0.05 to
  +0.09R before, **-0.02R / -0.09R after** (the 140-ETF group's cost in R is inflated by bond and cash ETFs' tiny stops). The breakout's edge is
  in the long holds: cut to a week or two, little is left before costs and the 0.31% round trip takes it. Answers the user's question on
  few-day holds for this rule: no. Ledger 86 cells. Never re-run.

## Volatility-scaled sizing (7 Dec 2026, pre-registered `research/sizing_vol.json`, commit 6e3cf3c; `research/sizing_vol.py`)
Same trades and R as PORTFOLIO.md (seen before: a sizing study, not new strategy evidence); only the risk per signal changes. Steady three
(B3, E20, N3), monthly Sharpe: flat 0.51 (1980-2009) / 0.58 (2010-2026). V1 per-market vol scaling: 0.42 / 0.59, deeper drawdown (14.0% vs
10.3%). V2 portfolio vol targeting: 0.41 / 0.75 (2010-2026 drawdown 5.4% vs 7.6%; Sharpe difference 97.5% interval +0.04 to +0.32), but worse
1980-2009. Verdict for both: **no help** (the rule needed better Sharpe in both eras). Keep flat 0.5% sizing. V2's recent gain is a hindsight
observation: testing it needs a new id and fresh data. Never re-run.

## Strategy search round 29 (7 Dec 2026): low-volatility rotation on equity ETFs (X2901)
Pre-registered (commit 99d2ed9) before any run: hold the 10 lowest-volatility (252-day) of 120 equity ETFs, monthly, Invest shares, 5 ATR stop.
Walk-forward (development years, traded only when earlier years were positive): 90 trades 2015-01 to 2023-10, -0.076R net (gross -0.021R),
95% interval -0.42 to +0.29, 15th percentile of random entries: not a finalist (also under 100 trades). The whole development history reads
+0.548R over 271 trades, but that is in-sample and carried by the years before 2015: the walk-forward years lose. Long-only low volatility on
equity ETFs adds nothing here. No holdout look. Never re-run.

## Strategy search round 30 (8 Dec 2026): US payrolls day on European index CFDs (X3001)
Pre-registered (commit 2600907) before any code or run: Savor and Wilson's (2013) announcement-day premium. On a US payrolls Friday
(BLS rule, approximate) buy 6 European cash indices (^GDAXI ^STOXX50E ^FCHI ^AEX ^IBEX ^SSMI; ^FTSE left out: no real Yahoo open) at
the open, 1 ATR stop, out at the close (the 08:30 New York release falls inside their session). Index CFD costs (research harness convention,
new profile `eu_index_cfd`, about 0.01R a trade). Walk-forward (development years): 479 trades 2010-02 to 2022-12, -0.065R net (gross -0.058R),
95% interval -0.18 to +0.05, 0th percentile of random entries: not a finalist; it does not join virtual trading (negative net R). The whole
development history reads +0.070R over 1977 trades (1988-2023, in-sample), so any premium sits before 2010 and has gone since, as with the
other calendar effects here. No holdout look. Never re-run.

## Strategy search round 33 (9 Dec 2026): month-end pension rebalancing on US index CFDs (X3301)
Pre-registered (commit 70e5bef) before any run: Harvey, Mazzoleni and Melone (2025, NBER w33554), funds that hold fixed stock/bond weights
rebalance near month-end. At the close 4 sessions before a month's last session, spread = the S&P 500's month-to-date return minus TLT's; above
+2% sell, below -2% buy, at the next open, on ^GSPC ^NDX ^DJI ^RUT (index CFDs); 2 ATR stop; out at the month's last close. Menu: big_spread
(|spread| > 4%) on/off. New cost profile `index_cfd` (each index's own row + overnight fee; US30 / US2000 rows are unconfirmed estimates and are
charged US500's fee). Walk-forward (development years, out-of-sample fold scoring): 260 trades 2010-02 to 2023-07, +0.138R net (gross +0.161R),
58% won, 95% interval -0.004 to +0.278, strict interval (1 - 0.05/98) -0.10 to +0.38, 100th percentile of random entries. Positive on each of the
4 markets (+0.11 to +0.18R; they trade the same days, so they are not independent). Not a finalist (strict interval includes 0), so no locked-years
look. Whole development history (2003-2023, in-sample): base +0.144R over 671 trades, big_spread +0.188R over 391. Joins live virtual trading
(validation/forward_lab_r33.json, variant big_spread, from 2026-12-10); at about one signal day a month its 100-trade judgement is years away
(estimated 2032). Never re-run; a changed rule is a new id.

## Strategy search round 34 (10 Dec 2026): return-seasonality rotation on 19 world index CFDs (X3401)
Pre-registered (commit d497438) before any run: Heston and Sadka (2008, JFE) and Keloharju, Linnainmaa and Nyberg (2016, JF, "Return
seasonalities"): a market's past returns in a calendar month predict its return in that month later. At each month-end, score each of 19 cash
indices (4 US + the 15 international indices of the short-term trial) by its average return in the coming calendar month over the last 20
complete earlier years (10 needed); hold the top 3 (buy at the next open, 5 ATR stop, sell at the open after the first month-end out of the
top 3); long only; menu flags trend (above the 210-day average) and positive (score > 0), 4 variants; `index_cfd` costs (rows without a T212
figure use DE40's spread % and US500's fee, estimates). Walk-forward (development years, out-of-sample fold scoring): 138 trades 2010-01 to
2022-12, -0.130R net (gross -0.080R), 48.6% won, 95% interval -0.251 to -0.006 (below 0), strict interval (1 - 0.05/105) -0.374 to +0.101,
0th percentile of random entries. The rule loses before costs too. It sat out the last fold (no variant positive on earlier data). Whole
development history (in-sample, every year): base +0.074R over 684 trades (gross +0.122R), trend +0.103R over 439, but random holds of the
same indices and lengths did better: the gain is the equity premium, not the seasonal ranking. Not a finalist; nothing joins virtual trading
(negative walk-forward record). Never re-run; a changed rule (e.g. long-short, commodities) is a new id.

## Account-level check of the ETF rules (1 Jan 2027, `research/account_level.json` -> ACCOUNT_LEVEL.md)
Registered before the run, one look, on data already seen (descriptive). 2008-01 to 2026-11, 180 ETFs, equal slots, no borrowing, estimated Invest costs.
ETF-TREND 3.39% a year (Sharpe 0.53, max drawdown -13.8%), X2501 3.98% (0.53, -15.4%), half of each 3.74% (0.60, -10.9%); SPY held 10.90% (0.62, -52.3%).
Verdict for all three: SAFER, NOT RICHER. Uninvested cash earned 0% by assumption. Never re-run; a changed version is a new id.

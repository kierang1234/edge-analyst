# Strategy library A–S: data plan, instruments, features, rules and test protocol (draft for approval, 7 Dec 2026)

Status: **plan only. Nothing has been run.** Once you approve it, each strategy's file and config are committed before its first
backtest (pre-registration), and a changed rule becomes a new version. Every threshold below is a default living in
`config/strategies.yaml`, not in code. Section 5 lists what overlaps earlier tests. The audit and architecture are in `ARCHITECTURE.md`.

## 1. Data plan (free sources, every record stamped with when it became public)

| Input | Source | History | Timestamp used | Rate limit / catch | Ireland |
|---|---|---|---|---|---|
| US stock / ETF bars 1m–1d | Alpaca SIP (have keys) | 2016 on | bar open, UTC | ~200 req/min; latest 15 min withheld | yes |
| Index / futures / FX / commodity bars | Yahoo | 1d decades, 1h ~2 y, 15m 60 d | bar open | unofficial; ~15 min delay | yes |
| Index CFD intraday history beyond 2 y | ETF proxies on Alpaca (QQQ SPY DIA IWM GLD SLV USO UNG; EWG/EWU/EWJ/FEZ for Europe and Japan) | 2016 on | bar open | proxy, labelled; ETF hours ≠ CFD hours | yes |
| VIX, DXY, 10y, real yields | Yahoo ^VIX, DX-Y.NYB, ^TNX; FRED DFII10 (10y TIPS) | decades | FRED publishes the next business day: shift by +1 day | FRED key free | yes |
| Earnings dates, EPS actual vs estimate | Yahoo `earnings_dates` | ~5–8 y large caps | release time (BMO / AMC) | no revenue estimates, no guidance | yes |
| Guidance | 8-K Item 2.02 text via EDGAR (keyword: raise / lower / reaffirm) | 2001 on | 8-K acceptance time | keyword rule untested; labelled | yes |
| News timestamps | SEC 8-K acceptance times (exact); GDELT DOC / GKG (BigQuery free tier) | 8-K 2001 on; GDELT 2015 on | 8-K exact; GDELT "first seen" (only ~30% exact) | GDELT 250 rows a call | yes |
| Insiders | SEC Form 4 (have it) | 2006 on | FILING time | 10b5-1 flag only from 2023 (footnote / checkbox) | yes |
| Analyst actions | Yahoo `upgrades_downgrades` | several years | **date only** | no time of day; firm names inconsistent | yes |
| Short interest | FINRA equity short interest files | years | publication date (~8 business days after settlement) | twice a month | yes |
| Macro calendar + actuals | BLS, BEA, Census, Fed (have dates); FRED actuals | decades | release time | **consensus not free** | yes |
| Macro consensus | Forex Factory feed, collected forward from now; or your CSV | forward only | release time | **no history** | yes |
| EIA crude / gas storage | EIA API v2 (free key) | 1982 / 1994 on | Wed 10:30 ET / Thu 10:30 ET | **no free consensus**: proxy = change vs 5-year average for that week | yes |
| OPEC+ decisions | manual CSV (dates of meetings and outcomes) | — | meeting end | no free structured feed | — |
| COT | CFTC public reporting API (legacy + disaggregated) | 1986 on | Friday 15:30 ET release | holidays shift the release | yes |
| Breadth | computed from stored daily bars (S&P 500, Nasdaq-100 point-in-time) | 2005 on | daily close | survivorship on S&P members | yes |
| Slow fundamentals | SEC XBRL company facts (revenue, debt, equity) | 2009 on | filing date | estimate revisions not free | yes |
| European stocks | Yahoo daily / 1h | daily decades, 1h ~2 y | bar open | no free insider / filing feed | yes |

**No usable free source, and the fallback:**
- **Guidance:** the keyword rule above, or the reduced strategy (EPS surprise only).
- **Macro consensus:** forward collection plus your CSV. J's backtest uses the size of the first 5-minute move as the "surprise" proxy,
  and says so.
- **EIA consensus:** the seasonal-change proxy.
- **Estimate revisions:** dropped from E and I (the reduced versions are tested and labelled).
- **OPEC+:** manual CSV.
- **Tick volume:** not used. CFD volume isn't available; the futures or ETF volume is used and flagged.

## 2. Instrument config (`config/instruments.yaml`)

One row per instrument:
- name (Trading 212's, per your brief and `data/t212_cfds.txt`), feed symbol, backtest proxy, asset class
- trading hours, sessions (UTC by date, so daylight saving is handled)
- typical spread and slippage, with a pessimistic multiplier
- nightly financing (long / short), point value, currency
- correlation group

Starting universe:

| Group | Instruments (T212 name → feed) |
|---|---|
| US indices | US Tech 100 → NQ=F / QQQ; US 500 → ES=F / SPY; Wall Street 30 → YM=F / DIA; US Small Cap 2000 → RTY=F / IWM |
| EU indices | Germany 40 → ^GDAXI / EWG; Europe 50 → ^STOXX50E / FEZ; UK 100 → ^FTSE / EWU |
| Asia indices | Japan 225 → ^N225 / EWJ |
| Energy | Oil (WTI) → CL=F / USO; Brent → BZ=F / BNO; Natural Gas → NG=F / UNG |
| Precious metals | Gold → GC=F / GLD; Silver → SI=F / SLV |
| Industrial metals | Copper → HG=F / CPER |
| Agriculture | Corn, Wheat, Soybeans → ZC=F / ZW=F / ZS=F (daily only; CORN / WEAT / SOYB intraday) |
| US stocks | S&P 500 + 400 + 600 + Nasdaq-100 (stored), with sub-groups mega-cap tech, semis, software, energy, miners, banks, health, consumer |
| EU stocks | the Euro Stoxx 50 members on Yahoo (daily, 1h ~2 y): technical-only strategies, no insider data |

Sessions per instrument:
- Asia 00:00–06:00, London 07:00–10:00, New York 13:30–16:00 UTC (index CFDs)
- each European index's own cash open (08:00 Frankfurt / London)
- commodities follow CME Globex hours

Cost rows come from Trading 212's published spreads (`data/costs.csv`, read 22 Nov 2026), plus the nightly fee for CFD holds.
Rows with `confirmed=false` are flagged on every result that uses them.

## 3. Features (`quantscreen/lib/features/`, each unit-tested, each computed from data public at time t only)

- **Volume:** RVOL by time of day (vs the same bar over the previous 20 sessions; exists: `data/rvol.py`); volume spike at a level;
  pre-market volume (stocks, Alpaca extended hours); "volume = proxy" flag.
- **Price:** VWAP and distance in ATR; opening range 5 / 15 / 30 min; pre-market and overnight high / low; Asia / London / NY session
  high / low per instrument.
- **ICT blocks:** sweep, BOS / CHoCH, FVG / IFVG, order block, breaker (existing `engine/smc/blocks.py`, as in your rulebook Part B).
- **Trend and gaps:** ATR(14); higher-timeframe trend (20/50/200 MAs, structure); gap %.
- **Relative strength:** vs the index and vs the sector ETF (20 / 63 days).
- **SMT:** one instrument makes a new session extreme while its pair doesn't, within N bars.
- **Catalysts:** catalyst type from 8-K items / GDELT keywords (earnings, guidance, contract, analyst, regulatory, M&A, other); minutes
  since the first public time; no-news flag (no 8-K, no GDELT match in the 18 h before the open); keyword sentiment (untested, labelled).
- **Earnings:** EPS surprise % and its percentile in the company's own history; guidance flag (8-K keywords); revenue surprise not
  available.
- **Insiders:** net open-market buying 30 / 90 days ÷ market cap; distinct buyers / sellers; CEO / CFO flag; 10b5-1 excluded where
  flagged.
- **Analysts:** action, target change %, firm, the firm's past hit rate (5-day move in the call's direction, computed only from earlier
  calls).
- **Short interest:** % of float (float from Yahoo today: labelled), days to cover.
- **Macro:** release, time, actual, change vs the previous release; surprise in standard deviations only where consensus exists
  (forward); a map of release → instruments.
- **Commodities:** EIA change vs the 5-year average for that week; COT net speculative position percentile (3-year and 5-year); seasonal
  profile computed from training years only.
- **Cross-asset:** DXY, 10y real yield direction (FRED), VIX bucket, breadth (% above the 50-day, advance / decline from stored bars),
  index weights (today's, labelled).
- **Slow fundamentals:** revenue growth y/y (XBRL by filing date), debt / equity.
- **Pairs:** 60-day rolling correlation; leader / laggard catch-up rate (from training years only).

## 4. Strategies (shared interface; defaults in brackets, all configurable)

Interface: `eligible(instr, t) → fundamental(t) → trigger(bars_closed_by_t) → levels (entry, stop, T1, T2) → exits → time stop`.

**Default for every strategy unless stated:**
- Entry on the bar after the trigger bar closes (limit at the level, cancelled after 4 bars).
- Stop at the structural level, at least 0.25 ATR.
- T1 = 2R (half off, stop to entry), T2 = 3R.
- Stop first when a bar touches both. Gaps fill at the open.
- Costs from the instrument row, plus financing per night held.
- Stocks are tested twice: as T212 CFDs (shorts allowed, 0.27% spread, nightly fee) and as Invest shares (long only, 0.15% FX fee, no
  nightly fee).

### Stocks
- **A. Earnings gap continuation (intraday).**
  - Fundamental: EPS surprise > 0 [and guidance raised, where the 8-K flag exists].
  - Quant: gap ≥ [4]%, RVOL ≥ [3]x over the first [15] min, the index's daily close above its 20-day MA.
  - Trigger: after the [15]-min opening range, a pullback holds VWAP or the gap level (low ≥ the prior close + 50% of the gap), then a
    15m close above the OR high.
  - Levels: stop below the pullback low; 2R / 3R.
  - Exits: flat at 15:55 ET.
- **B. Insider cluster + trigger (1–5 days).**
  - Fundamental: ≥ [2] distinct insiders made open-market buys (P code), public in the last [30] days; total ≥ [0.01]% of market cap.
  - Quant: close > 20-day MA; 63-day relative strength vs SPY > 0.
  - Trigger: 1h sweep of the lowest low of the last [20] 1h bars, then a 1h BOS up within [6] bars.
  - Levels: stop below the sweep low.
  - Exits: time stop [5] sessions.
- **C. News catalyst momentum (intraday).**
  - Fundamental: an 8-K or GDELT item public < [60] min before the trigger, type ≠ "other".
  - Quant: RVOL ≥ [5]x.
  - Trigger: a 5m close above the pre-market high, then the first pullback holding VWAP (low ≥ VWAP), then a 5m close above the pullback
    high.
  - Levels: stop below the pullback low, capped at [0.5] ATR; 1.5R / 2.5R.
  - Exits: time stop [90] min.
- **D. Failed-news fade (intraday, short).**
  - Fundamental: positive item (as C) and a gap up ≥ [3]%.
  - Trigger: a sweep of the pre-market high (5m high above it, close back below), then a 5m close below VWAP with RVOL ≥ [2]x.
  - Levels: stop above the sweep high. T1 = 50% gap fill; T2 = the prior close.
  - Exits: flat at 15:55 ET.
- **E. Post-earnings drift swing (2–5 days).**
  - Fundamental: EPS surprise in the top [20]% of that company's history [+ guidance raised] (revisions: not available, so dropped).
  - Trigger: skip day 1. On days 2–3, a pullback holds the gap level or the day-1 low, then a 1h BOS up.
  - Levels: stop below the pullback low. T1 = the next weekly high or 3R; rest trailed at 2 ATR(1h).
  - Exits: time stop [5] sessions.
- **G. Short squeeze (intraday–3 days).**
  - Fundamental: short interest ≥ [15]% of float or days to cover ≥ [5] (last published report), plus a positive item in the last [24] h.
  - Trigger: a 15m close above max(pre-market high, 20-day high) with RVOL ≥ [3]x, then the next bar holds VWAP.
  - Levels: stop [1.5] ATR(15m) below. Partial at 2R; rest trailed at 2 ATR.
  - Exits: time stop [3] sessions.
  - Size: [0.5]x.
- **H. Analyst upgrade + relative strength (1–3 days).**
  - Fundamental: upgrade or target raise ≥ [10]% from a firm with ≥ [20] earlier calls and a hit rate ≥ [55]% (date only: the action
    must be dated the day before or before 08:00 ET the same day; the Yahoo date can't tell, so **the same-day version can't be tested**).
  - Trigger: the gap holds for the first 30 min (no 5m close below the prior close), then a 30-min OR breakout while QQQ ≥ its open.
  - Exits: time stop [3] sessions.
- **I. Growth quality breakout (2–5 days).**
  - Fundamental: revenue growth y/y ≥ [20]% (last filed 10-Q / 10-K), debt / equity ≤ [1.5] (revisions not available).
  - Trigger: the 10-day range ≤ [0.6]x the 50-day average range and the close within [5]% of the 52-week high; a daily close above the
    10-day high on RVOL ≥ [2]x; entry on the 1h retest of the breakout level or an FVG within it.
  - Levels: stop below the retest low.
  - Exits: time stop [5] sessions.
  - Tested with and without the growth filter.
- **L. Insider selling + failed breakout (short, 1–3 days).**
  - Fundamental: ≥ [3] distinct insiders made open-market sales (S code, not 10b5-1 where flagged), public in the last [30] days.
  - Trigger: a new 20-day high swept (1h high above it, close below), then a 1h BOS down and a close below VWAP.
  - Levels: stop above the sweep.
  - Exits: time stop [3] sessions.
  - Tested with and without the insider filter.

### Cross-asset
- **F. Sympathy laggard (intraday–2 days).**
  - Pairs: same sub-group stocks, CL=F ↔ energy stocks, GC=F ↔ miners (GDX members), HG=F ↔ copper miners. A pair is eligible only if
    its 60-day correlation ≥ [0.6] and its training-years catch-up rate ≥ [55]%.
  - Fundamental: the leader has a catalyst (as C) and moves ≥ [2] ATR. The laggard moves ≤ [0.5] ATR.
  - Trigger: SMT (the leader breaks its session extreme, the laggard doesn't), then the laggard sweeps the opposite side and makes a BOS
    in the leader's direction.
  - Exits: exit if the leader closes back inside its pre-catalyst range; time stop [2] sessions.
- **J. Macro event reaction (intraday).**
  - Fundamental: CPI, NFP, PMI, FOMC, ECB, BoE, BoJ releases; release → instruments map.
  - Trigger: the pre-release range = the [30] min before. The first spike sweeps one side within [15] min. Reversal = a 5m BOS the other
    way; continuation = a retest of the broken range edge holding.
  - Quant: surprise bucket = the actual vs consensus z-score where consensus exists (forward only); in the backtest, the bucket is the
    first 5-min move in ATR (proxy). No trade in the smallest bucket.
  - Exits: time stop [120] min.
- **K. No-news gap fade (intraday).**
  - Fundamental: the no-news flag; gap ≥ [2.5]% (stocks) or ≥ [0.75]% (indices, vs the prior cash close).
  - Trigger: the open fails at the pre-market / overnight extreme (a sweep, then a 5m close back inside), then a VWAP loss (gap up) or
    reclaim (gap down).
  - Levels: target the prior close; stop beyond the extreme.
  - Quant: results reported by gap size, RVOL and time of day.

### Indices
- **N. Cross-index SMT (intraday).**
  - Pairs: US Tech 100 / US 500 / Wall Street 30; Germany 40 / Europe 50.
  - Trigger: one makes a new session high (low) while the other doesn't within [3] bars (15m), then a 15m BOS in the failing index's
    direction.
  - Rules: no trade within [30] min of a high-impact release. Results reported per pair and session.
- **Q. Mega-cap earnings → index (intraday).**
  - Fundamental: after-hours EPS surprise of a top-[10] Nasdaq-100 weight (today's weights: labelled); signal = weight × surprise
    percentile ≥ [threshold].
  - Trigger: the next session's 15-min OR; a sweep of the overnight high / low against the earnings direction, then a BOS with it (or a
    fade if the OR breaks against it, tested as its own variant).
  - Exits: flat at the close.
- **R. Breadth divergence (intraday–3 days).**
  - Fundamental: the index makes a 20-day high while % of members above the 50-day MA falls ≥ [10] points from its level at the previous
    20-day high (mirror at lows).
  - Trigger: a daily or 1h sweep of the high, then a 1h BOS against it.
  - Exits: time stop [3] sessions.

### Commodities
- **M. Inventory reaction (intraday).**
  - Fundamental: EIA crude (Wed 10:30 ET) and gas storage (Thu 10:30 ET). Surprise = change minus the 5-year average change for that
    week, in standard deviations (proxy).
  - Trigger: as J.
  - Quant: no trade in the smallest bucket.
- **O. Gold / silver vs USD and real yields (intraday–3 days).**
  - Fundamental: DXY 5-day trend and the 10y real yield 5-day change (FRED, shifted to its publication day); no Fed event within
    [24] h.
  - Trigger: SMT between gold and inverted DXY on 1h; then a gold sweep and BOS.
  - Exits: time stop [3] sessions.
  - Tested with and without the yields filter.
- **P. COT extreme + reversal (2–10 days).**
  - Fundamental: the speculators' net position in the top / bottom [10]% of its last 3 years (as of the last RELEASE).
  - Trigger: a daily or 4h sweep of the 20-day high (crowded long) or low (crowded short), then a 4h BOS against the crowd.
  - Exits: time stop [10] sessions.
  - Thresholds tested at 5 / 10 / 20%.
- **S. Seasonality + trigger (2–10 days).**
  - Fundamental: the calendar window's average return over the training years only, needing ≥ [10] years with ≥ [65]% the same sign.
  - Trigger: a daily sweep and a 4h BOS in the seasonal direction inside the window.
  - Exits: time stop at the window's end or [10] sessions.

## 5. Overlap with earlier tests (results files in the repo)

| Strategy | Earlier evidence | What's new here |
|---|---|---|
| A | PEAD short hold −0.076R (lab batch 2), ORB stocks in play −0.079R, earnings gap fade too few | the earnings + guidance filter and VWAP-hold trigger |
| B | insider_buy_follow, S3, S21 (negative after spreads), E40 / E40b: nothing proven | the 1h sweep + BOS trigger; Invest-shares version |
| C, D | not tested (Alpaca news too short) | all |
| E | PEAD short hold failed | the 2–5 day drift with day-2/3 entry |
| G, H, P, Q | not tested | all |
| I | S2 tight base not proven; X2701 breakout on stocks not a finalist | the growth filter |
| L | insider_sell_follow forward test (from 23 Nov) | the failed-breakout trigger |
| F | lead-lag mega-caps → QQQ −0.066R | stock/commodity pairs, the SMT trigger |
| J | FOMC statement reaction too few (−0.76R) | other releases; surprise buckets (forward) |
| K | gap fade by size (E31, X104) no edge; first-15-min reversal after a big gap −0.226R | the no-news filter |
| N | SMT in U-rulebook / S24–S60: nothing passes | per-pair / session split (a new pre-registration) |
| R | breadth (Nasdaq-100 above VWAP) +0.064R, rejected | the daily breadth divergence |
| M | EIA inventory momentum −0.235R | the reversal / continuation split by surprise proxy |
| O | gold vs dollar and real yields +0.257R, too few trades | more markets (silver), the SMT trigger |
| S | crude / gas / gold seasonality day trades rejected; gold CFD swings killed by financing | the 2–10 day trigger version |

Years already used for one-look holdouts (2024-01-01 → 2026-11-20 for the search protocol, the factor holdout) are **not** reused as
"out-of-sample" for strategies close to those already judged (B, I, K, N, S). Their honest test is the walk-forward on earlier years,
then forward paper trading from approval.

## 6. Test protocol

1. **No look-ahead:** every feature reads only records with `public_utc ≤ t`. Signals use completed bars; fills on a later bar. A test
   per strategy shifts all data after t and checks the signal at t doesn't change.
2. **Costs:** per instrument, plus a pessimistic run at 1.5x spread and slippage, plus the nightly fee for every night held.
3. **Split:**
   - anchored walk-forward (yearly folds on daily, quarterly on intraday) with purge / embargo
   - parameters picked from a small fixed menu (≤ 16 variants) on training folds only
   - the stitched out-of-sample record is the result
4. **Reports** per strategy AND per asset class / group:
   - trades, win %, average R, expectancy, profit factor
   - max drawdown in R, longest losing streak, Monte Carlo 5–95% drawdown
   - by regime: trend / chop (ADX or 50-day slope), VIX < 20 / ≥ 20
   - by session / time of day and by catalyst type
5. **Ablation:** rerun with each fundamental / quant filter removed. A filter that doesn't raise out-of-sample expectancy is dropped
   (logged).
6. **Multiple testing:** every strategy × group × variant counts as a trial. Approval needs the day-blocked bootstrap interval above 0
   at 1 − 0.05 / N **and** a deflated Sharpe > 0.95.
7. **APPROVED criteria** (you set the status; I never do):
   - ≥ 100 out-of-sample trades (or a plain statement that free data can't reach it)
   - positive expectancy at pessimistic costs
   - no single year, regime or instrument > 50% of the profit
   - better than 90% of random entries with the same holding time
8. **Data-reliability flags** per strategy:
   - proxy volume
   - proxy surprise (J, M)
   - date-only timestamps (H)
   - GDELT "first seen" times (C, D, K)
   - today's index weights (Q)
   - survivorship (stock universes, R)

## 7. Phase 1 deliverables after your OK

- `config/instruments.yaml`, `config/strategies.yaml`.
- Adapters: earnings (Yahoo), analyst (Yahoo), FINRA short interest, CFTC COT, EIA, FRED real yields, GDELT (BigQuery free tier or the
  DOC API), 8-K items (exists), OPEC+ CSV.
- Features in section 3 with tests.
- No strategy runs until each file is committed.

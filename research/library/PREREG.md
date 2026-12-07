# Strategy library A-S: pre-registration (Phase 2, written 7 Dec 2026, before any run)

The source is `docs/STRATEGY_LIBRARY.md`, sections 4 and 6. This file fixes what free data allows: the markets, the years, the
operational trigger, the variant menu and the judgement. It is committed before the runner exists.

After any result is seen, nothing here changes. A changed rule gets a new id (A2, ...) and its own pre-registration.

The fixed numbers are in `research/library/criteria.json`. The defaults in brackets come from `config/strategies.yaml`. The user
sets the status (TESTING / APPROVED / RETIRED); this study never changes it.

## Shared rules

### Bars, fills and exits
- **Bars:**
  - Alpaca SIP for 5m, 15m and 1h (regular session unless stated), and for 4h built from completed 1h bars
    (`research.harness.data.four_hour`).
  - Yahoo for daily bars.
- **Signals:** only on a completed bar. Every feature reads only what was public at the signal bar's close (`quantscreen/lib`).
- **Fills:** `research.harness.sim`, the same simulator as all earlier studies.
  - The default entry is at the open of the next bar.
  - Brief entries "on a retest" are a limit at the level, from the next bar, cancelled after 4 bars.
  - Stop first when a bar touches both the stop and a target. Gaps fill at the open.
  - A stop exit pays 0.05 ATR extra slippage.
- **Levels:**
  - The stop is at the rule's structural level, at least 0.25 ATR from entry.
  - Targets are T1 = 2R (half off) and T2 = 3R, with the stop moved to entry after T1, unless the rule says otherwise.
  - Time stops are as written. Intraday rules close at 15:55 New York (the close of the last full 5m bar before 16:00).
- **Positions:** one at a time per market and variant.

### Operational definitions
These are fixed here because the brief's wording leaves room for choice.
- **Sweep** (of a level L) at bar k:
  - bullish: Low[k] < L and Close[k] > L;
  - bearish: High[k] > L and Close[k] < L.
- **BOS after a sweep** at bar i, within W bars of the sweep:
  - bullish: Close[i] > the highest High from the sweep bar to bar i-1;
  - bearish: Close[i] < the lowest Low over the same bars.
  - The stop is beyond the sweep bar's extreme.
- **Pullback holds a level:** a bar whose Low is at or below the level + 0.1 ATR while its Close is above the level (bullish; mirrored
  for bearish).
- **RVOL:** cumulative volume today / the same time of day over the previous 20 sessions (`research.harness.data.intraday["rvol"]` is
  per bar; the cumulative version uses `quantscreen.data.rvol`).
- **ATR:** 14 bars of the trigger timeframe. "Daily ATR" is the previous completed day's.

### Costs
- **Source:** `research.harness.costs` (Trading 212 spreads from `data/costs.csv`, financing per night held), as in every earlier
  study.
- **Proxies without their own row** (e.g. GDX, XLE, UUP) pay the stock CFD spread. That is conservative.
- **Three cost cases:**
  - normal;
  - pessimistic: spread and slippage x1.5, financing x1.5;
  - for stock longs, Trading 212 Invest shares: the `STOCK_INVEST` row, 0.34% round trip, no nightly fee. This row is an estimate.

### Walk-forward
- **Folds:** anchored.
  - Daily and swing rules use yearly folds.
  - Intraday rules use quarterly folds.
- **Variant pick:** in each fold, pick the variant with the best average net R over training trades that EXITED more than 5 days
  before the fold starts.
  - At least 30 training trades are needed.
  - If the best training average is 0 or below, the strategy sits that fold out.
- **The result:** the stitched out-of-sample record. The first fold starts once there is a full year of training data.

### Years
Some years are already used. The one-look holdouts (2024-01-01 → 2026-11-20) are not reused as out-of-sample for strategies close to
those already judged: **B, I, K, N, S**. Their record stops on 2023-12-31. Every other record ends on 2026-11-30.

### Ablation
- Every fundamental or quant filter is a switch.
- The walk-forward is re-run with each filter forced off (the same menu otherwise). A filter that doesn't raise the out-of-sample
  average is reported as "adds nothing", and the reduced rule is reported too.
- Ablation runs are not trials for picking; they are counted in N for the multiple-testing bar.

### Judgement (criteria.json)
- **N** = every variant run, including ablations, across all strategies × market groups.
- **MEETS THE CRITERIA (your call to approve)** needs all of these:
  - 100+ out-of-sample trades;
  - the day-blocked bootstrap interval of the average net R above 0 at 1 − 0.05/N;
  - deflated Sharpe (monthly R, N trials) > 0.95;
  - average net R > 0 at pessimistic costs;
  - no single year, instrument or regime (QQQ above/below its 200-day; VIX < 20 / ≥ 20) holding over 50% of the total profit;
  - better than 90% of random entries with the same market, side, stop distance, holding time and cost.
- **PROMISING:** out-of-sample average > 0 with the plain 95% interval above 0, but not every check.
- **TOO FEW:** under 100 out-of-sample trades, which is said plainly when free data can't reach it.
- **NOT SUPPORTED:** everything else.

### Reported per strategy and per asset class
- Trades, win %, average R (gross, net, pessimistic, Invest shares where relevant), profit factor, max drawdown in R, longest losing
  streak, Monte Carlo 5-95% drawdown.
- By regime, by session / hour and by catalyst type where one exists.
- The variant picked per fold.
- Data-reliability flags (the list in section 6.8 of the source).

## Markets and data per strategy

"N100" = today's Nasdaq-100 members (survivorship-biased: the flag travels with every number). Stock intraday is Alpaca 5m, 2020-01-02 on.

| ID | Markets | Bars | Record | Fundamental data | Reduced / flags |
|---|---|---|---|---|---|
| A | N100 | 5m + daily | 2021-Q1 → 2026-11 | earnings times (altdata events) + EPS surprise (Yahoo) | guidance flag dropped (no free source); variant tests EPS only |
| B | N100 ∩ insider store | 1h + daily | 2018 → 2023 | Form 4 by filing date (22:00 New York) | % of market cap uses today's shares (labelled); 0.01% filter as a switch |
| C | N100 | 5m (pre-market + regular) | 2021-Q1 → 2026-11 | 8-K acceptance time, type ≠ other | **no GDELT** (refused): 8-K only |
| D | N100 | 5m (pre + regular) | 2021-Q1 → 2026-11 | as C, "positive" = any non-other 8-K (no sentiment source) | sentiment untestable: any catalyst |
| E | N100 | 1h + daily | 2018 → 2026-11 | earnings + EPS surprise percentile (own history, past only) | revisions + guidance dropped |
| F | pairs: mega-cap tech members (5m, 2020+); GLD→GDX, USO→XLE (15m, 2016+) | 5m / 15m | quarterly | leader catalyst: 8-K for stocks; none for commodities (dropped) | catch-up rate + correlation from training only |
| G | N100 | 5m (pre + regular) + daily | 2021-Q1 → 2026-11 | FINRA days to cover (point in time); % float uses TODAY's float (variant, labelled) | catalyst = 8-K in 24 h |
| H | N100 | 5m + daily | 2021-Q1 → 2026-11 | Yahoo rating changes (date only → next session); firm hit rate from earlier known outcomes | date-only timestamps |
| I | N100 | daily + 1h | 2018 → 2023 | XBRL revenue growth (10-Q quarters, first filing); debt/equity dropped (no point-in-time equity tag across firms) | growth filter as a switch |
| J | QQQ SPY GLD USO | 5m (pre + regular) | 2017-Q1 → 2026-11 | FOMC 14:00 (fomc_dates.csv), ISM manufacturing 10:00 (first business day, rule), NFP 08:30 (BLS rule: 3rd Friday after the reference week) | CPI / ECB / BoE / BoJ: no free history; **proxy surprise** (first 5m move in ATR) |
| K | indices QQQ SPY DIA IWM (2016+); N100 (2020+) | 5m (pre + regular) | → 2023-12-31 | no-news: no 8-K in the 18 h before the open (stocks); no FOMC / NFP / ISM that day (indices) | index gap vs prior regular close |
| L | N100 ∩ insider store | 1h + daily | 2018 → 2026-11 | Form 4 sales (S code; 10b5-1 not flagged before 2023: not excluded) | insider filter as a switch |
| M | USO (crude), UNG (gas) | 5m | 2021-Q1 → 2026-11 | EIA history files, seasonal surprise z (5 years), Wed / Thu 10:30 | consensus proxy; ETF volume |
| N | QQQ-SPY, QQQ-DIA, SPY-DIA | 15m | 2017 → 2023 | FOMC / NFP / ISM times for the 30-min blackout | DE40 / EU50 dropped (no intraday history) |
| O | GLD, SLV (UUP for the dollar) | 1h | 2017 → 2026-11 | FRED DFII10 (next day 16:30), DXY daily (DX-Y.NYB) 5-day trend, FOMC 24 h | yields filter as a switch |
| P | GLD SLV USO UNG CPER (commodities), QQQ SPY DIA IWM (indices) | daily + 4h | 2018 → 2026-11 | CFTC COT legacy, by release time; shutdown weeks skipped | 5 / 10 / 20% grid |
| Q | QQQ | 5m | 2017-Q1 → 2026-11 | top-10 N100 by TODAY's weight: AAPL MSFT NVDA AMZN GOOGL META AVGO TSLA COST NFLX; AMC report the evening before | today's weights (labelled); weight × surprise reduced to membership + surprise percentile |
| R | QQQ (breadth from N100 daily, survivorship) | daily + 1h | 2017 → 2026-11 | none | survivorship breadth |
| S | GLD SLV USO UNG CPER (4h, 2016+); seasonality from their futures' daily bars 2000+ | daily + 4h | 2018 → 2023 | none | windows = 10 sessions from each month's first session |

## Rules and variant menus (≤ 16 variants; first value = the brief's default)

Stocks are judged on CFD costs. Long trades also show Invest shares.

- **A. Earnings gap continuation** (long; gap down mirrored as a short).
  - Setup: earnings public before the session's open (BMO the same day, or AMC the evening before), EPS surprise > 0 (short: < 0),
    gap ≥ g%, QQQ's last daily close above its 20-day average (short: below).
  - Trigger: after the 15-min opening range, a 5m bar holds VWAP or the gap level (prior close + 50% of the gap), then a 5m close
    above the opening-range high. Cumulative RVOL ≥ r at the trigger.
  - Stop below the pullback low. Flat at 15:55.
  - Menu: g {4, 2.5} × r {3, 2} × index filter {on, off} = 8.
- **B. Insider cluster + trigger** (long).
  - Setup: ≥ m distinct insiders with P-code buys public in the last 30 days; total value ≥ 0.01% of market cap (switch); daily close
    > 20-day MA; 63-day RS vs SPY > 0.
  - Trigger: a 1h sweep of the lowest low of the previous 20 1h bars, then a BOS up within 6 bars.
  - Stop below the sweep low. Time stop 5 sessions.
  - Menu: m {2, 1} × mcap filter {on, off} × trend + RS {on, off} = 8.
- **C. News catalyst momentum** (long).
  - Setup: an 8-K (type ≠ other) public within w minutes before the trigger; cumulative RVOL ≥ r.
  - Trigger: a 5m close above the pre-market high; then the first pullback holding VWAP; then a 5m close above that pullback's high.
  - Stop below the pullback low, capped at 0.5 daily ATR. T1 1.5R, T2 2.5R. Time stop 90 min.
  - Menu: w {60, 390} × r {5, 3} = 4.
- **D. Failed-news fade** (short).
  - Setup: an 8-K (≠ other) public between the prior close and the open; gap up ≥ g%.
  - Trigger: a 5m sweep of the pre-market high (high above it, close back below), then a 5m close below VWAP with cumulative
    RVOL ≥ 2.
  - Stop above the sweep high. T1 = 50% gap fill; T2 = the prior close. Flat at 15:55.
  - Menu: g {3, 2} × RVOL {2, 1.5} = 4.
- **E. Post-earnings drift** (long on a top surprise; short on a bottom surprise).
  - Setup: surprise percentile ≥ 100 − p (own history, at least 8 earlier reports).
  - Trigger: on session days 2-3 after the report, a 1h pullback holds the day-1 low (short: high), then a 1h BOS.
  - Stop below the pullback low. T1 = 3R (half), the rest trailed at 2 ATR(1h). Time stop 5 sessions.
  - Menu: p {20, 10} × side {long only, both} = 4.
- **F. Sympathy laggard.**
  - Setup:
    - leader move since the open ≥ 2 bar ATR, laggard ≤ 0.5 bar ATR;
    - pair 60-day correlation ≥ c;
    - training catch-up rate ≥ 55%, computed on daily bars before the fold;
    - stocks need a leader 8-K the same day.
  - Trigger: SMT (the leader at a new session extreme in the last 3 bars, the laggard not), then the laggard sweeps its opposite
    session extreme and makes a BOS the leader's way within 6 bars.
  - Exit when the leader closes back inside its opening 30-min range. Time stop: end of the next session.
  - Menu: c {0.6, 0.4} × catalyst {on, off} = 4.
- **G. Short squeeze** (long).
  - Setup: days to cover ≥ d (latest published report), an 8-K in the last 24 h.
  - Trigger: a 15m close (built from 5m) above max(pre-market high, 20-day high) with cumulative RVOL ≥ 3, then the next 15m bar's
    low stays at or above VWAP; entry at the following bar's open.
  - Stop 1.5 ATR(15m). Half at 2R, the rest trailed at 2 ATR. Time stop 3 sessions. Half size (reported in R, sized in the
    advisor only).
  - Menu: d {5, 3} × catalyst {on, off} × float-based (short ≥ 15% of today's float instead of days to cover) {off, on} = 8.
- **H. Analyst upgrade + RS** (long).
  - Setup: an upgrade or a target raise ≥ t% public before the open (date-only, so the previous date); the firm has ≥ 20 earlier
    calls on any N100 stock with known outcomes and a hit rate ≥ h%.
  - Trigger: no 5m close below the prior close in the first 30 min, then a 5m close above the 30-min opening range high while QQQ is
    above its open.
  - Time stop 3 sessions.
  - Menu: t {10, 5} × h {55, 50} × firm filter {on, off} = 8.
- **I. Growth quality breakout** (long).
  - Setup: the 10-day range ≤ 0.6 × the 50-day average daily range × 10; the close within 5% of the 52-week high.
  - Trigger: a daily close above the previous 10-day high with RVOL ≥ 2 (daily volume / 20-day average). Entry: a limit at the
    breakout level on the next session's 1h bars (4 bars).
  - Stop below the 10-day low or 1 daily ATR, whichever is closer (≥ 0.25 ATR). Time stop 5 sessions.
  - Menu: revenue growth ≥ 20% {on, off} × compression 0.6 {0.6, 0.8} × RVOL {2, 1.5} = 8.
- **J. Macro event reaction.**
  - Setup:
    - the pre-release range = the 30 min before the release;
    - the first 15 min after it must sweep one side (high above / low below the range, then a close back inside);
    - bucket = |first 5m bar's move| / ATR(5m); the smallest third, judged on training events only, is skipped.
  - Triggers:
    - reversal: a 5m BOS against the spike;
    - continuation: a 5m close beyond the range edge on the spike side, then a retest that holds the edge (limit at the edge, 4 bars).
  - Time stop 120 min.
  - Menu: mode {reversal, continuation} × skip smallest {on, off} = 4, per event type.
- **K. No-news gap fade.**
  - Setup: a no-news day; gap ≥ 2.5% (stocks) / 0.75% (indices).
  - Trigger: the first 30 min sweep the pre-market extreme on the gap side (a 5m bar beyond it closes back inside), then a 5m close
    on the other side of VWAP.
  - Target = the prior close, stop beyond the extreme; flat at 15:55.
  - Menu: gap {default, 1.5x default} × no-news {on, off} = 4 per group.
- **L. Insider selling + failed breakout** (short).
  - Setup: ≥ m distinct S-code sellers public in the last 30 days.
  - Trigger: a 1h sweep of the 20-day high (high above, close below), then a 1h BOS down within 6 bars with the close below VWAP.
  - Stop above the sweep. Time stop 3 sessions.
  - Menu: m {3, 2} × insider filter {on, off} = 4.
- **M. Inventory reaction.**
  - Setup: as J on the EIA release (crude: USO; gas: UNG); bucket = |seasonal surprise z|, skip |z| < 0.5.
  - Menu: mode {reversal, continuation} × skip {on, off} = 4 per report.
- **N. Cross-index SMT.**
  - Setup: in the last 3 bars, one index made a new regular-session high (low) and the other didn't.
  - Trigger: a 15m BOS in the failing index's direction (short after a high-side SMT), traded on the failing index.
  - Stop beyond the session extreme. No trade within 30 min of FOMC / NFP / ISM. Flat at 15:55.
  - Menu: within {3, 5} bars × blackout {on, off} = 4 per pair.
- **O. Gold / silver vs dollar and real yields.**
  - Setup (long; short mirrored):
    - the DXY 5-day change < 0;
    - the DFII10 5-day change < 0 (switch);
    - no FOMC within 24 h.
  - Trigger: 1h SMT between the metal and inverted UUP (the metal at a 20-bar low while UUP isn't at a 20-bar high), then a sweep
    of the metal's 20-bar low and a BOS up.
  - Time stop 3 sessions.
  - Menu: yields {on, off} × DXY {on, off} × side {both, long only} = 8.
- **P. COT extreme + reversal.**
  - Setup: speculators' net position percentile (3 years, as of the last release) ≥ 100 − x (crowded long) or ≤ x.
  - Trigger: a daily sweep of the 20-day high (crowded long) / low, then a 4h BOS against the crowd within 6 bars.
  - Time stop 10 sessions.
  - Menu: x {10, 5, 20} = 3 per group.
- **Q. Mega-cap earnings → index.**
  - Setup: a top-10 company reported after the previous close with a surprise percentile ≥ 80 (bull) or ≤ 20 (bear).
  - Triggers (mode):
    - with: in QQQ's first 15-min range, a sweep of the pre-market extreme against the earnings direction, then a 5m BOS with it;
    - fade: a 15-min OR break against the earnings direction, traded that way.
  - Flat at 15:55.
  - Menu: mode {with, fade} × percentile {80/20, 70/30} = 4.
- **R. Breadth divergence.**
  - Setup: QQQ at a 20-day closing high while % of N100 above its 50-day is ≥ b points below its level at the previous 20-day high
    (mirror at lows).
  - Trigger: the next session(s), a 1h sweep of the high, then a 1h BOS down within 6 bars.
  - Time stop 3 sessions.
  - Menu: b {10, 5} × side {both, bearish only} = 4.
- **S. Seasonality + trigger.**
  - Setup: windows = 10 sessions from each month's first session. Eligible when ≥ 10 training years (futures daily, before the
    fold) have ≥ q% the same sign.
  - Trigger: inside the window, a daily sweep against the seasonal direction (of the previous 5-day low for a long), then a 4h BOS
    with it.
  - Time stop: the window's end or 10 sessions.
  - Menu: q {65, 60} × min years {10, 8} = 4.

## What this can't test
Each of these is stated with the results:
- guidance;
- estimate revisions;
- real-time news beyond 8-Ks;
- historical index weights;
- macro consensus;
- European indices intraday;
- CPI and central-bank releases other than the Fed;
- point-in-time float;
- same-day pre-market analyst actions.

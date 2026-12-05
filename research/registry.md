# Research registry (edge brief, 29 Nov 2026)

Written and committed **before any run**. Each strategy below is a plug-in in `research/strategies/eNN_*.py`
(`signals()`, `stops_targets()`, `exits()`), run by `python -m research.run_all` under `research/validation_v3.json`.

**IDs.** `E<n>` uses the brief's number `S<n>`, renamed because S19-S60 already exist in the strategy book
(`setups/book/`). So E19 is the brief's S19, and so on.

**Variant counting.** Every grid cell × market group counts as one trial for the Deflated Sharpe Ratio. So does every
filter test. Changing a grid after a run makes it a new entry with a new id (`E<n>b`), never an edit.

**Markets.**

| Group | Markets | Data | Standing in for |
|---|---|---|---|
| `indices` | QQQ, SPY, DIA, IWM | Alpaca SIP 15m/1h from 2016, Yahoo daily from 1993-2000 | US100, US500, US30, US2000 CFDs |
| `commod_etf` (intraday) | GLD, SLV, USO, UNG | Alpaca SIP 15m/1h from 2016 | gold, silver, oil, gas CFDs |
| `commod_fut` (daily) | GC=F, CL=F | Yahoo continuous, from 2000 | gold, oil CFDs; roll gaps |
| `fx` (daily) | EURUSD=X | from 2003 | EURUSD CFD; costs estimated |
| `stocks` | Nasdaq-100 today's liquid members, `NASDAQ100_LIQUID` (30) | daily | survivorship bias: biased upward |

**Everywhere.** These apply to every strategy unless its entry says otherwise:

- signals use completed bars only;
- intraday entries are market orders at the open of the bar after the next (retail delay);
- daily entries fill at the next open;
- stops pay 0.05 ATR of slippage;
- intraday trades are flat by the close of the 15:30 ET bar (15:45 ET), the user's time stop;
- multi-day trades have a hard maximum hold;
- every multi-day strategy also has a same-day variant.

## Tier 1

### E19 Noise-boundary momentum
Brief S19. Zarattini, Aziz & Barbon (2024). 15m, `indices` and `commod_etf`.

- **Band.** σ(t) is the mean over the last L sessions of |close at time-of-day t ÷ day open − 1|. Upper band = max(open, prev
  close) × (1 + σ); lower band = min(open, prev close) × (1 − σ).
- **Entry.** At each check bar from 10:00 ET: a close above the upper band and above VWAP goes long; a close below the lower band
  and below VWAP goes short.
- **Stop.** A trailing stop at the band or VWAP, whichever is nearer, checked at each check bar.
- **Exit.** Flat at 15:45 ET.
- **Grid** (8): L {14, 20} × checks every {30, 60} minutes × daily-trend filter {off, on}. The trend filter (E21's rule) allows longs
  only above the 200-day SMA and shorts only below it.
- **Hypothesis.** Breakouts of the noise band continue to the close often enough to pay costs.

### E20 Index dip-buy in an uptrend
Brief S20. Connors-style. 1d, `indices` and `commod_fut`.

- **Filter.** Long only, and only while the close is above SMA200.
- **Trigger** (one of):
  - RSI(2) < 10;
  - RSI(2) < 5;
  - 3 down closes in a row.
- **Entry.** The next open.
- **Stop.** {2.5, 3.5} × ATR(14).
- **Exit** (one of):
  - a close above SMA5, max 5 days;
  - a close above the previous day's high, max 5 days;
  - same-day (sell at that day's close).
- **Grid** (18): trigger 3 × stop 2 × exit 3.
- **Hypothesis.** Short-term oversold dips in an uptrend revert. Expected to have a high win rate.

### E21 Daily trend / time-series momentum
Brief S21. 1d, `indices`, `commod_fut` and `fx`. Each rule sets the direction: long when it holds, short when its mirror holds.
The rules are:

- close vs SMA200;
- close vs SMA100;
- 252-day return vs 0;
- 126-day return vs 0.

The idea is tested three ways:

- **E21a, ≤5-day trade** (8): on the first trading day of each week, enter at the open in the rule's direction with a 2 ATR stop
  and exit after 5 days. A same-day version (open→close every day in the rule's direction) is part of the same grid: rule 4 × hold
  {weekly 5-day, daily same-day}.
- **E21b, long hold** (4): enter at the open after the rule turns on, exit at the open after it turns off, with a 5 ATR stop. It
  must also clear the stricter long-hold bar (validation_v3 `long_hold_extra`).
- **E21c, filter**: the SMA200 rule as a direction filter on E19, E23, E26 and E27. These are counted in their grids.
- **Hypothesis.** Time-series momentum.

### E22 Weekly trend, daily pullback
Brief S22. 1d, `indices` and `commod_fut`.

- **Weekly trend** (completed weeks only): the week's close is above the 10-week SMA, and the 10-week SMA is above the 30-week SMA.
  The mirror of this is the downtrend.
- **Pullback trigger** (one of):
  - a close below EMA20;
  - 3 closes against the trend;
  - RSI(3) < 20 (or > 80 for shorts).
- **Entry.** The next open.
- **Stop.** 2 ATR.
- **Exit** (one of):
  - a 2R target, max 5 days;
  - a close beyond the 5-day extreme, max 5 days;
  - same-day.
- **Grid** (18): trigger 3 × exit 3 × direction {long only, both}.
- **Hypothesis.** Buying pullbacks inside a weekly trend pays.

### E23 Intraday momentum: first half hour → last half hour
Brief S23. Gao, Han, Li & Zhou (2018). 15m, `indices` and `commod_etf`.

- **Signal.** r1 = price at 10:00 ET ÷ previous close − 1.
- **Entry.** At the 15:30 ET open, in r1's direction. The entry time is scheduled, so there is no retail delay. Only trades with
  |r1| > k × σ, where σ is the standard deviation of r1 over the last 20 sessions.
- **Stop.** 3 × ATR(15m).
- **Grid** (12): k {0, 0.5, 1} × exit {close of the 15:30 bar (15:45, the user's time stop), close of the 15:45 bar (16:00)} ×
  daily-trend filter {off, on}.
- **Hypothesis.** The morning's direction carries into the last half hour.

### E24 Turn of the month
Brief S24. 1d, `indices`. Long only.

- **Entry** (one of): the open of the last trading day of the month, or the open of the second-last trading day.
- **Exit** (one of):
  - the close of trading day 3 of the new month;
  - the close of trading day 1;
  - same-day (the entry day's close).
- **Stop.** 3 ATR.
- **Grid** (6): entry 2 × exit 3.
- **Hypothesis.** The turn-of-month effect (Ariel 1987; Lakonishok & Smidt 1988).

### E25 Post-gap drift on high volume
Brief S25, the post-earnings-drift proxy. 1d, `stocks`.

- **Why a proxy.** There are no point-in-time earnings dates, so the event is a gap on high volume, cause unlabelled.
- **Event.** The open gaps by at least g from the previous close, the day's volume is at least 2 × its 20-day average, and the day
  closes in the gap's direction.
- **Entry.** The next open, in the gap's direction.
- **Stop.** 2 ATR.
- **Hold.** {2, 5, 10} days. The 10-day hold is a long hold and must clear the stricter bar.
- **Grid** (12): g {3%, 5%} × hold 3 × direction {both, long only}.
- **Costs.** Trading 212 stock CFD: 0.27% spread + 0.04% slippage + the nightly fee.
- **Hypothesis.** Price drifts after a big news gap.

## Tier 2

### E26 Day-type switch
Brief S26. 15m, `indices` and `commod_etf`.

- **Classifying the day at 10:30 ET.** It is a trend day if |close − open| ≥ θ × ATR(14, daily) and VWAP has moved in the same
  direction since 10:00. Otherwise it is a range day.
- **Trend days.** Enter in the move's direction. The stop is the far side of the opening range (9:30-10:30), at least 0.25 daily ATR
  away.
- **Range days.** After 10:30, when a 15m bar closes back inside the opening range after trading beyond it, fade toward the other
  side. The stop is the extreme + 0.1 ATR, and the target is the opposite side of the range.
- **Exit.** Flat at 15:45 ET.
- **Grid** (4): θ {0.25, 0.4} × daily-trend filter {off, on}.

### E27 Prior-day high/low stop-run reversal
Brief S27. 1h, regular session, `indices` and `commod_etf`.

- **Entry.** Short when a 1h bar trades above the prior day's high and closes back below it; long when one trades below the prior
  day's low and closes back above it.
- **Stop.** The bar's extreme + 0.1 ATR(1h).
- **Target.** {the opposite side of the prior day's range, 2R}.
- **Exit.** Flat at 15:45 ET.
- **Grid** (4): target 2 × daily-trend filter {off, on}. With the filter on, a trade must not be against the SMA200 direction.

### E28 NR7 breakout
Brief S28. 1d, `indices`, `commod_fut` and `fx`.

- **Setup.** The day's range is the narrowest of the last 7 days.
- **Entry.** The next day, buy-stop at its high and sell-stop at its low (OCO). A day that triggers both sides is counted as a loss.
- **Stop.** The other side of the NR7 day.
- **Exit** (one of): same-day close, or a 2R target with max 5 days.
- **Grid** (4): exit 2 × trend {either side, with SMA200 only}.

### E29 Volatility squeeze on 4h and daily
Brief S29.

- **Markets.** 4h bars, built from Alpaca 1h (`indices`, `commod_etf`). 1d bars (`indices`, `commod_fut`).
- **Squeeze.** Bollinger(20, 2) inside Keltner(20, 1.5) for 6 or more bars, then the first bar outside.
- **Direction.** Close vs SMA20.
- **Entry.** The next open.
- **Stop.** {2, 3} ATR.
- **Exit.**
  - 4h: flat at 15:45 ET.
  - 1d: a 3R target, max 5 days.
- **Grid** (4 per timeframe): stop 2 × SMA200 agreement {off, on}.

### E30 London Asian-range breakout (gold)
Brief S30. GC=F, Yahoo 1h, mid-2024 on only. EURUSD and GBPUSD have no intraday history in the store.

- **Range.** 00:00-07:00 London.
- **Entry.** After 08:00 London, OCO stop orders at the range high and low.
- **Stop.** The other side of the range, at most 1.5 × ATR(1h) away.
- **Time stop.** 14:30 London.
- **Grid** (3): target {1R, 2R, none (time stop)}.
- The history is too short to pass. Reported as a probe.

### E31 Gap fade by size
Brief S31. 15m, `indices`. Gap = (open ÷ previous close − 1), in daily-ATR units.

- **Small gaps** (|gap| < s × ATR): fade at the delayed open toward the previous close (the target). The stop is one gap-distance
  beyond the open, at least 0.1 ATR away.
- **Large gaps** (|gap| > 1 ATR): go with the gap, with the stop at the previous close.
- **Exit.** Flat at 15:45 ET.
- **Grid** (3): small fade s {0.3, 0.5}, plus the large-gap go-with.

### E32 Overnight hold vs day session
Brief S32. 1d, QQQ and SPY.

- **Variants** (2):
  - overnight: long at the close (bought just before 16:00 ET by hand), out at the next open, paying 1 night of financing;
  - day session: long open → close.
- **Stop.** A 3 ATR disaster stop.
- **Hypothesis.** The overnight drift beats the day session even after financing. Reported even if financing kills it.

### E33 Relative-strength leaders
Brief S33. 15m, `stocks` (30 liquid Nasdaq-100) with QQQ.

- **Strong days.** QQQ at 11:00 ET is above its open by at least 0.3 daily ATR. Rank stocks by return since the open minus QQQ's,
  with RVOL(time of day) ≥ 1.5. Take the top 3. Enter long when a 15m bar touches VWAP and closes above it. The stop is
  VWAP − 0.5 ATR(15m).
- **Weak days.** The mirror of this, shorting the bottom 3.
- **Exit.** Flat at 15:45 ET.
- **Grid** (2): {long only, both}.
- **Costs.** Stock CFD.

### E40 Insider cluster buys
Brief S40. 1d, `stocks` with filings: the Nasdaq-100 liquid list.

- **Event.** 3 or more distinct insiders make open-market purchases (Form 4 code P) within 30 days, counted by PUBLIC filing date.
  Entry is the next open after the 3rd filing's public date.
- **Hold.** {same-day, 5 days}.
- **Stop.** 2 ATR.
- **Grid** (2).

### E44 Opex pinning
Brief S44. 15m, `indices`, monthly options expiry Friday (3rd Friday).

- **Entry.** At 11:00 ET, if |price − open| > t × daily ATR, fade toward the open (the target).
- **Stop.** 0.5 daily ATR beyond the entry.
- **Exit.** Flat at 15:45 ET.
- **Grid** (2): t {0.3, 0.5}.

### E47 VIX term structure
Brief S47. A filter, not an entry. It allows longs only when VIX ÷ VIX3M < 1 (contango) and shorts only when it is ≥ 1, from
completed daily bars. It is applied to the walk-forward record of every strategy, counted as filter tests.

### E48 Month-end rebalancing
Brief S48. 1d, SPY and QQQ.

- **Signal.** At the close 4 trading days before month-end, d = SPY's month-to-date return − TLT's month-to-date return.
- **Entry.** If d > m, short from the open of the 3rd-last trading day; if d < −m, go long.
- **Exit.** The close of the last trading day.
- **Stop.** 2 ATR.
- **Grid** (2): m {0, 2%}.

### E49 Cross-asset lead (credit)
Brief S49. 15m, SPY and QQQ, with HYG.

- **Entry.** From 10:30 ET, when HYG closes above its prior-day high while SPY/QQQ has not, go long the index. The mirror applies
  below the prior-day low.
- **Stop.** 3 × ATR(15m).
- **Exit.** Flat at 15:45 ET.
- **Grid** (2): {HYG alone, HYG and TLT agreeing (TLT down for risk-on)}.

## Filter tests (each is a trial)
Each filter is applied to the walk-forward record of every Tier 1/2 strategy with 30 or more record trades. Its out-of-sample
change in win rate and avg R is reported. A filter that "adds edge" must itself clear the CI and DSR rules on the filtered record.

| Filter | What it requires |
|---|---|
| `trend200` | the side agrees with QQQ (indices) or the market's own SMA200 |
| `vix_term` | E47 |
| `vix_level` | longs only with VIX < 25 |
| `events` | no FOMC (2021 on) or NFP (first-Friday rule, labelled approximate) on the trade's days; ±1 day for daily strategies, ±30 min for intraday |
| `rvol` | intraday only: the signal bar's RVOL (time of day, 20 sessions) ≥ 1.5 |
| `insider90` | stocks only: net insider open-market buying in the previous 90 days, by public date |

Context only, untested: congress trades and government contracts. Their public dates are weeks late; they appear on cards as
background.

## Not testable today (reported as such, no trades)

| Strategy | Why |
|---|---|
| E37 News momentum, E38 Overreaction fade, E39 8-K reaction, E42 Earnings-gap catalyst | No timestamped historical news or filing archive is in the store. The EDGAR full-index has filing dates, not minute timestamps. A forward record starts when the news ingester runs. |
| E43 Gamma regime, E45 Unusual options activity | Needs historical options chains (open interest, greeks). Not free. |
| E50 COT extremes | CFTC history is free but not loaded today. TODO. |
| E51 Defended institutional levels | No pre-registered definition is precise enough today. TODO. |
| E46 Breadth | Today's members only (survivorship). TODO as a filter. |
| Section 5A: the 17 engine setups on 1h/4h with 2-3× ATR stops | The engine replay takes about 3 hours a run. The book's S6-S9 already walk-forward the 1h versions of ORB, VWAP pullback, failed breakout and StochRSI. TODO. |

## Tier 3 (built only from PROMISING or better parts, registered after Tier 1/2 results, before their own run)

| Strategy | Brief | What it is |
|---|---|---|
| E34 | S34 | Ensemble: 2 or more independent strategies agree on direction for the same market and day |
| E35 | S35 | Meta-labelled: L2 logistic on readings at the signal, strict walk-forward; win rate and expectancy reported at thresholds 0.5, 0.55, 0.6 |
| E36 | S36 | Event filter: the `events` filter on each PROMISING strategy |

## Amendment 1 (29 Nov 2026, after the Tier 1/2 run, before any of these is run)

Tier 1/2 results: PROMISING on development walk-forward = E20 indices, E22 indices, E48 spy_qqq, E24 indices, E21a indices.
Everything else FAILS. The parts below are built only from those.

### E34 Ensemble confluence
Brief S34. Taken from the walk-forward records of E20, E22, E24 (`indices`) and E48 (SPY/QQQ).

- **Rule.** Keep a record trade only when another of these strategies has a record trade on the same market, on the same side,
  with a signal date within 1 trading day.
- **Duplicates.** One trade per market and day: the earliest signal's trade, with its own R.
- **Variants.** 1, with no grid.

### E35 Meta-labelling
Brief S35. Applied to E20 indices and E22 indices.

- **Model.** L2 logistic regression (numpy, C = 1). It is trained on that strategy's record trades that EXITED before each test
  year (anchored, 10-day embargo), and predicts P(net R > 0) for the year's trades.
- **Readings at the signal** (previous completed bars only):
  - RSI(2);
  - (close − SMA200) / ATR;
  - ATR as % of price;
  - the 5-day return;
  - VIX;
  - VIX / VIX3M;
  - the day of the week.
- **Thresholds.** 0.5, 0.55 and 0.6: 3 variants per strategy.
- **Reported.** Win rate and expectancy at each threshold; calibration by probability band; the Brier score against the base-rate
  Brier.
- **Grades.** The A+/A/B/C mapping: probability ≥ 0.65 is A+, 0.6 is A, 0.55 is B, otherwise C.

### E36 Event filter
Brief S36. This is the `events` filter test already in every PROMISING cell's report. It is not a new trial.

### E40b Insider cluster buys on the frozen large-cap list
My addition 1 of 5. E40 found 9 events on 30 megacaps, too few to judge.

- **Rule.** The same as E40.
- **Markets.** `us_large_frozen` (346 S&P 500 + Nasdaq-100 stocks, frozen 22 Nov; `backtests/universe/us_large_frozen.csv`).
- **Variants.** 2 (same-day, 5 days).
- **Caveat.** These are today's members (survivorship).

### Still TODO (not run today)

| What | Why |
|---|---|
| E33 relative-strength leaders | Needs 30 stocks' 15m bars at once, about 1 GB in memory per worker. Stock CFD costs (0.31%) already sink every intraday stock test in the book. |
| Section 5A: the engine re-run | As before. |
| E37-E39, E42-E43, E45, E50, E51 | As before. |

## Amendment 2 (29 Nov 2026): the user's rulebook U1-U19, written before any U run

**Source.** `docs/strategy-rulebook.md`, the source of truth; rules are never edited (a change is U<n> v2). Building blocks:
`quantscreen/engine/smc` (Part B, exactly). Code: `research/rulebook/`. Results go to `research/results/<date>/MY_STRATEGIES.md`.

### Markets and data
- **US100 = QQQ, US500 = SPY, GOLD = GLD.** Alpaca SIP regular-session bars: 5m from 2020-01, 1m from 2016 (tests use 2020 on),
  15m and 1h from 2016. 4h bars are built from 1h.
- **Asia and London levels** come from Yahoo 1h futures (NQ=F, ES=F, GC=F), mid-2024 on, scaled to the proxy by that day's close
  ratio. Anything that needs them (U15, U16 invalidation, U19, and the session-source ablation) is a **short sample** (2024-07 on).
- **Not testable:** FX (EURUSD, GBPUSD; no intraday history in the store), so U6, U7 and U10 run on US500 / US100 only. Crypto
  isn't in scope.
- **Costs** are the Trading 212 CFD of each proxy (research/harness/costs.py), with the 0.05 ATR stop slippage and the 1.5x stress.
- **Fills.**
  - Market entries happen at the bar after the signal bar's close, plus a retail delay of 1 bar on 1m/5m and none on 15m or above
    (you watch the chart live).
  - Limits fill when traded through (at the open if it gaps).
  - Stop first. Gaps fill at the open.

### Common rules (Part C)
- **Stop:** beyond the sweep extreme by 0.1 ATR of the execution timeframe.
- **Targets:**
  - T1 = the nearest opposite liquidity, T2 = the next.
  - The liquidity set is PDH/PDL, PWH/PWL, the confirmed 1h and 4h swing highs/lows as of the session open, the NY AM high/low
    (for trades after 12:00), and the Asia/London highs/lows (2024-07 on).
  - Half off at T1, stop to breakeven from the next bar, the rest at T2.
  - Time stop: the close of the 15:40 5m bar (15:45 ET).
- **Minimum reward:** no trade unless T2 is at least 2R from the entry (Part A: at least 2R before costs).
- **Entry window:** new entries 09:30-15:30 ET.
- **News:** no entries 13:45-14:15 ET on FOMC days (2021 on). CPI, NFP and GDP print before the open; the market's own earnings
  don't apply to an index.
- **Risk:** Part A (0.5%, 2 trades a day, a 3rd only after two winners, -2R daily, -5R weekly) is applied in the portfolio account,
  not inside each strategy's own record.

### How each strategy is made mechanical (my reading where the notes leave a choice: flagged *)

**U1 to U4 (sweep and BOS family)**
- **U1.** The levels are the 1h/4h swings plus the session highs/lows (Asia/London from 2024-07, NY AM after 12:00).
  - The trade must be with the daily bias. That bias comes from the line chart of closes up to the previous day, and neutral means
    no trade.
  - The sweep comes first, then a BOS the other way on the execution timeframe, within 12 candles of the piercing candle.
  - Entry is at the BOS close.
- **U2.** U1's signal, then a limit at the OB's near edge [variant: OB mid].
  - Valid for 20 candles. Cancelled if T1 trades first.
- **U3.** U1's signal, then a limit at the near edge of the displacement's FVG [variant: CE].
  - That FVG is the latest same-side FVG born between the leg start and the BOS, and alive at the BOS.
  - Cancelled on a close through the far edge, or after 20 candles.
- **U4.** U3's FVG, else U2's OB, taken only if its near edge is in discount (below EQ of the leg start → leg extreme at the BOS)
  for longs, or in premium for shorts.

**U5 (multi-timeframe bias)**
- The 4h structure trend gives the bias. The 1h trend agreeing means 5m execution, else 15m.
- A sweep of a 1h/4h level, then a BOS on the execution timeframe.
- Then price returns to the move's OB, FVG, BB or EQ, and a pressure candle closes there.
- Then a BOS one timeframe lower within 12 lower bars (5m → 1m, 15m → 5m). Entry at that close.

**U6 (session range support/resistance)** *
- Uses 30m bars on US500. The level is the previous completed session's high or low: London for NY AM (2024-07 on), NY AM for NY PM.
- A 30m pressure candle that traded to within 0.1 ATR of the level and closed back inside, in the direction of the 4h and 1h trends.
- **Stop:** the level ± 0.25 ATR. **T1:** the range middle. **T2:** the opposite side.

**U7 (weekly/daily level sweep on 1h)**
- Uses 1h bars. The levels are PWH/PWL and PDH/PDL.
- A sweep, then a 1h BOS the other way within 12 bars, entered at the BOS close.
- **Target:** PDH for longs, PDL for shorts. Skipped if a 1h candle closed beyond the swept level in between.
- Run on US500 and US100.

**U8 (inverse FVG reversal)**
- Uses 5m bars and U1's levels.
- After a sweep, an opposite FVG is closed through (it becomes an IFVG) within 12 candles.
- **Entry:** a limit at the IFVG's near edge, valid for 20 candles, invalid on a close back through.

**U9 (NY PM session model)**
- **Window:** sweeps from 13:30, entries until 15:30.
- **Bias:** the 15m structure trend.
- **Levels:** the NY AM high/low, 1h swings and PDH/PDL.
- **Setup:** a 5m sweep, then a 5m BOS, then a return to the move's FVG, OB or EQ.
- **Trigger:** a 1m BOS after that touch [variant: entry at the 5m touch].
- **Targets:** T1 is the nearest opposite liquidity, T2 the opposite NY AM extreme.

**U10 (SMT divergence)** *
- A BOS on one market while, over its last two confirmed swing lows (highs), it made a higher low (lower high) and the other market
  made a lower low (higher high). That is a bullish (bearish) SMT, and the trade goes on the lagging market: the one that did NOT make
  the new extreme [variant: trade the one that did].
- **Stop:** beyond its last swing.
- **Targets:** U1's.
- It is also tested as a filter on U1-U4 and U19.

**U11 (BPR return)**
- After a BPR is born, enter on the first pressure candle in its side that trades into it, at the next open.
- **Stop:** the far edge ± 0.1 ATR.

**U12 (Fib golden zone + FVG)**
- The Fib is the BOS leg, from the leg start (the last higher low) to the running extreme up to the first touch of the 0.618-0.79 zone.
- Needs an alive same-side FVG overlapping the zone.
- **Entry:** the first pressure candle in the zone.
- **Stop:** beyond the leg start.
- **Targets:** T1 is the leg extreme, T2 the next liquidity.

**U13 (breaker continuation)**
- The first return to a BB, with a pressure candle on its side.
- **Stop:** beyond the BB ± 0.1 ATR.

**U14 (liquidity run)**
- A run candle (body at least 1.5 ATR) closes beyond the last confirmed swing and leaves an FVG.
- **Entry:** a limit at the FVG's near edge [variant: CE], valid for 20 candles.
- **Stop:** beyond the FVG's far edge [variant: the start of the run].
- **Targets:** T1 at 2R, T2 at the next liquidity beyond (all out at 2R if there is none).

**U15 (Power of 3)** *
- Accumulation is 6 or more 5m candles inside 1 ATR, ending between 09:30 and 11:30 ET.
- Manipulation is a sweep of one edge within 24 candles. Entry is a BOS back the other way at its close.
- **Stop:** beyond the sweep.
- **Targets:** T1 is the opposite edge of the range, T2 is one range-height beyond it.
- Profile filter variant: trade only on profile (a) or (b) days, judged from the previous NY session.

**U16 (HTF draw → LTF reversal → continuation)**
- **Draws:** 1h/4h levels and sessions.
- **Reversal:** after a level trades through, a 5m BOS or IFVG the other way within 12 candles.
- **Entry:** a limit at the leg's FVG near edge, else at its EQ.
- **Target:** the nearest opposite draw (all out).
- **No entry** with price beyond the Asia extreme on the trade's wrong side (2024-07 on).

**U17 (opening range breakout)**
- **Range:** the 09:30-09:45 15m candle.
- **Trigger:** the first 5m close outside it, from 09:45. Entry at the next open plus delay.
- **Stop:** the opposite side [variant: the midpoint].
- **Target:** 2R [variant: the nearest liquidity].
- One trade a day.

**U18 (AMD + RSI + SMT)**
- U15's accumulation and manipulation, plus all of these:
  - RSI(14) divergence at the sweep extreme against the previous swing;
  - a BOS;
  - SMT on the other index.
- After a candle closes beyond the move's FVG, place a limit at the FVG's CE.
- **Stop:** beyond the FVG's far edge plus 0.1 ATR. **Target:** 2R.
- Run on 5m.

**U19 (Asia/London sweep)**
- An Asia or London extreme is swept between 09:30 and 15:00 ET (2024-07 on). A 5m BOS or IFVG the other way follows within
  12 candles. Then price returns to the 5m FVG (near edge), else the EQ.
- **Entry:** a 1m BOS or IFVG after that touch [variant: a 5m limit at the zone].
- **Stop:** beyond the sweep.
- **Targets:** T1 and T2 are the opposite Asia/London extremes, nearest first.
- Run on QQQ, SPY and GLD.

### Variants (each is a counted trial)

**Base.** Each U as written, on 5m. U1-U4 and U8 also run on 1m, and U5, U9 and U19 use their stated lower timeframe.

**Exits** (Part D), on every U:
- T1-half-then-breakeven, the user's own exit;
- fixed 2R;
- fixed 3R;
- a 2× ATR trailing stop with no target;
- everything out at the opposite liquidity (T1).

**Stops:** the rulebook's, versus 1×, 2× and 3× ATR from the entry (on every U).

**Ablation** of the core sweep → BOS model (U1's signal, 5m, T1-half-then-breakeven):
- **Entry:** BOS close, OB near edge, OB mid, FVG near edge, FVG CE, or EQ.
- **Filters,** each switched on and off one at a time:
  - discount/premium;
  - daily bias;
  - 4h/1h bias agreeing;
  - SMT;
  - the two entry windows (09:50-10:10 and 13:50-14:10 ET);
  - a pressure candle at the entry;
  - news avoidance.
- **Sweep source,** one at a time: sessions, PDH/PDL, 1h/4h swings, equal highs/lows (two confirmed 5m swings within 0.1 ATR).

### Judging
- **The leaderboard** shows each U as written: one pre-specified rule, so nothing is fitted, over the whole sample. Its statistics
  are the validation_v3 ones, and the Deflated Sharpe counts every variant in this amendment.
- **Phase 3** walk-forwards the exit × stop × timeframe menu for PROMISING Us (folds as in validation_v3), plus any hybrids H1-H6
  registered after Phase 2 and before they are run.

## Amendment 3 (29 Nov 2026): rulebook Phase 3, written after the Phase 2 results and before any of these runs

Phase 2: nothing passes. Only U17 is PROMISING (+0.006R, 3,446 trades). In the whole-sample menus, a fixed 2R exit beat T1-half +
breakeven on 14 of 14 strategies, and a 3× ATR stop beat the sweep-wick stop on 15 of 16. No building block added edge in the
ablation.

- **U17 v2 walk-forward menu** (16 variants): exit {2R, 3R, 2× ATR trail, T1-half + BE} × stop {opposite side, midpoint, 2× ATR,
  3× ATR}. QQQ + SPY pooled. Half-year folds, anchored, 5-day embargo. Picked by the best training lower bound (validation_v3).
- **H1 = U17 + SMT confirmation:** a breakout counts only if the other index (US500 for US100 and back) has also closed outside its
  own opening range in the same direction, by the same 5m bar. A breakout the other index doesn't confirm is a divergence: no trade.
  Grid: stop {opposite side, 3× ATR} × exit {2R}.
- **H2 = U19 + entry windows only + daily bias.** Grid: stop {rule, 3× ATR} × exit {2R}. Short sample (2024-07 on).
- **H3 = U10 on 15m:** SMT on 15m swings, a BOS on the lagging market, then a limit at the near edge of the 15m FVG the BOS move
  left, valid for 20 bars. Grid: stop {rule, 3× ATR} × exit {2R}.
- **H4 = U12 with the trend:** the daily bias and the 4h/1h bias must agree with the side (golden-zone entries are already in
  discount). Grid: stop {rule, 3× ATR} × exit {2R}.

All of these count as trials, on top of the 346 Phase 2 runs. Status rules: the user's PASS / PROMISING / FAIL, on the walk-forward
record.

## Amendment 4 (29 Nov 2026): more backtest trades for every rulebook strategy, written before these runs

**User's request:** more than 30 backtest trades for each strategy. Nothing is re-picked: each U runs **as written** (the Phase 2
`as_written` rules), and H1-H4 run with their registered first variant (2R exit, the rule's own stop). One look at each dataset.

**New data**, unseen by every U and H:
- QQQ (US100) and SPY (US500), 2016-01-01 to 2019-12-31, from Alpaca SIP 5m and 1m;
- DIA (US30) and IWM (US2000), 2016-01-01 to 2026-11-20. Their Asia/London levels for U19 / H2 / U16 come from Yahoo 1h YM=F / RTY=F,
  which starts in 2024 (short sample).

**Markets per strategy:**
- **U6, U7:** US500 only in the rulebook, so only the SPY years are new.
- **U10, U18, H1:** need the US100/US500 pair, so QQQ/SPY 2016-2019 only.
- **Everything else:** all four markets.

**Output:** a strategy still under 30 trades after this gets the reason it fires so rarely, measured from the pipeline (how many
setups pass each rule). The rules are not loosened. A looser rule would be a new version (U<n> v2), which is the user's call.

## Amendment 5 (30 Nov 2026): six new ideas (user's request: find other profitable strategies), written before any run

These are new IDs N1-N6, in plug-ins `research/strategies/e6*_*.py`. They are judged under validation_v3: walk-forward on development data,
with every registered trial counted. Each cell's frozen current pick then gets ONE look on unseen data (`research/replicate_new.json`,
written before that run): US indices 1962-1992 and the 15 international indices.

- **N1 IBS mean reversion** (1d; `indices`, `commod_fut`).
  - IBS = (close − low) / (high − low).
  - Long when IBS < t and the close is above SMA200. Entry at the next open.
  - Stop: 2.5 ATR.
  - Exit: the next open after a close with IBS > 0.75, max 5 days; or the next day's close.
  - Grid (4): t {0.15, 0.25} × exit {ibs_high, next_close}.
- **N2 Double seven** (1d; `indices`, `commod_fut`).
  - Long when the close is the lowest close of the last 7 days and above SMA200. Entry at the next open.
  - Exit: the next open after a close that is the highest of the last 7 days, max 5 days.
  - Grid (2): stop {2.5, 3.5} ATR.
- **N3 Turnaround Tuesday** (1d; `indices`).
  - Signal: Monday closes below Friday's close (variant: by at least 1%).
  - Entry (one of): Monday's close (a manual order at the 16:00 ET close; CFDs trade on), or Tuesday's open.
  - Exit: Tuesday's close.
  - Stop: 3 ATR (a disaster stop).
  - Grid (4): trigger {down, down_1pct} × entry {mon_close, tue_open}.
- **N4 Halloween** (1d; `indices`).
  - Long from the open of the first trading day of November to the close of the last trading day of April.
  - Stop: 5 ATR.
  - Grid (2): {always, only when the close is above SMA200 on the entry day}.
  - It is a long hold, so it faces the stricter long-hold bar. It is also reported as shares (no financing).
- **N5 VIX spike dip** (1d; `indices`).
  - Signal: the VIX close is above 1.25 × its 20-day mean (both up to the signal close), and the index closes above SMA200.
  - Entry at the next open. Stop: 3 ATR.
  - Exit (one of): after 3 days, or after 5 days.
  - Grid (2).
- **N6 VWAP extreme fade** (15m; `indices`).
  - Applies after 10:30 ET, while the day's range so far is under 1 × daily ATR (a quiet day).
  - Signal: a 15m close more than k × (the session's standard deviation of close − VWAP) from VWAP.
  - Trade: fade it. The target is VWAP; the stop is 1 × ATR(15m) beyond the signal close.
  - Exit: flat at 15:45 ET. Retail fill delay applies.
  - Grid (2): k {2, 2.5}.

## Amendment 6 (30 Nov 2026): second batch of strong ideas, written before any run

The goal (user's): a ranked list of the strategies that make money, and how they do combined. Each rule is fixed here; nothing is tuned.
Every one is judged on whole-history data with Trading 212 costs. Where it has unseen data, it also gets one look on it.

- **B1 Pre-holiday** (US index proxies, 1d).
  - NYSE holidays are read from the data: weekdays missing between consecutive SPY sessions.
  - Variants (2): long the open → close of the last trading day before a holiday; or long from the open of the second-last.
  - Stop: 3 ATR.
  - Unseen data: US indices 1962-1992 (holidays read from ^GSPC's own gaps).
- **B2 Options-expiry week** (US index proxies, 1d).
  - Long from the open of the first trading day of the week containing the third Friday, to that Friday's close.
  - Variants (2): {always, only above SMA200}.
  - Stop: 3 ATR.
  - Unseen data: US 1962-1992 is not usable (monthly index options started 1983, so 1983-1992 only), and the 15 international
    indices (most index options also expire on the third Friday).
- **B3 Index momentum rotation** (8 index CFDs: ^GSPC ^NDX ^DJI ^RUT ^GDAXI ^FTSE ^N225 ^STOXX50E, monthly).
  - At each month-end, hold the top k by 252-day return among those also above their 210-day average.
  - Enter at the next open, exit at the next open after a month-end where the index drops out.
  - Stop: 5 ATR. Variants (2): k {2, 3}.
  - It's a long hold, so it faces the stricter bar. Judged on its whole history: the rule is fixed and nothing is picked.
- **B4 Monthly trend on commodities.**
  - A replication of the TREND rule, unchanged, on markets it has never seen: the book's commodity futures (gold, silver, copper,
    platinum, oil, Brent, gas, corn, wheat, soy and others).
  - One look. Long only.

## Amendment 7 (30 Nov 2026): batch 3 (user's request: more strategies known to work), written before any run

Fixed rules, no grid unless stated. All are after Trading 212 costs and overnight financing. Where unseen data exists, it gets ONE look
(US indices 1962-1992, the 15 international indices).

- **C1 "Oops" reversal** (daily, index CFDs).
  - Condition: the index is above its SMA200, and today opens below yesterday's low.
  - Entry: a buy-stop at yesterday's low, filled that same day if the high reaches it.
  - Exit: that day's close. Stop: today's low so far is unknowable, so a 1 ATR disaster stop below the entry.
  - Development data: US proxies 1993-2026. Unseen: US 1962-1992 and international.
- **C2 52-week-high momentum** (daily, index CFDs).
  - Hold while the close is within 3% of its 252-day high.
  - Enter at the next open after it qualifies; exit at the next open after a close more than 3% below the high.
  - Stop: 5 ATR. A long hold.
  - Development data: US proxies. Unseen: US 1962-1992 and international.
- **C3 Sector rotation** (Invest shares, monthly).
  - The 9 original SPDR sector ETFs (XLB XLE XLF XLI XLK XLP XLU XLV XLY), 1999-2026.
  - At each month-end, hold the 3 with the best 126-day return. Enter at the next open, exit at the next open after one drops out.
  - Stop: 5 ATR. Costs: the STOCK row as an estimate for Invest (spread + FX fee).
  - Whole-history test only: there is no unseen set.
- **C4 Index pair reversion** (daily).
  - Pairs: US500 vs US30 (^GSPC / ^DJI, 1992 on), DE40 vs EU50 (^GDAXI / ^STOXX50E), UK100 vs EU50 (^FTSE / ^STOXX50E).
  - z = the 60-day z-score of log(A / B). When |z| > 2: long the laggard and short the leader, equal value, each leg its own CFD trade.
  - Exit at the next open after |z| < 0.5, or after 10 days. Stop: 3 ATR on each leg.
  - US pair: development. The European pairs: unseen.
- **C5 FX trend** (monthly).
  - 7 majors: EURUSD GBPUSD USDJPY AUDUSD USDCAD USDCHF NZDUSD, 2003-2026.
  - At each month-end: long if the close is above its 210-day average and above its level 252 days earlier, short if below both,
    otherwise flat. Enter at the next open, exit at the next open after a month-end where the condition changes.
  - Stop: 5 ATR. Costs: an estimated 0.02% round trip, plus 2.5%/yr financing (estimate).
  - Whole-history test: the rule was never run on FX.

## Amendment 8 (5 Dec 2026): batch 4, pre-holiday on the international indices (user's request: short-term daily strategies tested until significant), written before any run

The short-term trial (`research/forward_short.json`) runs B1 pre-holiday on the 4 US indices only, because B1 reads NYSE holidays. This
asks whether the same frozen rule works on each international index with its OWN exchange holidays; if so it can trade on 19 markets.

- **D1 Pre-holiday, own calendar** (daily; the 15 international indices of `research.replicate.INTL`, cash indices priced as CFDs).
  - The rule is B1's frozen variant "2d", unchanged: long from the open of the second-last trading day before a holiday to the close of
    the last one; 3 ATR stop (`research.batch2.pre_holiday`).
  - Holidays: weekdays missing from that market's own Yahoo history (exchange calendars are published in advance). A calendar year with
    more than 25 missing weekdays is a data gap, not holidays, and is skipped for that market (only ^HSI 1988 today).
  - Whole history of each market, ONE look (B1 never saw these markets). Trading 212 costs and financing, 1.5x cost stress,
    day-clustered 95% interval, share of markets positive, by era (pre-2010 vs 2010 on).
  - Verdict as `research.replicate.verdict`: replicates = average > 0, day-clustered lower bound > 0 and over half the markets positive.
  - If, and only if, it replicates: it joins the short-term trial as `research/forward_short_d1.json` (cell D1 on the 15 markets, start =
    the next weekday after the result, written before any of its forward data). Otherwise it is logged and never re-run or re-tuned.

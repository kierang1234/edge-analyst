# Backtest lab, batch 1: price-only strategies (pre-registered 5 Dec 2026, before any run)

This comes from the user's 112-strategy brief and `docs/BACKTEST_LAB_PLAN.md`. Batch 1 holds the new strategies that run on bars
already in `data/bars.db`. Already-tested ones are carried over from their results files and are not re-run (user's call).

Every rule, grid, split and pass criterion below is fixed before any of these strategies is run. The rules are never edited
after a run: a changed idea gets a new id.

## Data, markets, split
- **Intraday** (`intra8`): QQQ SPY DIA IWM GLD SLV USO UNG, Alpaca SIP regular-session bars (15m and 1h from 2016; 5m from
  2016 for the US index ETFs). They are proxies for US Tech 100, US500, US30, US2000, gold, silver, oil and natural gas, priced
  with Trading 212's published CFD spreads plus financing (`research/harness/costs.py`, the same model the earlier research used).
  Dukascopy's tick feed refused automated requests (HTTP 503, 5 Dec 2026), so it isn't used.
- **Daily** (`daily6`): ^NDX ^GSPC ^GDAXI GC=F CL=F QQQ, Yahoo daily bars, priced as their CFDs.
- **Stocks** (`stocks`): `NASDAQ100_LIQUID` (today's members: survivorship-biased, so treat results as optimistic). Priced twice:
  as Trading 212 stock CFDs (0.27% spread plus the nightly fee) and as Invest shares (spread only). The status uses the CFD price,
  because the user mostly trades CFDs.
- **Split**: intraday in-sample 2016-01-01 to 2022-12-31, out-of-sample 2023-01-01 to 2026-11-30. Daily in-sample to
  2016-12-31, out-of-sample 2017-01-01 to 2026-11-30 (daily history starts 1985-2000, depending on the market).
- **Fills**: the signal comes from a completed bar, and entry is the next bar's open (or a stop order resting from the next bar).
  Stop first. A gap through the stop fills at the open. Stop exits pay 0.05 ATR extra slippage. Intraday trades are flat by the
  close of the 15:30 ET 15m bar (15:45), unless a strategy says otherwise. A retail delay of one more bar is reported alongside,
  but not judged.

## Pass criteria (fixed; `research/lab/criteria.json`)
For each strategy x market group, the variant with the best in-sample average net R (30+ in-sample trades) is judged on
out-of-sample data. VALIDATED needs all ten checks:
1. 100+ out-of-sample trades.
2. Out-of-sample average of +0.10R or more after costs.
3. The day-blocked bootstrap 95% lower bound (10,000 resamples) above 0.
4. It survives Benjamini-Hochberg FDR at 5% over every variant in this batch. p comes from random entries (same market, side,
   stop distance in ATR, holding length and cost; 1,000 runs, then the normal tail of those runs, because 1,000 runs alone can't
   go below 0.001). Holm-Bonferroni is reported beside it.
5. Deflated Sharpe ratio (monthly R) above 0.95, with every variant in this batch counted as a trial.
6. Out-of-sample profit factor of 1.2 or more.
7. The anchored walk-forward (re-pick each year from earlier trades only, trade the next year) has a stitched average above 0.
8. Neighbours: of the variants one grid step away on a single parameter, 70% or more have positive out-of-sample averages.
9. Positive in 60% or more of calendar years over the full sample, and still positive with the best year removed.
10. Still positive out-of-sample with costs doubled.

Status: VALIDATED (all ten), PROMISING (1-3 pass, a later one fails), INSUFFICIENT SAMPLE (check 1 fails), REJECTED (otherwise).
Results are shown with the reason for each failure.

## Strategies (catalogue number in brackets)
Abbreviations: ATR = ATR(14) of that timeframe; dATR = the previous completed day's daily ATR; EOD = close of the 15:30 ET bar.

### Intraday, 15m, intra8 unless stated
- **L06 Initial Balance breakout [6].** IB = the 09:30-10:30 range (first four 15m bars). Go long after the first 15m close above
  the IB high (or short below the IB low) before 15:00; one trade a day. Stop at the IB midpoint. Filter: IB width under
  w x its 10-day average, w in {0.5, 0.75, none}. Exits {1R, 2R, EOD}. 9 variants.
- **L07 Opening-drive pullback [7].** The 09:30 bar moves open to close by d x dATR or more, d in {0.3, 0.5}. Then take the first
  bar before 12:00 whose low (high) touches the 15m EMA9 and that closes beyond the EMA9 in the drive's direction. Stop beyond that
  bar's extreme. Exits {1.5R, 2R, EOD}. 6 variants.
- **L09 Power hour [9].** At the 14:45 bar's close, the move since the open is m x dATR or more, m in {0.5, 1.0}, and the close is
  within 20% of the day's range from the day's extreme in that direction. Trade that direction until EOD. Stop s x ATR, s in {1, 2}.
  4 variants.
- **L98 Leveraged-ETF close flow [98].** US index ETFs only. At the 14:45 bar's close, the return since the open is t or more in
  absolute size, t in {0.75%, 1.0%}. Trade that direction until EOD. Stop s x ATR, s in {1, 2}. 4 variants.
- **L32 Pre-FOMC drift [32].** US index ETFs only. Scheduled FOMC decisions (federalreserve.gov; `research/lab/fomc_dates.csv`).
  Buy at the 14:00 bar's open on the session before the decision day and sell at the close of the 13:30 bar (13:45) on decision
  day. This holds one night. Stop s x dATR, s in {1, 2}. 2 variants.
- **L58 EIA inventory momentum [58].** USO only. Wednesdays (holiday-shifted weeks are not handled: noted as a limitation). Trade the
  direction of the 10:30 bar from the 10:45 open. Stop at that bar's opposite end. Exits {1R, 2R, close of the 11:45 bar}.
  3 variants.
- **L109 First-15-minute reversal after a big gap [109].** The open gaps g x dATR or more, g in {0.5, 1.0}, and the 09:30 bar closes
  against the gap. Enter at the next open in the reversal direction. Stop beyond the 09:30 bar's extreme. Exits {previous close
  (gap fill), 2R, close of the 10:45 bar}. 6 variants.
- **L47 EMA 9/21 cross + VWAP [47] (sanity benchmark).** EMA9 crosses EMA21 with the close on the same side of VWAP. Stop 1 ATR.
  Exits {2R, opposite cross, EOD}. 3 variants.
- **L46m Supertrend 15m [46].** Supertrend(10, m), m in {2, 3}, flips in the direction of the previous day's close vs the daily
  EMA50. Stop at the Supertrend line. Exits {opposite flip, 2R}, all at EOD. 4 variants.
- **L49m Engulfing at a key level [49].** Levels: previous day high/low and previous week high/low. A bullish (bearish) engulfing bar
  whose range contains a level. Stop beyond the engulfing bar. Exits {1R, 2R, EOD}. 3 variants.
- **L50m Pin bar at a key level [50].** Same levels. The rejecting wick is w x the body or more, w in {2, 3}, and the wick's range
  contains the level. Stop beyond the wick. Exits {1R, 2R, EOD}. 6 variants.
- **L64 Value-area 80% rule [64a].** Previous session's volume profile from its 15m bars (typical price, 70% value area). The open is
  outside the value area, then k consecutive 15m closes back inside it, k in {2, 4}. Target the opposite edge of the value area.
  Stop {beyond the day's extreme outside value, 1 ATR}. 4 variants.
- **L65 Anchored VWAP retest [65].** Anchor at the last confirmed daily swing low (high), a 3-day fractal, while the previous day's
  close is above (below) its daily SMA50. A 15m bar touches the anchored VWAP and closes beyond it in trend direction. Stop 1 ATR
  beyond the AVWAP. Exits {2R, EOD}. 2 variants.

### Intraday, 5m, US index ETFs (QQQ SPY DIA IWM)
- **L110 Liquidity-provider fade [110].** The 5m return z-score, against the previous 20 sessions' returns at the same time of
  day, is z or more, z in {3, 4}. The bar's RVOL is under 1.5. Between 09:45 and 15:30, fade it at the next open. Stop 1 x the bar's
  range beyond its extreme. Exit at the close after {3, 6} bars. 4 variants. There is no news filter, because no news history is
  loaded in batch 1.

### Hourly, 1h, intra8 (can hold overnight)
- **L27 Donchian 1h with the daily trend [27].** Close above the prior n-bar high (below the low), n in {20, 40}, in the direction of
  the previous day's close vs the daily EMA20. Stop 2 ATR. Exits {close beyond the opposite 10-bar channel, 2R, 3R}, max 35 bars
  (about 5 days). 6 variants.
- **L28h Inside-bar breakout 1h [28].** The mother bar's range is 1 ATR or more and the next bar is inside it. Buy-stop above the
  mother high and sell-stop below the low, valid 3 bars. Stop at the mother's other side. Exits {1R, 2R, 5 bars}. 3 variants.
- **L46h Supertrend 1h [46].** As L46m on 1h. Exits {opposite flip, 2R}, max 35 bars. 4 variants.
- **L48 MACD zero cross 1h [48].** MACD(12,26,9) crosses zero with the close on the same side of the 1h EMA200. Stop 2 ATR. Exits
  {2R, 3R, MACD back across zero}, max 35 bars. 3 variants.
- **L49h / L50h.** As L49m / L50m on 1h, max 7 bars (one session). 3 and 6 variants.
- **L66h Volume climax reversal 1h [66].** Volume is v x the same-hour average of the last 20 sessions or more, v in {3, 4}. The
  range is 2 ATR or more, and the close is in the opposite third of the bar. Reverse at the next open. Stop beyond the bar's
  extreme. Exits {2R, 21 bars}. 4 variants.
- **L67h OBV divergence 1h [67].** The close is the lowest (highest) of 20 bars while OBV is above (below) its value at the previous
  20-bar low (high) within the last 20 bars. Stop 1.5 ATR. Exits {2R, 35 bars}. 2 variants.

### Daily, daily6 unless stated (entries at the next open; 'buy the close' needs intraday prices and isn't in batch 1)
- **L10 RSI(2) [10].** Close above the SMA200 and RSI(2) under t, t in {5, 10}. Sides {long only, both (short: below the SMA200
  and RSI(2) over 100 - t)}. Exit at the next open after a close beyond the SMA5, or after 5 days. Stop {1.5, 2} ATR. 8 variants.
- **L11 Cumulative RSI(2) [11].** The sum of the last 2 RSI(2) values is under t, t in {35, 45}, and the close is above the
  SMA200. Exit at the next open after RSI(2) closes over 65, or after 5 days. Stop {1.5, 2} ATR. 4 variants.
- **L15 Bollinger %b [15].** %b(20, 2) under 0 and the close above the SMA200. Exit at the next open after a close above the
  middle band, or after 5 days. Stop {1.5, 2} ATR. 2 variants.
- **L21 Williams %R(2) [21].** %R(2) under t, t in {-90, -95}, and the close above the SMA200. Exit at the next open after %R
  closes over -30, or after 5 days. Stop {1.5, 2} ATR. 4 variants.
- **L26 Williams volatility breakout [26].** A buy-stop at the open + k x the previous day's range, k in {0.4, 0.6, 0.8}. Sides
  {long, both (sell-stop at the open - k x the range)}. The stop is the day's open: a day that also trades back through the open
  is counted as a full loss (worst case). Exits {that day's close, the next open}. 12 variants.
- **L28d Inside-bar breakout, daily [28].** As L28h on daily bars, valid 3 days, max 5 days. 3 variants.
- **L66d Volume climax, daily [66].** As L66h with the 20-day volume average. Exits {2R, 3 days}. Markets: QQQ SPY DIA IWM GLD SLV
  USO UNG (daily6 cash indices have no volume). 4 variants.
- **L67d OBV divergence, daily [67].** As L67h. Exits {2R, 5 days}. Markets as L66d. 2 variants.
- **L96 CTA trigger flips [96].** Score = the mean of sign(return over 20, 60, 120 and 250 days). Trade the direction of a sign
  change of the score (from <= 0 to > 0, or from >= 0 to < 0). Hold {1, 3} days. Stop 2 ATR. 2 variants.
- **L97 Vol-control deleveraging [97].** 20-day realised vol / 60-day realised vol crosses above x, x in {1.3, 1.5}: short, hold
  {1, 5} days. Plus the reversal: after such a spike, when the ratio crosses back below 1.0, go long for 5 days. Stop 2 ATR.
  5 variants.
- **L100 Quarter-end and turn-of-quarter [100].** Long from the open of the 3rd-last trading day of a quarter to the quarter's last
  close, or long from the first open to the 3rd close of the next quarter. Stop 2 ATR. 2 variants.
- **L60 Crude RSI(2) [60].** USO and CL=F. RSI(2) under 10 and the close above the SMA100. Exit at the next open after a close
  above the SMA5, or after 5 days. Stop {1.5, 2} ATR. 2 variants.
- **L106 Commodity seasonality day trades [106].** Long from the open to the close on every day inside a fixed window, fixed now:
  crude (USO, CL=F) 15 Feb-30 Apr; natural gas (UNG) 1 Sep-30 Nov; gold (GLD, GC=F) January. Stop 1 ATR. 1 variant per window
  (3 cells).
- **L107 Gold vs the dollar and real yields [107].** Rolling 120-day regression of GLD's daily return on the returns of DX-Y.NYB
  and TIP. The 20-day sum of residuals is z or more standard deviations from 0, z in {2, 2.5}, and the latest residual is
  opposite in sign: trade toward the model. Exit at the next open after the 20-day residual sum crosses 0, or after 5 days.
  Stop 2 ATR. 2 variants.
- **L108 Index dispersion [108].** z = the 1-year z-score of (SPY 5-day return - RSP 5-day return). When z >= 2, short SPY; when
  z <= -2, long SPY. Hold {1, 3} days. Also on QQQ with the same signal. Stop 2 ATR. 2 variants per market (one cell, SPY + QQQ).

### Daily, stocks (survivorship-biased)
- **L23 One-week losers [23].** On each Friday close, take the n worst 5-day returns among stocks above their SMA200, n in {3, 5}.
  Buy at Monday's open and exit at Friday's close. Stop 2 ATR. 2 variants.
- **L57 Sector-leader pullback [57].** The 5 stocks with the highest 5-day return relative to QQQ, at the first down close after
  that. Buy at the next open and hold up to 3 days. Stop 2 ATR. Exits {3 days, 2R}. 2 variants.

## Not in batch 1, and why
- **Data still to load** (stage 2): #2, #53-#57 news/earnings, #61-#63 tape, #68, #69-#77, #78-#82, #89 breadth, #90 lead-lag,
  #101 buyback blackout.
- **Options** (#91-#94): collector only.
- **#35 day-of-week map**: descriptive, not a trade.
- **#85, #86, #87, #88, #111, #112**: applied only to strategies that come out PROMISING or better (stage 3).
- **#104 fair value**: no premarket futures history.
- **#64b and #64c** (POC magnet, low-volume nodes): the 80% rule goes first.
- **Anything already tested** is carried over from `docs/BACKTEST_LAB_PLAN.md`.

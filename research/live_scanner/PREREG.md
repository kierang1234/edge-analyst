# Live scanner backtest: rules written before any run (24 Dec 2026)

Patterns: `config/scanner.yaml` version 2, `quantscreen/scanner/patterns.py`. Machine-readable numbers: `prereg.json`. Nothing here changes after a result
is seen; a change is a new id with its own registration.

## Data
QQQ, GLD, USO (US Tech 100, gold, crude oil), regular New York session, full US tape (Alpaca SIP). Patterns on closed 15m and 1h candles; entries and exits
minute by minute on 1m candles. SMT partners SPY, SLV, BNO. **Tuning: signals 2016-01-04 to 2023-12-31. One test: 2024-01-01 to the last full session
stored when it runs** (about 23 Dec 2026). The test is "partly seen": earlier studies here used those years for similar rules.
Asia and London levels are left out: these funds have no night candles.

## Three strategies, each on 15m and 1h
1. **sweep**: a liquidity sweep, then a BOS the same way as the sweep (up after a swept low) 0 to 12 candles later.
2. **smt**: an SMT divergence, then a BOS its way 0 to 12 candles after it is known.
3. **power_of_3**: as defined; the BOS is its last step.

For 1 and 2 the latest qualifying sweep / divergence is used, one setup per BOS. Dropped if price went beyond the extreme before the BOS.
- **Entry**: midpoint of the latest FVG of the same move (first candle at or after the move's start, complete by the BOS candle, not filled or
  invalidated); if none, the near edge of the order block; if neither, no setup. Must be on the right side of the BOS close.
- **Stop**: 0.1 ATR beyond the extreme (sweep's; the lower / higher of the SMT swing pair's last extreme; the false break's), at least 0.5 ATR from entry.
- **Target**: nearest untaken opposing level giving 2R after costs: (target distance - cost) / (stop distance + cost) >= 2. None: no setup.

## Timing (what you could really have done)
- The setup exists at the BOS candle's close, reaches the scanner 15 minutes later, and is watched from the next full minute (close + 16 min).
  Entry, stop or target touched before that: **missed**, never a trade.
- Expires 8 candles (15m) or 6 candles (1h) after the BOS close, or at the New York close, whichever is first.
- Reached = price trades to the entry by half the spread more. The alert goes out when that minute ends; fill at the open of the minute 2 minutes later.
  Stop touched while waiting = a full loss; target touched while waiting = missed.
- 15m trades close at the New York close; 1h trades hold up to 5 sessions, overnight fee per calendar night. A minute touching both stop and target is
  a loss. Opens beyond the stop or target fill at the open. No price outside the regular session is seen (a CFD would trade then).
- R = profit / planned risk (entry to stop), after costs. The perfect fill at the entry price is reported beside it.
- One open trade per market, strategy, timeframe and side.
- No alert or entry from 30 minutes before to 15 after: FOMC decisions (14:00 New York, `research/lab/fomc_dates.csv`) and ISM (10:00, taken as the
  first and third New York business day of each month, an approximation). Other major releases come out at 08:30, before the session. Historical
  dates for JOLTS, confidence and EIA oil stocks are not stored for all years, so they are not blocked here.

## Costs (round trip, % of price; data/costs.csv)
US Tech 100: 1.12 points of today's level plus 0.01% slippage; gold 0.028%; oil 0.056%. Overnight a year, long / short: 3.03 / 5.07%; 15 / 4.05%; oil has no
figure in the table, so gold's is assumed. Repeated at 1.5x costs.

## Variants: 24, each on 4 pools (all three markets, and each alone) = 96 cells
6 (strategy x timeframe) x 4 filters: all; with the trend; 3+ categories; 4+ categories. Categories: trend (latest BOS with displacement one timeframe up,
4h candles 09:30-13:30 and 13:30-16:00), sweep (same side, last 12 candles), structure and zone, momentum (RSI 14 above 50 and rising; mirror), volume (BOS
candle at least 1.5x its average for that time of day over the previous 20 sessions), SMT (same side, last 12 candles).
Counted as tried: 96 + the 125 cells already in `research/search/ledger.csv` = **221**. Other studies here would raise that; none would lower it.

## Judging
- **Finalist** (tuning years only): 100+ trades, average R above 0 after costs and at 1.5x costs, 5+ of 8 years positive.
- **The one test** scores the finalists and, for the alert rules only, the six unfiltered strategy x timeframe cells and their groups. A finalist **passes** with
  100+ test trades and a day-blocked bootstrap interval above 0 at 1 - 0.05/221. If there is no finalist, nothing can pass.
- Reported for every cell: trades, win rate, average R, 95% interval, worst drawdown in R, each year, longs / shorts, before costs, perfect fill.
- **Alerts you would have had** (test years): rule A (group = strategy, market type, timeframe, with / against trend, before / after 12:00 New York; 100+ test-year
  trades closed before that day, average above 0), rule B (3+ categories), block (group or parent strategy x market type x timeframe with 100+
  trades closed before that day since 2016, average below 0), at most 5 a day, first come first served. Market types: index, metal, energy.
- Nothing profitable is a valid result and will be said plainly. No rule is loosened.

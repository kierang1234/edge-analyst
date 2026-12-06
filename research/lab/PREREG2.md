# Backtest lab, batch 2: event, flow and cross-market strategies (pre-registered 5 Dec 2026, before any run)

Stage 2 of the user's 112-strategy brief (`docs/BACKTEST_LAB_PLAN.md`). The fills, costs, R accounting and the ten pass criteria are
unchanged from batch 1 (`research/lab/PREREG.md`, `research/lab/criteria.json`). Batch 2's FDR and deflated-Sharpe trial counts
include batch 1's 152 variants, so the correction covers everything the lab has tried.

## Data checked on 5 Dec 2026, and what it allows
- **Alpaca news**: history starts 29 Apr 2026 (now fiscal.ai; the Benzinga archive is gone from the free API). That is too short to
  backtest. #69 news shock, #70 headline sentiment and #73 analyst changes are **forward-collect only**: their status is
  INSUFFICIENT HISTORY.
- **SEC EDGAR submissions** (data.sec.gov, contact User-Agent): every 8-K with its items and acceptance time (UTC), and every
  SC 13D on the subject company, 2001 on. 8-K item 2.02 (results of operations) is the earnings-release time, with no look-ahead.
- **SEC XBRL company facts**: figures with the date each was filed (point-in-time). There is no free history of analyst
  estimates, so #78 earnings surprise is **not testable**.
- **FINRA daily short-sale volume** (cdn.finra.org, consolidated CNMS files): 2018 on.
- **Alpaca SIP trades** (the full tape, with sizes): about 0.9 s a page of 10,000 trades, and QQQ prints roughly 1M trades a day.
  Only QQQ is loaded, 2024-01-02 to 2026-11-30, aggregated to 1-minute features (tick-rule buy/sell volume and $1M+ prints).
  This is a short history and is labelled so.
- **Bars already stored**: 15m Alpaca SIP for 155 stocks and 5m for 109 (2016 on; stocks' 5m from 2020), daily Yahoo for 1,789
  symbols.
- **Not in batch 2, and why**:
  - #77 index inclusion: no free point-in-time announcement dates.
  - #80 short interest: FINRA's daily short volume (#68) is the usable daily series.
  - #81 13F confluence: quarterly, filed 45 days late, so a slow background filter only.
  - #82 valuation filter: no point-in-time market cap and sector set yet.
  - #91-#94 options: the collector starts now.

## Universes and splits
- `us_large` = `backtests/universe/us_large_frozen.csv`: 346 stocks, chosen by liquidity on 22 Nov 2026. Survivorship-biased:
  treat results as optimistic. `stocks15` = the stocks with Alpaca 15m bars; `stocks5` = those with 5m bars.
- **Splits**:
  - Daily events: in-sample to 2016-12-31, out-of-sample 2017 on.
  - Intraday, 15m / 5m: out-of-sample 2023 on.
  - FINRA: in-sample 2018-2022, out-of-sample 2023 on.
  - Tape: in-sample 2024, out-of-sample 2025 on (short).
  - All end 2026-11-30.
- **Costs**: stocks as Trading 212 stock CFDs (0.27% spread and the nightly fee). The Invest-shares figure is reported beside it.
  The status uses the CFD price.

## Strategies
Events are dated by their acceptance time. A **reaction session** is the first regular session that opens after the acceptance
(accepted before 09:30 ET counts as that day; at or after 09:30 counts as the next session), except in M71, which trades within
the session.

- **M53 PEAD, short hold [53, with #79 as a filter] (us_large, daily).**
  - Event: an 8-K with item 2.02.
  - Signal: on the reaction session, the open gaps g or more from the previous close, g in {3%, 5%}, and the session closes in
    the top 25% of its range (bottom 25% for a down gap).
  - Trade: enter in the gap's direction at the next open and hold {2, 5} days. Stop beyond the reaction session's low (high).
  - Quality filter {off, on}. On means the latest 10-K filed before the reaction session shows gross profit / total assets
    ≥ 0.25 and operating cash flow − capex > 0 (XBRL); missing tags count as not passing.
  - 8 variants.
- **M54 Earnings gap fade [54] (stocks15, 15m).**
  - Signal: on the reaction session, the gap is g or more, g in {5%, 8%}. The second 15m bar (09:45) closes back inside the
    previous session's range.
  - Trade: fade toward the previous close (target the previous close). Stop {beyond the session's extreme so far, 1 ATR}, flat
    at EOD.
  - 4 variants.
- **M71 8-K item reaction [71] (stocks15, 15m).**
  - Event: an 8-K accepted between 09:30 and 15:00 ET with item k, k in {1.01, 2.02, 5.02, 8.01}.
  - Trade: the direction of the first complete 15m bar that starts after the acceptance, entered at the next open. Hold {to EOD
    (stop 1 ATR15), 2 sessions (stop 1 daily ATR)}.
  - 8 variants.
- **M76 SC 13D filings [76] (us_large, daily).** A new SC 13D (not /A, not 13G) on the stock. Buy at the reaction session's open;
  hold {1, 3, 5} days; stop 2 ATR. 3 variants.
- **M101 Buyback-blackout regime [101] (QQQ, SPY, daily).**
  - Blackout share: the fraction of `stocks` (30 large Nasdaq names) inside [earnings − 30 calendar days, earnings + 2 days].
    Earnings = item 2.02 dates. Companies announce these dates weeks ahead, so they are treated as known in advance (an
    approximation, noted).
  - Trade: long from the open to the close only on days with blackout share ≤ x, x in {0.3, 0.5}. Stop 1 ATR.
  - 2 variants.
- **M68 FINRA short-volume ratio [68] (stocks, daily).**
  - Ratio = ShortVolume / TotalVolume, known after that day's close.
  - Signal: the ratio is in the top (bottom) 5% of its own previous 252 sessions.
  - Trade: {contrarian, follow}. Contrarian means long after a top-5% day and short after a bottom-5% day; follow is the reverse.
    Enter at the next open; hold {1, 5} days; stop 2 ATR.
  - 4 variants.
- **M2 ORB, stocks in play [2] (stocks5, 5m).**
  - Signal: the gap is 1% or more and the first 5m bar's RVOL is r or more, r in {2, 3}.
  - Trade: a stop order at the first bar's high (low) in its candle's direction, valid until 10:30, with the stop at the other
    end of that bar. Exits {EOD, 2R}.
  - 4 variants.
- **M56 Relative strength on weak days [56] (stocks15, 15m).**
  - Signal: at the 10:45 bar's close (11:00 ET), QQQ is down 1% or more from its open. Pick the n stocks, n in {3, 5}, that are
    up on the day with day-so-far RVOL ≥ 1.5, ranked by return since the open.
  - Trade: buy at the 11:00 open; stop at the day's low so far. Exits {EOD, next session's close}.
  - 4 variants.
- **M89 Breadth [89] (QQQ, 15m).**
  - Breadth at the 10:15 bar's close (10:30 ET) = the share of point-in-time Nasdaq-100 members with bars that are above
    their session VWAP (`data/n100_history.py`; members missing from the store are left out, noted).
  - Trade: if breadth ≥ b, b in {0.6, 0.7}, long QQQ; if ≤ 1 − b, short. Stop s x ATR15, s in {1, 2}; flat at EOD.
  - 4 variants.
- **M90 Lead-lag [90] (QQQ, 5m, 2020 on).**
  - Signal: the equal-weight 5m return of NVDA, MSFT, AAPL and AMZN is z or more standard deviations (previous 20 sessions, same
    time of day), and QQQ's same-bar return is under half of it in the same direction.
  - Trade: QQQ in that direction at the next open (one bar of latency); hold {1, 3} bars. Stop 1 ATR5.
  - 4 variants.
- **M74 FOMC statement reaction [74] (US4: QQQ SPY DIA IWM, 15m).** On scheduled decision days, the 14:00 bar (14:00-14:15).
  {follow: trade its direction from the 14:15 open; fade: if the 14:15 bar closes back through the 14:00 bar's midpoint, trade the
  reversal from the 14:30 open}. Stop beyond the 14:00 bar's extreme; flat at EOD. 2 variants.
- **M63 Absorption at key levels [63] (intra8 ETFs, 15m, 2016 on; bars only).**
  - Signal: a 15m bar's range touches the previous day's high, the previous day's low or the session VWAP. Its RVOL is ≥ 3, its
    range ≤ 0.5 ATR15, and it closes back on the near side (it failed to break).
  - Trade: reverse at the next open. Stop beyond the bar. Exits {2R, EOD}.
  - 2 variants.
- **M61 Large-print imbalance [61] (QQQ tape, 15m).**
  - Large print: $1M or more, signed by the tick rule.
  - Signal: the 15m bar's net large-print volume is z or more standard deviations (previous 20 sessions' 15m bars), z in {2, 3}.
  - Trade: that direction at the next open; hold {2, 8} bars (30 or 120 minutes), within the session. Stop 1.5 ATR15.
  - 4 variants.
- **M62 CVD divergence / confirmation [62] (QQQ tape, 15m).**
  - CVD: tick-rule buy − sell volume since the open.
  - Signal: a 15m close at a new session high (low) after 10:00, with {fade: CVD below (above) its value at the previous
    session-high (low) bar, so trade against the move; confirm: CVD at a new session high (low), so trade with it}.
  - Trade: stop beyond the session extreme (fade) or 1 ATR15 (confirm). Exits {2R, EOD}.
  - 4 variants.

Total: 56 variants in batch 2. With batch 1, 208 trials for the FDR and the deflated Sharpe.

## Options collector (#91-#94)
Starting now: a daily snapshot of QQQ, SPY and the 10 largest Nasdaq-100 stocks' option chains (yfinance), expiries within 60 days
and strikes within ±15%, summarised into `backtests/options/<YYYY-MM>.csv.gz` by the nightly job. The tests run once 12 months
have accumulated, under a new pre-registration.

## Erratum and readings (6 Dec 2026, written with the code, before any batch 2 run)
- **Count.** The grids above add up to 57 variants, not 56 (8+4+8+3+2+4+4+4+4+4+2+2+4+4). The grids are the registration; the
  total line was an arithmetic slip. The corrections count 152 + 57 = 209 trials.
- **Readings where the text leaves a detail open** (marked "reading:" in `research/lab/batch2.py`):
  - M54 "1 ATR" in a 15m rule is the 15m ATR, as in batch 1 (L64). Flat at 15:45 (the 15:30 bar's close), as every 15m rule.
  - M71 "the first complete 15m bar that starts after the acceptance" = the first bar starting at or after the acceptance time.
    Events after 15:00 ET are skipped.
  - M101 denominator: the names with an item 2.02 filing within 120 days either side of the day (at least 10), so a stock with
    no filings yet doesn't count as outside its blackout.
  - M68 thresholds: the 95th / 5th percentile of the stock's previous 252 sessions' ratios (today's excluded).
  - M2 direction: the first 5m bar's own direction (close above open = long). The gap size counts either way.
  - M56 day-so-far RVOL: cumulative volume to the 10:45 bar's close against the average of the same over the previous 20
    sessions. QQQ "down 1%" is measured from its own open to the 10:45 bar's close.
  - M89 counts members with a 10:15 bar that day, and needs at least 20 of them.
  - M90 z: the basket's bar return against the mean and standard deviation of the same bar time over the previous 20 sessions.
    Holds end at 15:45 at the latest.
  - M63 "near side": a bar that opened and closed below the level it touched is a failed push up (short); above, a failed push
    down (long). The range test uses the previous bar's 15m ATR.
  - M62 "after 10:00" = bars starting 10:00 or later. A "new session high" = a close above every earlier bar's high that session.
  - M61 z uses the mean and standard deviation of net large-print volume over all 15m bars of the previous 20 sessions.
- **Simulator.** Back-to-back day trades (M101, M68) use an opt-in flag (`after_exit_ok`), so a signal on the bar where the
  previous trade exits at its close can fill on the next bar. Without it, every other day would be skipped, as happened to batch
  1's L106 (rejected; its sample was halved, not biased toward any side). Every other order keeps the old rule.

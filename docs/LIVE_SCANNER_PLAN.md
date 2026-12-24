# Live opportunity scanner: plan for approval (24 Dec 2026)

Status: **approved 24 Dec 2026; stage 1 (data feed) built on Alpaca, live check at the US open under way.** Advisory only: it never places, changes or cancels an order.

## 1. What exists and what gets reused

| Need | Already here | Plan |
|---|---|---|
| Patterns | `engine/smc/blocks.py`: your rulebook Part B, causal and unit-tested | Reuse. Add the "partly filled" FVG state and a config file |
| Backtester | `bt/engine.py`: next-bar fills, stop first, gap fills, costs in R | Reuse, plus a 1-minute replay for the delayed entry |
| Feed interface | `data/base.py` `BarProvider` (15m / 1h / 1d) | Add a streaming interface beside it; Capital.com is the first version |
| Database | Aiven Postgres journal, `plans` table and settlement | Reuse for results; new tables for alerts, their states and your Take / Skip |
| Email, charts, push | `notify/emails.send`, `draw.chart_png`, `push.py` | Reuse. Add sweep, BOS and zone marks to the chart |
| News | Forex Factory + official calendar | Reuse |
| Hosting | Render free (site), GitHub Actions (15-minute jobs), your Mac (nightly jobs) | See problem 6 |

## 2. Pattern definitions (15m and 1h, CLOSED candles only)

ATR = ATR(14) on the same timeframe. Every number is a setting in one versioned config file. A pattern exists only from the close of the candle that completes it.

| Pattern | Exact rule |
|---|---|
| Swing high / low | High above the 2 candles on each side (low below). Known 2 candles later |
| FVG | Bullish: candle 3's low is above candle 1's high by at least 0.15 ATR. Bearish: mirror |
| FVG state | **Open**: untouched. **Partly filled**: price has traded into it. **Filled**: price traded through all of it. **Invalidated**: a candle closed beyond the far side |
| Liquidity levels | Asia and London high/low, previous day high/low, 1h swing highs/lows, equal highs/lows (2+ swings within 0.1 ATR) |
| Liquidity sweep | Price goes at least 0.05 ATR beyond a level, then a candle closes back inside within 3 candles, counting the piercing one. Otherwise it's a run, not a sweep |
| BOS | A candle CLOSES beyond the latest confirmed swing. Each swing breaks once. The move needs displacement: one body of at least 1.2 ATR, or 3 candles in a row |
| Order block | Last opposite-colour candle right before the strong part of that move (the big body, or the 3 in a row), up to 5 candles back; full candle including wicks. Dead once a candle closes through it |
| Asia session | 20:00-00:00 New York (01:00-05:00 Dublin). Level usable only after it ends |
| London session | 02:00-05:00 New York (07:00-10:00 Dublin). Level usable only after it ends |
| SMT divergence | At each market's last two confirmed swings: one makes a lower low, the other a higher low (bullish); highs mirrored (bearish). Matching swings must be within 3 candles. Pairs: US100/US500, gold/silver, WTI/Brent |
| Power of 3 | Accumulation: 6+ candles inside 1 ATR. Manipulation: a sweep of one side of that range. Distribution: a BOS the other way within 12 candles, with price never going beyond the false break first |

Sessions are computed from New York time with the time-zone database, then shown in Europe/Dublin, so the weeks when the clocks differ are right.

## 3. The setup

1. **WATCH**: a sweep, then a BOS the other way within 12 candles, leaving an FVG or order block. Direction = the BOS.
2. **Entry**: midpoint of the FVG; if there's none, the near edge of the order block.
3. **Stop**: 0.1 ATR beyond the sweep's extreme, and never closer than 0.5 ATR to the entry.
4. **Target**: the nearest opposing liquidity level that gives 2R after spread. None: no setup. R after spread = (target distance - spread) / (stop distance + spread).
5. **ENTRY**: live price reaches the entry (ask for longs, bid for shorts).
6. **CANCELLED**: a candle closes through the zone, the stop or target is touched first, or it expires (8 candles on 15m, 6 on 1h, or New York's close).

The other existing strategies plug in through the same interface: live scanner rules S24-S26, S32, S34, S40-S44, X702 and rulebook U1-U19.

### Confluence categories

| Category | Agrees with a long when (short is the mirror) |
|---|---|
| Trend | The latest BOS one timeframe up is bullish (1h for 15m, 4h for 1h) |
| Liquidity sweep | A low was swept, as above |
| Structure and zone | Bullish BOS with displacement, and an open FVG or order block from the same move (**one** category: see problem 3) |
| Momentum | RSI(14) above 50 and rising. The only momentum reading |
| Volume | Capital.com broker volume on the BOS candle at least 1.5x its average for that time of day over 20 sessions |
| SMT divergence | As above |

### Alert rules
- **A**: the group (strategy, market type, timeframe, trend, session) has 100+ unseen examples and a positive average R after costs.
- **B**: 3+ categories agree.
- **Block**: the group, **or its parent (strategy, market type, timeframe)**, has 100+ examples and a negative average.
- Under 100 examples: "Limited data (n)". No probability or confidence figure anywhere.
- No new alert from 30 minutes before to 15 minutes after high-impact news.
- One id per market, side, strategy and sweep, so WATCH, ENTRY and CANCELLED count as one. Max 5 a day.

## 4. Live data (Capital.com demo)
- The **demo address is fixed in the code**, not a setting. The client may call only: create / keep alive session, prices, market search and details, and the price stream. Anything else raises an error, and a test fails if an order or position address appears in the code.
- Closed candles come from the price-history endpoint just after each close (it has bid, ask and volume). The stream supplies live price only, because its candles are documented as bid-only and nothing says whether the unfinished one is included.
- Session renewed before its 10-minute expiry; ping inside 5 minutes; on a drop, reconnect with growing waits, resubscribe and backfill the gap before alerts resume.
- Stale: no quote for 60 seconds while the market is open, or a missing closed candle. Alerts pause and the page says so.

### Amendment 1 (24 Dec 2026, user's call): Alpaca instead of Capital.com
Capital.com gives no API key, even for demo, until the account is identity-verified. The live provider is now Alpaca's free stream (IEX, one US
exchange); the Capital.com client stays, tested but never connected, for later.
- Markets are US funds standing in for the CFDs: QQQ (US Tech 100), GLD (gold), USO (crude oil). Levels must be converted for Trading 212 and
  are approximate.
- Regular New York session only (14:30-21:00 Dublin; clocks and half days handled). No Asia / London highs and lows live.
- Why not IEX candles (they start 27 Jul 2020): against the full US tape, regular-session 15m candles 20 Oct - 23 Dec 2026, average
  difference in highs / lows as a share of a normal candle's range: QQQ 0.04 / 0.03, GLD 0.06 / 0.06, USO 0.17 / 0.16; 1% of candles differ by more
  than 0.21, 0.34 and 0.83. USO also had about 29 candles missing of 1,196. The sweep rule needs only 0.05 ATR, so patterns
  on them can't be trusted, oil least of all (next point).
- **Pattern check** (`research/live_scanner/feed_patterns.py`, 1 Dec 2025 - 23 Dec 2026, 15m regular session; patterns counted, no results). Share of
  the live feed's patterns that don't exist on the full tape at the same candle, FVG / BOS / sweep: QQQ 16 / 16 / 13%, GLD 26 / 30 / 23%, USO 46 / 35 / 37%.
  Share of the real ones it misses: QQQ 0 / 12 / 14%, GLD 0 / 27 / 26%, USO 1 / 37 / 43%. **Fix (user's call, 24 Dec 2026): patterns are
  found on the full-tape candles, free 15 minutes after each close, and the live stream only says when price reaches a zone.** So a WATCH comes about 15
  minutes after the candle closes, and the backtest must wait the same 15 minutes: a zone reached sooner is a missed setup, never a trade.
- Volume comes with the full-tape candles (the whole US market for the fund, not the CFD's broker volume).
- The 2016-2026 test history is the same funds on the full tape, so problem 8 shrinks; problem 5 does too (the feed contacts price-only
  addresses, never Alpaca's trading one).

### Stage 2 notes (24 Dec 2026): details the plan left open
Code `quantscreen/scanner/patterns.py`, rules `config/scanner.yaml`, random real examples `docs/scanner_examples/`.
- Regular-session candles only. 1h candles are built from the 15m ones, starting 09:30 New York.
- An FVG's three candles must follow each other, so an overnight gap isn't one.
- Levels: previous day's lasts one day; 1h swings and equal highs / lows last 5 trading days; each is swept or run through once.
- Power of 3: the sweep must come within 12 candles of the range ending.
- **Rules version 2 (user's call, 24 Dec 2026, before any backtest), both on:** (a) order block = last opposite candle right before the strong part of the move (`before: displacement`):
  a different candle on 31-37% of breaks; (b) Power of 3 cancelled when price goes beyond the false break before the BOS (`must_hold`): US Tech 100
  94 -> 49, gold 146 -> 84, oil 103 -> 68 patterns, 2016-2026. Counted before any result was looked at.

## 5. Backtest
- Tune on 2016-2023. One test on 2024 to 23 Dec 2026. Registered in writing first. Correct for every variant, including the 100+ search cells already logged.
- Costs: spread, slippage, overnight fee when held past the cut-off.
- **Delayed entry**: the score assumes you fill 2 minutes after the ENTRY alert at that price, not perfectly at the zone. The perfect fill is shown beside it.
- A candle that touches both stop and target is a loss.
- Report: trades, win rate, average R, max drawdown, each year.

**Result (24 Dec 2026): nothing passes; the alert rules would have lost 0.113R an alert over 132 alerts in 2024-2026.** `research/live_scanner/RESULTS.md`.

## 6. Build order (stop and show you after each)

| Stage | Done when |
|---|---|
| 1 Data feed | Live US100, gold and crude on screen; a forced disconnect recovers; a report of how far Capital.com's history goes |
| 2 Patterns | A test for every pattern; past examples drawn on charts for you to check by eye |
| 3 Backtest | Results by group and year, and a count of alerts the rules would have sent |
| 4 Alerts | WATCH / ENTRY / CANCELLED emails with charts; replay matches the backtest |
| 5 Review and tracking | Take / Skip, results in R, weekly report |
| 6 Scanner page | Working on iPhone and Mac |

### Stage 4 notes (24 Dec 2026): paper only
- No live price seen while the 15-minute-late candle was on its way: no alert, because the entry may already have gone. Prices lost for over 5 minutes
  while a setup is watched: cancelled. News calendar unreadable: new alerts are held back.
- One market and side at a time: a second setup the same way is saved, not sent. Setups not sent are saved with the reason.
- The live engine replayed over 225 past sessions says the same as the backtest on all 253 setups, to the minute (`backtests/research/live_scanner_replay.json`).

### Stage 5 notes (24 Dec 2026)
- A Take or Skip made after the trade was already over is shown apart and not counted. No answer is its own group.
- Results use the alert's levels on the fund's full-market 1m candles, not the user's Trading 212 fills.
- Suggestions are never applied by code: 30+ results in a group and an interval clear of zero, allowing for how many groups are looked at.

## 7. Problems

1. **These patterns have already lost money here.** Your rulebook, tested on 2016-2026 after costs: U2 sweep + BOS + order block -0.295R (462 trades); U3 sweep + BOS + FVG -0.544R (193); U10 SMT -0.177R (1,867); U19 Asia/London sweep -0.775R (197). Power of 3 had only 16 trades. Your own block rule would silence most of these, so expect few or no alerts.
2. **There's little truly unseen history.** Those tests already used 2024-2026. The single test will be labelled "partly seen"; the clean evidence is the live demo record.
3. **Sweep, BOS and FVG aren't independent.** One strong move creates a BOS and an FVG together, so rule B could pass on a single event.
4. **Small groups can dodge the block.** Splitting by strategy, market, timeframe, trend and session leaves many groups under 100, which would show "Limited data" while the parent clearly loses.
5. **Capital.com keys can trade.** Its FAQ says read-only keys don't exist. The safeguards in section 4 limit what our code does, not what a leaked key could do.
6. **Nothing here is always on.** Render's free plan sleeps, GitHub's 15-minute jobs run about 20 minutes apart, and your Mac is set to sleep after a minute idle.
7. **Asia and London levels can't be tested before mid-2024.** The long history is US-listed funds, with almost no bars between 00:00 and 08:00 UTC. It improves only if Capital.com's own 15m history goes further back; its documentation doesn't say.
8. **Different price sources.** History is QQQ, GLD and USO; live is Capital.com's CFDs; you trade Trading 212. Results may not carry over exactly.
9. **"Best 5 a day" can't be known live.** Setups arriving together are ranked; otherwise it's first come, first served.
10. **Email is slow for ENTRY.** Phone push goes out with it.
11. **Take / Skip on a public site.** Each email link is signed, and opens a page where you press the button, so an email preview can't press it for you.

## 8. Hosting options

| Option | Cost | Note |
|---|---|---|
| Your Mac | free | Must be on, awake, lid open, and online |
| Oracle Always Free | free | Can be reclaimed when idle (under 20% CPU over 7 days), which a light scanner would be |
| Hetzner CX23 | about EUR 5.49-5.99 a month | Third-party prices; reported sold out in October 2026 |
| Fly.io, 512 MB | about $3.89-4.39 a month | Checked 24 Dec 2026; its own pages disagree on the exact figure |
| Render worker | $7 a month | Checked 24 Dec 2026; same company as the site, 512 MB |

## Stage 6: the page (built 24 Dec 2026)
- "Live scanner" on the site: feed status and last update, active setups (or "No valid setup"), recent alerts, results in R, and "Experimental" on every
  strategy until it has 100+ live paper results with a positive average.
- The scanner on the Mac reports once a minute; after 3 minutes of silence during New York hours the page says it is offline.
- Your Takes and Skips show only on a device that has your alert code saved.

# Edge Analyst (web app)

Enter a ticker or upload a chart screenshot. You get:
- **Market bias** on the 1-hour, daily, weekly and monthly charts, with reasons and an alignment read
- **Interactive charts** with EMAs, volume, and stop / target lines
- **Big-money tracking:** accumulation vs distribution days, institutional-volume sessions, large options trades, top-10 holder 13F changes, and insider trades
- **Fundamentals:** O'Glove earnings quality, ROIC, PEG, and Greenblatt inputs
- **A Claude-written verdict** in your framework's format, then follow-up questions in chat

```bash
.venv/bin/pip install -r requirements.txt
export ANTHROPIC_API_KEY=sk-ant-...      # enables AI verdicts, chart reading and chat
.venv/bin/python -m app                  # open http://localhost:8000
.venv/bin/python -m app --lan            # also prints a link for your phone on the same Wi-Fi
```

**Two modes** (toggle at the top):
- **Invest:** stocks, using the long-term framework above.
- **Trade:** day trading CFDs and ETFs. Type a broker-style name (US100, NAS100, US500, US30, DE40, UK100, GOLD, OIL, EURUSD, GBPUSD, BTCUSD) or an ETF (QQQ, SPY). You get:
  - bias on 5m, 15m, 1H, 4H, Daily, Weekly and Monthly
  - key intraday levels: VWAP, prior day high/low/close, overnight high/low, opening range, pivots, prior week high/low
  - a LONG / SHORT / WAIT plan with entry, stop-loss, TP1 and TP2
  - a position-size calculator
  - an embedded live TradingView chart

  **"Your Trading 212 price":** the data comes from Yahoo (cash indices, or futures shifted to cash level, about 1-15 minutes behind). Type your live Trading 212 price and every level shifts to match your broker. The alignment holds through the automatic refresh every minute.

  **Screenshots:** Trading 212 or TradingView screenshots are read in full (price, bid/ask, spread, timeframe, indicators, open positions), and the live price on screen aligns the levels automatically. The trade levels are mechanical intraday structure and have not been backtested.

**Scan** (the Scan button, in either mode): pick how long you want to hold, and it ranks a list best-first by setup score (0-100), with the verdict, the reasons for and against, and a chart of each with its entry, stop-loss and take-profit lines.
- Trade holds: 15 min, 1 hour, a few hours, 1 day, 1 week. The hold sets which timeframes count as the trend (e.g. 5m/15m/1H for 15 minutes, Daily/Weekly/Monthly for a week), which chart the entry and stop come from, and how far the targets are. 16 markets (indices, gold, silver, oil, FX, crypto, QQQ/SPY).
- **Trade plans are the ones that tested best after spreads** (research/plan_study.py): one plan per holding time, chosen across all 16 markets on the first 60% of history and checked on the last 40%, with the spread charged and one trade at a time. Only the 1-week hold made money out-of-sample (buy a break of the last 20 days' high with the weekly trend, stop 1 ATR, target 3R: +0.10R per trade on longs). Every intraday plan lost money after spreads, and the scan says so above the cards. Each card shows that market's own record with its plan (trades, % profitable, % hit target, % stopped, average R after spreads, older vs recent half) and an expected result that blends it with the all-markets figure. LONG / SHORT only appear when that expected result is at least +0.03R and either the all-markets test held up or the market made money in both halves of its own history; otherwise WAIT or NO EDGE. Trade cards rank by tested edge, then by whether the entry is live.
- **Live scan:** while the scan is open every card's price, chart and status update every 15 s from 1-minute data (ORDER WAITING / ABOUT TO TRIGGER / IN TRADE with open R / TARGET HIT / STOPPED / MISSED, plus 5m and 15m buy/sell flow and VWAP side), with a toast when one triggers, hits its target or stops. The whole ranking re-runs on fresh data every 2 minutes (15-min holds) to 15 minutes (1-week holds), showing which markets moved up or down. "Ask AI about this" sends the live price, flow, recent 1-minute closes and status with the plan.
- Invest holds: 1 day, 1 week, 1-8 weeks, 3-6 months, 1+ years, scored with the 3-phase framework. Phase 1 (ROIC, balance sheet, O'Glove, valuation) counts for 0% of the score on a 1-day hold, rising to 65% for 1+ years; an O'Glove FAIL means Avoid for 1-8 weeks and longer. Phase 3 (RVOL 2-3x, above the 8/20 EMAs, steep-downtrend veto) sets the timing. Each stock gets the framework's verdict (Definitive Buy / Conditional Buy / Sell / Avoid) for the chosen hold plus short, medium and long term, and what would change it. Phase 2 (moat, management, growth engine) isn't scored: "Ask AI about this" runs the full framework in your required format. 30 liquid US stocks, or your own list of up to 40.
- When Yahoo blocks the company profile (on Render), valuation is rebuilt from the financial statements: market cap from shares x price, trailing P/E, and PEG from 3-year earnings growth.
- **Odds and ranking (Invest):** each result shows its chance of profit, how often it hit TP1 / TP2 / the stop, and the average result in R, from that market's own history: every past bar where the trend was set up the same way, the same stop and targets (in ATR terms) tested from the next bar's open over the same holding time (a bar touching both stop and target counts as stopped). Results are ranked by chance of profit, then average R; anything the framework rates Avoid goes last. Stops and targets are sized to the holding time (stop within 0.6x, TP1 about 1.2x the typical move over the hold) so targets are reachable.
- The setup score ranks how much lines up. Only the V6 breakout pattern has backtest numbers (63.5% up after 60 days vs 62.4% for any day). Results are cached for 3 minutes.

**Data layer** (`quantscreen/data/`, for research and back-testing): QQQ (a labelled proxy for the Trading 212 US Tech 100 CFD) and 30 liquid Nasdaq-100 stocks on 15m, 1h, daily and weekly bars, stored in `data/bars.db` with UTC timestamps and pre/regular/post session labels. `python -m quantscreen.data update` fetches what's missing (Yahoo by default; Alpaca once paper keys are in `.env`); `python -m quantscreen.data report` writes `DATA_QUALITY.md` (coverage, short sessions, off-grid bars, bad bars, outliers, staleness, and whether each timeframe has enough history to test). Relative volume is measured against the same time of day over the last 20 sessions. Trading costs live in `data/costs.csv`: fill in your Trading 212 spread and overnight fees there; until then the estimates are used and flagged unconfirmed. Tests: `pip install -r requirements-dev.txt`, then `pytest tests -q`.

**Journal** (the Journal button; local only, `data/journal.db`): every plan the scan, the trade dashboard and the invest dashboard make is recorded, whether you take it or not, then settled from later bars: triggered or not, stop or target first (a bar touching both counts as the stop), realised R after costs, and the best and worst move while open (MFE / MAE). The local server settles open plans every 10 minutes. The page shows win rate, average win and loss, expectancy, max drawdown and longest losing run, overall and by setup, timeframe, session and taken vs skipped, with a warning under 30 trades. Mark plans Took it / Skipped / Off-system, add trades by hand, or import a Trading 212 history export or the template CSV (`data/journal_template.csv`, for FX Replay and CFDs). The public site doesn't record (its disk is wiped on every deploy).

**Backtests** (research, not on the site yet): 12 setups defined in `setups/` before any test (opening-range breakout, VWAP pullback, failed breakout and Stoch RSI + volume on 15m and 1h; daily pullback in an uptrend and tight-base breakout; weekly momentum rotation; Edge Breakout's score), run on the oldest 70% of the data only, with costs, random-entry and buy-and-hold comparisons. Results: `BACKTEST.md`. The newest 30% is held back for validation.

**Validation** (`VALIDATION.md`): every setup was tried against the untouched newest 30% of the data once, with day-clustered bootstrap intervals, a Deflated Sharpe counting every variant tried, PBO, costs doubled, entry one bar later, nearby parameters, bull/bear/high-volatility splits and two independent sceptical reviews. Nothing was Approved.

**Forward test** (`FORWARD.md`): five pre-registered hypotheses (`validation/forward.json`) re-tested unchanged on bars after 5 Nov 2026 only; `python -m quantscreen.bt forward` shows progress towards 100 trades each. Progress only, not evidence, until each reaches it.

**Public alternative data** (`ALTDATA.md`, `EVENTS.md`): economic, FOMC and earnings calendar; SEC Form 4 insider trades; House members' disclosed trades (including Pelosi); federal contracts from USAspending. Each is stored with the date it became public and tested as a pre-registered event setup (entry only after the filing), in-sample on development data, then forward-tested. `python -m quantscreen.altdata update`, then `python -m quantscreen.bt events`.

**Setups** (the Setups button; Prompt 6): only setups that passed validation may produce a trade, so today it says **No trade**, then shows the closest near-misses (daily pullback, tight-base breakout, weekly rotation: Watch, not approved) with today's state for each stock, what's still needed to trigger, and checks for earnings in the holding window, thin trading, stretch, a weekly trend against the trade and picks that are really one bet. Locally, near-miss signals are logged in the journal as paper plans. Every BUY / SELL / LONG / SHORT elsewhere on the site carries a **NOT VALIDATED** tag, in-sample odds are labelled as such, and the AI follows the evidence rules (no odds unless from a results file; "No approved setup: no trade" by default; paper ideas are logged in the journal).

**Journal online and on your phone.**
- *Online database (shared by the Mac and the website):* create a free Postgres database (e.g. neon.tech) and copy its connection string. Add it as `DATABASE_URL`, plus a `QS_JOURNAL_PASSWORD` of your choice, in Render > Environment and in a `.env` file in this folder (gitignored). Then copy the Mac's existing journal across once with `python -m quantscreen.journal migrate`. `python -m quantscreen.journal where` says which storage is in use. The Journal page asks for the password once per device. Only the Mac logs plans automatically; the website never logs other visitors' scans.
- *Phone to Mac (Tailscale, free):* install Tailscale on the Mac and the phone (same account), run `tailscale serve --bg 8000` on the Mac once, then open `https://<mac-name>.<tailnet>.ts.net` on the phone while the local site is running.
- *Log a trade from a screenshot:* Journal > "Log a trade from a screenshot". The AI chosen in AI settings (Claude with your key, Gemini, or a local Ollama vision model) reads the platform screenshot (Trading 212, FX Replay, TradingView) into a fixed schema; the form fills in, anything missing is highlighted, and you confirm. An optional switch adds it straight away when everything needed was read. A closed trade with no visible target gets a 1R placeholder target (noted) so realised R still uses the real exit.
- *Screenshots and confluences:* each trade can carry marked-up chart screenshots (shrunk to about 1600 px JPEG in the browser) and a confluence checklist. The Journal shows results by confluence and by how many confluences lined up.
- *Deploys:* auto-deploy is off (`render.yaml`). Changes go live when you press Manual Deploy in Render, or with `python -m app.deploy` once `RENDER_DEPLOY_HOOK_URL` (Render > Settings > Deploy Hook) is in `.env.local`; it waits until `/api/status` reports the new commit.

**Live status** (top of every dashboard): polls fresh 1-minute data every 10 s (Trade) or 20 s (Invest) while the page is open. It moves the price and the open candle, shows live buy/sell flow (1m / 5m / 15m / 60m delta and volume) and session VWAP, and re-checks the plan each tick: BUY NOW / SELL NOW / WAIT / TAKE PROFIT / STOP HIT (Invest: BUY / HOLD / WAIT / AVOID / SELL), with the reasons and a confidence score built from the plan's historical odds, live flow, VWAP side, trend and smart-money zones. Breakout triggers need a 1-minute close through the level and flow that isn't against it. Changes in the call are logged with the time and pop up as a toast. The age tag says whether the feed is live or delayed (Yahoo delays CME futures, e.g. gold, by about 10-15 minutes).

**Smart-money overlays** (on the main charts, toggles under each): order blocks (last opposite candle before a move that broke structure; dropped once price closes through), fair value gaps (shrink as they fill), buy/sell-side liquidity (equal highs/lows and untaken swings), BOS / CHoCH markers and liquidity sweeps. The nearest zones to the price are listed under the chart and feed into the live status and the AI.

**Order flow** (a card on every stock and market): estimated buy vs sell volume, net and latest delta, candles with per-bar delta and cumulative delta, a volume profile with the POC and 70% value area, large prints (5x a normal bar), and a plain-English read (who's in control, divergences, price vs value area). Today (1-minute bars, merged to keep under 400 points) or 5 days (5-minute).
- Volume comes from the futures for indices, gold and oil, from CME currency futures for FX (EURUSD -> 6E; USD-first pairs inverted), and from the exchange for stocks and crypto. DAX and FTSE have no volume on the feed, so price activity stands in for it (labelled).
- Each bar's volume is split into buyers and sellers by where it closed in its range. That's an estimate, not the tape or the order book.

**Accuracy testing:** see [research/RESULTS.md](research/RESULTS.md). In short: the weekly trend is the only bias reading that predicted direction (modestly); 5m-4H readings didn't, so they're used for timing. LONG/SHORT calls now require the weekly trend not to be against the trade, which turned the short rule from 0.00R to +0.036R per trade in a 2-year test.

**On your phone:** open the `--lan` link, then use Share → Add to Home Screen (iPhone) or the menu's Install app option (Android). It opens full-screen like an app.

**AI options** (the **AI** button at the top):
- **Claude:** your Anthropic key. Best quality, with live-data lookups and web search.
- **Gemini (free):** a free Google key from aistudio.google.com/apikey. Called straight from your browser, so the server never sees the key. Subject to Google's free-tier limits, and Google may use free-tier inputs.
- **Local (free):** a vision model on your own computer through Ollama (`ollama pull qwen2.5vl:7b`). Private, but it only works in a browser on that computer. On the public site, start Ollama with `OLLAMA_ORIGINS="https://edge-analyst.onrender.com" ollama serve`.
- **Off:** screenshots are still read on your device for the market and price.

Gemini and Local get the screenshot plus the live data on screen: the site identifies the market first with on-device text reading.

**Without an API key:** ticker data, bias, charts and big-money panels all still work. Chart-screenshot reading and chat need the key.

**Cost:** each AI answer uses Claude Opus 5.5 at medium effort, with web search for news. Set `QS_MODEL` / `QS_EFFORT` to change these.

**Public website (Render):** this repo includes `render.yaml`. In Render, choose New → Blueprint, pick this repository, and apply. Render builds it and gives a permanent `https://<name>.onrender.com` address.
- The public site has no password. Set `QS_PASSWORD` in Render's environment if you ever want one.
- AI is off on the server. Visitors add their own Anthropic key with the **AI** button at the top. It's kept in their browser and sent only with their own AI requests, so you're never billed for other people's usage. To pay for AI for everyone instead, set `ANTHROPIC_API_KEY` in Render.
- On Render's free plan the site sleeps after 15 minutes without visitors, and the next visit takes about a minute to wake it.
- Per-visitor rate limits: 60 data requests and 8 AI requests per minute.

**Not covered:** dark-pool prints and real-time block trades. Those need a paid feed (Polygon, Unusual Whales). The app tells you this in the Big Money card.

---

# quantscreen

Automates the quantitative parts of the two-phase stock framework: O'Glove earnings quality, Greenblatt magic formula, the valuation safety net, volume and order-flow analysis, and a backtest of RVOL + revisions signals. The screening strategy built from the books is in [FINVIZ_STRATEGY.md](FINVIZ_STRATEGY.md).

## Setup

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
```

Optional second data sources, used to cross-check Yahoo's net income, operating cash flow and FCF:

```bash
export FMP_API_KEY=your_key            # financialmodelingprep.com (free tier works)
export ALPHAVANTAGE_API_KEY=your_key   # alphavantage.co (free tier: 25 calls/day)
```

## Commands

```bash
.venv/bin/python -m quantscreen analyze NVDA
```
Full data pack:
- O'Glove flags, ROIC, PEG and FCF yield, Greenblatt inputs
- 8/20/50 EMAs, RVOL (time-of-day projected while the market is open), CMF, OBV, up/down volume
- Estimated intraday order flow per day: net buy/sell delta, last-hour delta, VWAP, large prints
- Forward positioning: options put/call, unusual activity, expected earnings-day volume, EPS revision trend
- Mechanical stop and targets

```bash
.venv/bin/python -m quantscreen screen GOOGL BE INTC AVGO SOFI NOW
.venv/bin/python -m quantscreen screen --file finviz_export.csv --out ranked.csv
```
Your original `screen_stocks()` watchlist screen, extended (see below).

```bash
.venv/bin/python -m quantscreen backtest                       # 66-stock default universe
.venv/bin/python -m quantscreen backtest --rvol 2.5 --holds 20 40 60 --file my_list.txt
.venv/bin/python -m quantscreen backtest --variants V6 V8 --stops none ema20 sma50 atr2 atr3 --outdir results/stops
```
Stop rules (fixed ones are set at the signal-day close; trailing ones use only prior-day data):
- `ema20`: below min(20-EMA, 10-day swing low), max 12% risk
- `sma50`: below the 50-day SMA
- `atr2` / `atr3`: 2× or 3× ATR(14) below entry
- `trail_ema20` (trailing): exit at the next open after the first close below the 20-EMA, with the `ema20` stop as an intraday floor
- `chand3` (trailing): chandelier stop at the highest high since the signal minus 3× ATR(14); it only moves up and triggers intraday

Gaps through a stop fill at the open.
Writes `results/backtest_trades.csv` and `results/backtest_summary.csv`.

```bash
.venv/bin/python -m quantscreen sources AAPL
```
Compares Yahoo against FMP / Alpha Vantage.

## What changed from your `screen_stocks()` code

| Original | Now |
|---|---|
| RVOL = today's volume / 20-day average. Mid-session this is today's *partial* volume, so every stock reads ~0.2–0.5 before lunch and breakouts are missed | Uses the closing value after hours. During market hours it projects the full-day volume from the 60-day intraday volume curve |
| Forward P/E collected but not used in the filter | Phase 1 gate: O'Glove verdict, PEG / FCF-yield safety net, ROIC. `Actionable` requires no FAIL |
| Above 8-EMA only | Above 8 **and** 20 EMA, with a steep-downtrend veto (your Phase 3 rule) |
| — | Greenblatt Magic rank across the list, analyst revision score, entry / stop / T1 / T2 |
| — | Reads a Finviz CSV export or a plain ticker list |

## About "order flow"

Yahoo provides price-and-volume bars, not the tape. Buy/sell pressure here is *estimated*: each 1-minute bar's volume is split by where it closed within its range, falling back to the tick rule. Treat it as a directional read, not exact aggressor volume. For true trade-by-trade flow you'd need a paid feed (Polygon.io, Databento); the `providers.py` pattern makes that a drop-in addition. "Projected" flow is time-of-day volume projection, options positioning, and historical earnings-reaction volume. Nobody can see future orders.

## Backtest design notes

- **Point-in-time:** the signal uses only data known at the signal day's close. Entry is the next day's open.
- **Revision proxies:** Yahoo has dated analyst upgrades and price-target changes, and dated EPS surprises, but no history of consensus *estimates*. So "positive revisions" is tested two ways: net analyst actions over the past 30 days, and the latest earnings beat (within 63 sessions).
- **Signals and baseline:** a 20-session cooldown per ticker stops one event being counted many times. Each variant is compared against a random-entry baseline on the same stocks and against SPY.
- **Survivorship bias:** the default universe is today's stocks. Compare rows to each other, not to zero.

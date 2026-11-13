# Edge Analyst audit (5 Nov 2026, commit 685bf0b)

Scope: this repo only (`app/`, `quantscreen/`, `research/`, `results/`). Edge Chart Reader and Edge
Breakout aren't in this folder, so they aren't covered. No code was changed for this audit.

**Short version:** two things are well tested: the scan's trade plans, which are partly tested, and
the weekly bias, which has a modest in-sample edge. Almost everything else on screen is hand-built
rules or opinion that has never been checked against outcomes. Nothing records what happened after a
plan. The trade dashboard can still say BUY NOW on intraday setups, although the research in this
repo shows that intraday plans lose money after spreads.

---

## 1. Features, data sources and APIs

| Feature | Where | Data source | Delay | Fragility |
|---|---|---|---|---|
| Invest dashboard (bias, Phase 1/3, big money, levels, charts) | `app/pack.py build_pack` | Yahoo via yfinance: daily (max), 1h (60d), statements, info, earnings, analyst actions, options, holders | US stocks near real time; statements quarterly | yfinance is unofficial scraping. Company profile (`info`) is blocked from Render's IPs (statement fallback in `quality.safety_net`). Pinned to 1.2.0 |
| Trade dashboard (direction, plan, levels, VWAP, bias) | `quantscreen/daytrade.py` | Yahoo futures (NQ=F, ES=F, GC=F...) spliced with cash 5m/15m bars during US hours; FX `=X`; crypto `-USD` | CME futures 10-15 min; DAX/FTSE/VIX ~20 min; FX/crypto/US stocks near real time | Futures roll and basis; bad ticks (capped at 8x median range); the CFD price comes from a broker-price offset the user types in |
| Scan (trade and invest) | `quantscreen/scan.py`, `app/pack.py run_scan` | Same as above, plus 60d 15m, 730d 1h and max daily history for odds | Cached 1-3 min | 16 or 30 symbols x several Yahoo calls each, 4 threads, one retry. Throttling drops symbols ("Couldn't load") |
| Live status and live scan | `quantscreen/live.py`, `/api/live`, `/api/livescan` | Yahoo 1m bars (2 days) plus the quote in the same response | Memo 8 s; feed delays as above | Polls every 10-20 s per open page; one burst per scan |
| Order flow | `quantscreen/orderflow.py` | Yahoo 1m/5m bars; FX volume from CME currency futures; DAX/FTSE have no volume (price-range proxy) | As above | Estimated from candle shape, **not** tape or order-book data |
| Smart-money overlays (OB, FVG, liquidity, BOS/CHoCH) | `app/static/smc.js` | Chart bars already loaded | n/a | Pure heuristics in the browser |
| Screenshot reading | `app/static/ocr.js`, `/api/screen-text` | Tesseract in the browser, then the chosen AI | n/a | OCR errors on small fonts |
| AI chat | `app/ai.py`, `app/static/aiproviders.js` | Anthropic API (visitor's own key, or a server key if set), Gemini from the browser, Ollama on localhost | n/a | Outputs are opinion, see section 2 |
| Optional statement cross-checks | `quantscreen/providers.py` | Alpha Vantage / FMP if `ALPHAVANTAGE_API_KEY` / `FMP_API_KEY` are set | n/a | Not set on Render; FMP mapping unverified |
| Original backtest | `quantscreen/backtest.py`, `results/` | Yahoo daily | n/a | Event study, see section 2 |

Not in this repo: Alpaca, Trading 212, stockanalysis.com and any broker connection. Nothing places orders.

Cache: pickles in `.cache/` (daily max 15 min, intraday 1-3 min, statements 24 h, info 6 h) plus
in-memory caches in `app/pack.py`. On Render's free plan the disk and memory are wiped on every
deploy and sleep.

## 2. Every number shown to the user, and whether it is tested

"Tested" here means checked against real later outcomes in a results file in this repo.

| Number / label | How it's calculated | Tested against outcomes? |
|---|---|---|
| **Scan trade plans and "Tested edge" R** (`plans.py`, `scan.trade_card`) | One template per hold (e.g. 1 week: 20-bar breakout with weekly filter, stop 1 ATR, target 3R). Simulated one trade at a time, spread charged, gap fills, stop-first on ambiguous bars. The market's record is shrunk toward the all-markets figure (`SHRINK_N=40`); LONG/SHORT needs ≥ +0.03R | **Partly.** `research/plan_study.py`, 16 markets, 60/40 time split. Weaknesses: (a) the 40% hold-out was looked at to pick which hold "holds up", so it is no longer untouched; (b) 192 variants x 5 holds were tried and there's no multiple-testing correction; (c) no confidence intervals; (d) 15m/5m history is only 60 days; (e) the cost table is guessed, not your Trading 212 figures; (f) no overnight fees; (g) `SHRINK_N`, `MIN_EDGE_R` and the `holds_up` rule were set by judgement |
| Bias score -7..+7 per timeframe and weighted bias (`bias.py`, weights W 45 / D 25 / M 25 / 1H 5) | 7 hand-picked checks (EMAs, slope, MACD, RSI, swing structure) | **Partly, in-sample.** `research/bias_study.py`: 15m-4H no directional edge, weekly modest (+1.07 vs +0.61 ATR over 13 weeks). No costs, no hold-out. The weights were then set from this same data |
| Trade dashboard direction (LONG/SHORT/WAIT), entry zone, stop, TP1/TP2 (`daytrade.py`) | HTF/LTF bias, VWAP side, weekly filter; pullback or breakout plan; targets at levels 1.5-3R away | **In-sample only, before costs.** `research/rule_study.py`: about +0.03R per trade on 1H, 2 years, overlapping trades. `plan_study.py` found the comparable intraday plans **lose** 0.03-0.20R after spreads out-of-sample. The dashboard still shows these calls |
| Trade dashboard "odds" (`pack.trade_odds` → `scan.hit_odds`) | Every past bar with the same trend set-up on 15m, same stop/targets in ATR terms, 16-bar window | **No.** In-sample, overlapping signals (one move counted many times), no spread. This overstates the odds |
| Live call (BUY NOW / SELL NOW / WAIT / TAKE PROFIT / SETUP FAILED...) and confidence 0-100 (`live.js`) | Rules plus hand-added points (flow ±12, VWAP ±8, weekly ±8/-15, SMC ±8) starting from the in-sample odds | **No.** Hand weights; never tested as a whole |
| Scan setup score 0-100 / grade A-D | Hand-assigned points (trend 30, momentum 15, entry ready 25...) | **No.** Ranking no longer uses it for trade cards (edge first), but it's still displayed |
| Invest scan verdict (Definitive Buy / Conditional Buy / Sell / Avoid), short/medium/long term, `fund_w` weights | Framework rules: O'Glove FAIL means Avoid; RVOL, EMA alignment, downtrend veto; fundamentals weighted 0-65% by hold | **No.** The thresholds and weights are guesses |
| Invest "chance of profit" (`scan.hit_odds`, `pack.invest_odds`) | Same method as trade odds on daily bars, 5-52 bar windows | **No.** In-sample, overlapping, no costs |
| `BACKTEST_60D` (V6 63.5%, V8 65.8%, baseline 62.4%) | `results/backtest_summary.csv` event study, 2-60 day holds | Tested but gross (no costs) and in-sample. V6 vs baseline is about 1 point, which the study doesn't show is significant. Shown as context |
| O'Glove, Greenblatt ranks, valuation safety net (PEG, FCF yield) | Accounting rules from statements | **No** link to later returns tested |
| RVOL | Daily: volume / 50- or 20-day average. Intraday (`flow.intraday_flow`): projected with the median same-time-of-day cumulative share (correct method). Live (`live.rvol_now`): `frac ** 0.7` curve | Not tested. The live figure uses a rough curve rather than the time-of-day profile, so two RVOL numbers can disagree |
| Order-flow reads, delta, POC/value area, large prints | Close-location split of bar volume | **No.** An estimate, labelled as such |
| SMC zones | Heuristic detection | **No** |
| Big money (acc/dist days, volume footprints, holders) | Descriptive counts | **No** (descriptive, makes no prediction) |
| AI answers | The model reads the data pack. The prompt says "never invent prices, levels or figures", but the Ask-AI buttons ask "is it worth taking" and request a Strategy Verdict | **No.** Nothing stops the AI from giving its own odds |

## 3. Are plans and outcomes saved?

**No.** Plans exist only in server memory caches (`_TRADES`, `_SCANS`, minutes long) and in the
browser (`live.entered`, `scan.entered`), and they vanish on reload. Nothing records whether a plan
triggered, hit its stop or target, or what R it made. There is no database. Render's free plan has an
ephemeral disk, so a journal kept there would be wiped on every deploy and sleep. It needs either your
Mac (the local server) or persistent storage (Render disk, a paid add-on, or a hosted database).

## 4. Timeframes and markets with real data behind them

| Timeframe | History available (Yahoo) | Enough to test? |
|---|---|---|
| 1m | 7 days (fetched 2 days) | Live use only |
| 5m / 15m | 60 days | No: a few hundred trades at best, one market regime |
| 1h | 730 days | Borderline |
| Daily / weekly | Decades for indices and futures; stocks since listing | Yes |

Markets: 16 trade instruments (index futures / cash, gold, silver, oil, 3 FX pairs, BTC/ETH, QQQ,
SPY) and 30 large US stocks. Gaps:
- **Your US Tech 100 CFD is not the feed.** The site uses NQ futures and ^NDX cash, aligned by an offset to the broker price you type in. Spreads, overnight fees and the CFD's own quote aren't modelled.
- **Survivorship bias:** the 30-stock universe is today's winners (NVDA, PLTR...). Any test on it flatters results.
- No point-in-time index membership, no corporate-action check beyond Yahoo's adjusted prices.

## 5. Does reward-to-risk include costs?

| Place | Spread | Slippage | Overnight fees |
|---|---|---|---|
| Scan trade cards | Yes (`plans.COST`, guessed typical CFD spreads, not confirmed with Trading 212) | Bundled into the same guess | **No** |
| Trade dashboard R:R and odds | **No** | **No** | **No** |
| Invest levels, R:R and odds | **No** | **No** | n/a for shares; **No** for CFDs |
| Backtest (`results/`) | **No** | **No** | **No** |

The spread matters most on tight stops. On 15m, the spread alone turned roughly 0R before costs into
-0.2R after (`research/RESULTS.md`).

## 6. Secrets, security and failure risks

- **Keys:** your Anthropic and Gemini keys are stored in the browser's localStorage, sent per request in a header, and not stored or logged by the server. They are exposed if the page ever has an XSS bug; output is escaped with `esc()`, but there is no Content-Security-Policy. No keys in the repo; `.gitignore` covers `.access-password` but **not `.env`** (add it before Prompt 2).
- **Server key cost risk:** if `ANTHROPIC_API_KEY` is ever set on Render while `QS_PASSWORD` is empty, anyone on the internet can spend it. Neither is set now; the site is public by design.
- **Rate-limit bypass:** `limits.client_ip` trusts `cf-connecting-ip` / `x-forwarded-for` from the request, so a client can send a fake header and dodge the per-IP limits. That could hammer Yahoo from the server's IP and get it throttled for everyone.
- **No order-placing code exists**, so there is no live-trading risk today.
- **Failure risks:** Yahoo throttling or layout changes (single source); Render free tier sleeps (about 50 s cold start) and wipes the cache; in-memory state is per process; delayed feeds (gold, DAX) can make a live call wrong by 10-20 minutes; one large module (`scan.py`, 650 lines) mixes trade and invest logic; **no automated tests** for any trading logic.

---

## Gaps ranked by how much they could cost you

1. **The trade dashboard says BUY/SELL NOW on intraday setups that tested negative after spreads.** This is the screen you use for US100 CFD day trades, and its odds are in-sample, gross and double-counted. *Fix: Prompts 4-6 (only Approved setups produce a call); until then, show "untested" in place of odds.*
2. **No outcome journal.** You can't know the site's real win rate, or yours. *Prompt 3.*
3. **Costs aren't your costs.** No Trading 212 spreads, no overnight fees, and no costs at all on the dashboard or invest plans. *Prompt 2 cost table, used everywhere.*
4. **The scan's "tested edge" is weaker than it looks.** The hold-out was reused for selection, there's no multiple-testing correction and no confidence interval, and 15m history is 60 days. *Prompt 5.*
5. **Hand-weighted scores look precise:** setup score, live confidence, framework weights. *Prompt 4/5 test them, or remove them from rankings (Prompt 6).*
6. **Invest odds and universe:** in-sample, gross and survivorship-biased. *Prompts 2 and 4.*
7. **Data:** a single unofficial source, short intraday history, and feeds that don't match your CFD. *Prompt 2 (provider interface, QQQ labelled as proxy, quality report).*
8. **Inconsistent RVOL** (live curve vs time-of-day profile). *Prompt 2.*
9. **Security housekeeping:** `.env` not ignored, spoofable rate-limit IP, no CSP. Small fixes; can ride along with Prompt 2.

## Proposed modules, with the least rewriting

| Module | Build on | New |
|---|---|---|
| Data layer (Prompt 2) | `providers.YahooProvider` already wraps every fetch: lift it behind a `BarProvider` interface (`bars(symbol, tf, start, end)`) | `quantscreen/data/` with a local bar store (SQLite or Parquet, UTC + session label), `costs.yaml` replacing `plans.COST` (Trading 212 values marked unconfirmed), same-time-of-day RVOL (reuse the `intraday_flow` profile code), `DATA_QUALITY.md` report. Alpaca as a second provider if it's available in Ireland |
| Journal (Prompt 3) | `plans.simulate` already settles trades bar by bar, stop-first, with gaps | `quantscreen/journal.py` (SQLite, `data/journal.db`, gitignored); hooks in `run_scan`, `build_trade` and the AI "trade idea" to log every plan; a settle job; a manual-entry form and CSV import; a Journal page |
| Backtester (Prompt 4) | `plans.signals` / `plans.simulate` (completed bars, next-bar fill, costs, gaps, one at a time) | `setups/*.yaml` configs, a variant registry, overnight fees, buy-and-hold and random-entry baselines, per-trade CSVs, gross vs net side by side; first 70% only |
| Validation (Prompt 5) | `research/plan_study.py` split logic | `quantscreen/validate.py`: walk-forward, a one-shot hold-out ledger, bootstrap CI, Deflated Sharpe, PBO, stress tests; `VALIDATION.md`; a reviewer subagent |
| Scanner (Prompt 6) | Scan page UI, `livescan`, live card status | Approved-only list ranked by the lower CI bound, near-trigger conditions, earnings/event and correlation checks, "No trade" with near-misses, data age on each card |
| Schedule, paper, review (Prompts 7-9) | `live.py` for the watcher | A watcher script, scheduled tasks, a local paper simulator with a coded risk gate and kill switch, a PreToolUse hook, a weekly review report |

What I need from you before Prompt 2:
- Your Trading 212 spread at your usual times, and the overnight fee, for each market you trade (US Tech 100 at least).
- Whether Alpaca paper accounts are open to you in Ireland. If not, the plan is Yahoo plus a local simulator.
- Where the journal should live: your Mac (free; the local site at localhost:8000 records it) or the public site (needs a paid Render disk or a hosted database).

---

# Audit 2: website and emails (13 Nov 2026)

What was checked: every website API route the pages call, every view (Invest, Trade, Scan, Setups, Journal, Filings, Library,
PDF report), the live site on Render, the email schedule and its log (`data/email.log`), the alt-data refresh job, the journal's
measured results, and the test suite (201 passed).

## The main finding: what the journal says about profitability

The journal settles every plan the system shows from later bars, after estimated costs. 5 to 13 Nov 2026, forward (not a backtest),
756 settled system plans: **31% won, -0.31R average, -230R in all** (gross -0.16R before costs). By plan type:

| Plan | Trades | Won | Average | Total |
|---|---|---|---|---|
| Trade dashboard breakout (`dash.breakout`) | 344 | 26% | -0.42R | -146R |
| Trade dashboard pullback (`dash.pullback`) | 188 | 30% | -0.26R | -49R |
| Scan, hours, breakout | 197 | 40% | -0.17R | -33R |
| Scan, 1H trend continuation | 16 | 38% | +0.11R | too few |

No trades of the user's own are logged (every row is a plan the system showed and nobody marked as taken), so the journal can't yet
say how the user's own trading does. Unconfirmed cost estimates are used.

## Errors found and what was done

| # | Error | Evidence | Fix |
|---|---|---|---|
| 1 | Hourly emails arrived 20-60 minutes late, and some slots never ran (13 Nov: the 14:05 email went at 15:08; 13:05 never ran) | `data/email.log`; a hand-run build takes about 2 minutes | Journal database connections now use TCP keepalives and a 20 s network timeout, and a failed query makes later callers fail fast (`journal/db.py`). Before, a connection could hang for minutes when the network dropped ("SSL SYSCALL error: Operation timed out"). The launchd job is now `ProcessType Interactive`, so macOS doesn't throttle it. Each run logs "built in Ns" |
| 2 | An email that failed to send was lost (10 DNS failures in the log); the next try was an hour later | `socket.gaierror` tracebacks | `emails.send` retries for about 3 minutes; a wrong app password still fails at once |
| 3 | 1,660 "journal: couldn't log" lines in the email log | log | Printed once per 10 minutes per kind |
| 4 | Plans that couldn't be logged while the database was unreachable are not recorded, although the message says "Nothing is lost" | code | **Open.** Queuing and replaying them later would log them at the wrong time and price; the honest fix is a local queue that keeps the original time and price. Not done |
| 5 | Trade dashboard levels showed no measured record, while that plan type has lost money forward | journal | The plan card now shows "Measured record of this plan type" from the journal (n, won %, average R after costs, since when) and says to treat losing ones as context, not a signal (`app/pack.plan_record`, refreshed in the background every 10 minutes) |
| 6 | Typing an index, commodity or FX pair in Invest mode stopped at an error | `/api/analyze?ticker=US100` returns 400 | It now opens in Trade mode automatically |
| 7 | An unknown symbol said "Too Many Requests" | `/api/trade?symbol=XYZNOTREAL` | Now says Yahoo returned no data: check the symbol or try again in a minute (still retried as a possible rate limit) |
| 8 | (fixed earlier today) Email cards built from yesterday's bars (TSLA long at 08:28-15:17 while it fell at the open); levels not re-checked at sending | log, replay | Freshness gate, live price check, sent-card tracker, evidence-only sending (see CLAUDE.md) |
| 9 | Alt-data refresh's last run couldn't push (GitHub timed out) | `data/altdata_refresh.log` | No change: the commit was pushed later; the job retries Monday and Thursday |

Checked and working: all website routes return 200 in normal use; the Download PDF report (Invest and Trade); the live site runs the
latest commit; Filings, Library, Setups and Journal views load; scan ranking puts measured edge first by design.

Known limits (not errors): Yahoo futures are about 10 minutes delayed (the site and email cards say so); Yahoo data is unofficial;
GER40 volume is a DAX ETF proxy; costs are unconfirmed estimates.

## Most useful next steps, ranked

1. **Log your own Trading 212 trades** (Journal, Import, `t212` format). Today nothing says how your own entries do, so nothing can
   say what to change.
2. **Confirm your costs** in `data/costs.csv` (the spreads you pasted earlier): every R figure depends on them.
3. **Keep evidence-only sending on**, and judge the two allowed groups only on the sent-card tracker and the forward tests at 30+ and
   100 trades, not on their in-sample figures.
4. Treat the Trade dashboard's levels as context: both plan types have lost money forward.

# Edge Analyst: Phase 0 audit (19 Nov 2026, commit 05a9ca1)

Read-only. No code was changed for this audit. It builds on the earlier audits in the root `AUDIT.md`
(5 Nov: features, tested vs untested numbers; 13 Nov "Audit 2": website and email errors fixed).

## The short version

1. **There isn't one decision engine; there are five, and they can disagree.** The Trade dashboard's
   direction (`daytrade.trade_pack`), the scan card (`scan.trade_card`), the live "BUY NOW / SELL NOW" call
   computed in your browser (`app/static/live.js`), the email rules (`notify/confluence_v2.py`, `_v3.py`) and
   the backtested setups (`setups/*.json`, `bt/rules.py`) each decide LONG / SHORT / WAIT their own way. The
   AI is a sixth: its prompt asks it for a Strategy Verdict and its own trade plan. This is the biggest
   structural problem, and Phase 2 of your brief is the right fix.
2. **Nothing currently has a proven edge after costs.** Out-of-sample validation (`VALIDATION.md`, holdout
   read once on 5 Nov) approved no setup. The journal's forward record of the Trade dashboard's own plans,
   5-13 Nov 2026: breakout plans 344 trades, 26% won, -0.42R; pullback plans 188 trades, 30% won, -0.26R
   (after estimated costs, forward). Yet the dashboard's live card still says "BUY NOW" and quotes an
   in-sample "History of this plan here: 37% profitable (643 past setups)" with no in-sample label.
3. **Calls use the candle that is still forming,** stale data only adds a note (it doesn't downgrade the
   call), and the dashboard's reward-to-risk ignores costs. These three are the cheapest high-value fixes.
4. **A lot of your brief already exists** (data layer, journal with automatic settlement, backtester with
   costs, pre-registered validation with a one-shot holdout, forward tests, sent-card tracking). The upgrade
   should reuse it, not rebuild it: see "Your brief vs what exists" at the end.

---

## 1. Architecture map

**Stack:** Python 3.11 on Render (3.9 on the Mac), FastAPI + uvicorn, pandas/numpy, yfinance 1.2.0 for all
market data, psycopg for the online journal (Neon Postgres), SQLite for local stores. Front end: one HTML page
(`app/static/index.html`) and plain JavaScript modules, lightweight-charts 4.1.3 (unpkg), marked + DOMPurify
(jsDelivr), tesseract.js 5.1.1 (jsDelivr, screenshots), jsPDF + autotable (cdnjs, PDF reports). Emails run
in GitHub Actions; scheduled Claude tasks and the alt-data refresh run on the Mac.

### Pages (one single-page app)

| Page | Front end | API | Server code |
|---|---|---|---|
| Invest dashboard | `app.js` `renderPack`, `insights.js` (colour ratings), `live.js`, `orderflow.js`, `smc.js`, `report.js` | `/api/analyze`, `/api/live`, `/api/orderflow`, `/api/eventrisk` | `app/pack.py build_pack` → `bias.multi_timeframe`, `quality.phase1`, `flow.phase3`, `bigmoney.big_money`, `screener.trade_levels`, `pack.invest_odds` |
| Trade dashboard | `trade.js renderTrade`, `live.js`, `orderflow.js`, `smc.js`, `report.js` | `/api/trade`, `/api/live`, `/api/orderflow`, `/api/eventrisk` | `app/pack.py build_trade` → `daytrade.trade_pack`, `pack.trade_odds` (→ `scan.hit_odds`), `pack.plan_record` |
| Scan | `scan.js` | `/api/scan` (streamed NDJSON), `/api/livescan` | `pack.run_scan` → `scan.trade_card` / `scan.invest_card`, `scan.rank`; `live.live_tick` |
| Setups | `setups.js` | `/api/setups` | `pack.build_setups` → `bt.scanner` (pre-registered setups, near-misses, verdict from `VALIDATION.md`) |
| Journal | `journal.js`, `ocr.js` | `/api/journal`, `/api/journal/*` | `quantscreen/journal/` (`db`, `log`, `settle`, `stats`, `explain`, `importers`), `app/trade_extract.py` |
| Filings | `filings.js` | `/api/altdata`, `/api/eventrisk` | `quantscreen/altdata/` (`calendar`, `store`, `snapshot`) |
| Library | `library.js` | `/api/library`, `/api/library/trade` | `bt/library.py` output in `backtests/library/` |
| AI chat | `app.js sendChat`, `aiproviders.js` (Gemini / local in the browser) | `/api/session`, `/api/chat`, `/api/screen-text` | `app/ai.py` (Claude), prompts in the same file |
| Status, login | | `/api/status`, `/login`, `/api/markets` | `app/server.py`, `app/auth.py`, `app/limits.py` |

### Where data is fetched

| Data | Fetch | Cache |
|---|---|---|
| Daily bars (max history), 1h (730 d), 15m (60 d), 5m (5 d), 1m (2 d) | `providers.YahooProvider.prices` (all website code) | pickles in `.cache/` (daily 15 min, intraday 1-3 min, 5m and below 1 min) + in-memory pack caches (`pack._TRADES` 45 s, scans 1-3 min) |
| Futures for indices / commodities (NQ=F, ES=F, GC=F, CL=F...) | `daytrade._prices`, spliced with cash bars | same |
| Statements, info, earnings, analyst actions, options, holders | `YahooProvider` methods, `quality.py`, `flow.py`, `bigmoney.py` | 6-24 h |
| Research / backtest bars | `quantscreen/data/` (`BarProvider`: `yahoo`, `alpaca` when paper keys exist) → `data/bars.db` | SQLite store |
| Event calendar, insider / congress / contracts | `quantscreen/altdata/` → `data/altdata.db` (Mac); Render reads `backtests/altdata/snapshot.json` | refreshed Mon/Thu on the Mac |
| Forex Factory calendar | `altdata/forexfactory.py` (faireconomy feed) | 1 h |

The website does **not** use the `BarProvider` data layer; it calls Yahoo directly. Only research, the
backtester and the forward tests use `quantscreen/data/`.

---

## 2. Indicator inventory

Grouped by what they actually measure (this grouping matters for section 4, problem 5).

| Group | Indicator / level / score | Parameters | Timeframes | File / function | Feeds |
|---|---|---|---|---|---|
| Trend | Price vs EMA21; EMA8 > EMA21; EMA21 > EMA50; EMA21 slope over 5 bars (±0.2%) | 8 / 21 / 50 | 5m, 15m, 1H, 4H, D, W, M | `bias.score_frame` | Bias score (5 of its 7 points) |
| Trend | Swing structure (HH+HL / LH+LL) | pivots k=3 each side, confirmed | same | `bias._swings`, `score_frame` | Bias score (1 point) |
| Momentum | MACD histogram sign | 12 / 26 / 9 | same | `score_frame` | Bias score (1 point) |
| Momentum | RSI regime | 14; >55 bull, <45 bear | same | `score_frame` | Bias score (1 point) |
| Momentum | Stochastic RSI %K/%D turn from extreme | 14 / 14 / 3 / 3 | 1H (emails) | `notify/confluence.stoch_rsi`, `stoch_turn` | Email direction signal |
| Trend | EMA 8/21/50 stack | | 1H | `notify/confluence_v2.ema_stack` | Email direction signal |
| Trend | 4H bias (structure + EMA21/50) | | 4H from 1H | `notify/confluence_v3.bias4` | Email step 2 |
| Trend | Weighted bias across timeframes | Invest: W 45 / D 25 / M 25 / 1H 5. Trade HTF: 4H 35 / 1H 35 / D 30; LTF: mean(5m, 15m) | | `bias.multi_timeframe`, `daytrade.TF_WEIGHTS_HTF` | Dashboard direction |
| Trend | Scan trend per horizon | e.g. hours: 1H .35 / 4H .35 / D .3 | | `scan.TRADE_HORIZONS`, `scan._trend` | Scan side and score |
| Volatility | ATR | 14 (simple mean of TR in `flow`, EWM elsewhere) | 15m, 1H, D | `daytrade._atr`, `scan._atr`, `flow.daily_indicators` | Stops, targets, distances |
| Volatility | Today's range vs daily ATR; stretch vs VWAP in ATR(15m) | >0.9 and >2 ATR notes | | `daytrade.trade_pack` | Notes only |
| Volume / flow | VWAP (session or 09:30 ET anchor) | | 5m | `daytrade._vwap` | Direction (price ≥ VWAP), entry zone |
| Volume / flow | RVOL, three versions | daily vs 20/50-d avg; intraday projected with `frac ** 0.7`; same time of day over 20 sessions | D, 15m | `flow.daily_indicators`, `scan._tech` (line 471), `data/rvol.rvol_now` | Invest verdict, scan, `rvol_projected` |
| Volume / flow | Estimated buy/sell split (close location, tick rule for flat bars), delta, cumulative delta, POC / value area, "large prints" | | 1m, 5m | `orderflow.order_flow`, `flow._signed_volume`, `live._flow` | Order-flow card, live call ±12 confidence |
| Volume / flow | CMF 20, up/down volume 20, acc/dist days (25), volume footprints (60 bars) | | D | `flow.daily_indicators`, `bigmoney` | "Big money" card, invest verdict |
| Volume / flow | Volume spike, sweep-bar RVOL | spike vs recent base | 1H | `confluence_v2/_v3` | Email step / direction |
| Structure / levels | PDH / PDL / PDC, today high / low / open, ONH / ONL, 15-min opening range, pivots P / R1 / S1 / R2 / S2, prior week high / low | | | `daytrade.trade_pack` | Targets, breakout triggers |
| Structure / levels | Swing high/low (last 12 bars of 15m) | | 15m | `daytrade.trade_pack` | Pullback stop |
| Structure / levels | Order blocks, FVG, IFVG, liquidity pools (equal highs/lows), sweeps, BOS / CHoCH, equilibrium | mechanical rules | any | **twice**: `app/static/smc.js` (browser) and `notify/smc.py` + `confluence_v3._sweeps` (Python) | Chart overlays, live call ±8, emails |
| Structure / levels | SMT divergence vs a partner market | | 1H | `confluence.smt` | Email extra |
| Catalysts | Earnings date, macro calendar (CPI, NFP, FOMC, PCE...), Forex Factory high/medium impact | 14 d (site), 3 d (emails) | | `altdata/calendar.event_risk`, `forexfactory` | Event-risk card and email text **only, never the call** |
| Fundamentals | O'Glove earnings quality, Greenblatt magic formula, safety net (PEG, FCF yield), FCF vs net income 3y, ROIC | | quarterly | `quality.phase1` | Invest verdict (fundamentals weighted 0-65% by hold) |
| Fundamentals / flow | Options positioning, 13F holder changes, insider transactions, estimate revisions | | | `flow.options_positioning`, `bigmoney.holders`, `flow.estimate_momentum` | Big-money card, invest score |
| Scores | Scan score 0-100 / grade A-D | hand points: trend 30, momentum 15, entry 25 now / 15 pending, weekly ±10/15, late -8, stale -5, edge ±20 | | `scan.trade_card`, `scan._score_invest` | Display, email step 6 (score ≥ 30) |
| Scores | Live call and confidence 0-100 | start 20 + (p_profit - 30) or 40; flow ±12, VWAP ±8, HTF +6, weekly +8/-15, SMC ±8 | 1m | `app/static/live.js` | Live card (BUY NOW / SELL NOW / WAIT / TAKE PROFIT / MISSED) |
| Scores | Dashboard "odds" | every past bar with the same plan geometry, 16-bar window | 15m (60 d) | `pack.trade_odds` → `scan.hit_odds` | Live card "History of this plan here" |

---

## 3. How a call is produced today

### Trade dashboard (`daytrade.trade_pack`): your main screen for US Tech 100 and Nasdaq stocks

1. Fetch cash 5m / 15m / 1h / daily; for indices and commodities also the futures, shifted by the basis
   (`_basis`). If you typed a Trading 212 price, shift everything by that offset.
2. Score 7 timeframes with `bias.score_frame` (7 checks each, normalised to -7..+7). **Bars include the
   candle still forming** (daily, weekly and monthly included).
3. `htf = 0.35·4H + 0.35·1H + 0.30·Daily`; `ltf = (15m + 5m) / 2`; `wk = Weekly`.
4. Decision table (thresholds ±2 never tested as a set):
   - **LONG** if htf ≥ 2, ltf ≥ 0, price ≥ VWAP and wk > -2: pullback plan into VWAP / EMA21(15m).
   - **SHORT**: the mirror.
   - **WAIT** otherwise, with a breakout trigger plan (and an opposite "alt" plan).
5. `build_plan`: pullback stop = below min(12-bar swing low, zone - 0.5 ATR) - 0.1 ATR, clamped to 0.75-3
   ATR(15m); breakout stop = **fixed 1.1 ATR**. TP1 = first level 1.5-3R away, **else exactly 2R** (so R:R
   shows 2.0 even with no level there); TP2 = next level ≥ 2.5R, else 3R+. No costs in R:R.
6. Notes only (the call doesn't change): range used > 90% of daily ATR, stretch > 2 ATR from VWAP, **data
   older than 20 minutes**.
7. In the browser, `live.js` turns this into BUY NOW / SELL NOW / WAIT / TAKE PROFIT / MISSED every 10 s from
   1m bars and adds the hand-weighted confidence.

### Scan (`scan.trade_card`)
Side from the horizon's weighted trend; plan from the horizon's template (`plans.TEMPLATES`: "hours" =
breakout, 2 ATR stop, 3R; "day" same; "week" breakout, 1 ATR, 3R). `market_edge` measures that template on the
market's history after spreads, shrunk toward the pooled figure (`SHRINK_N=40`); LONG/SHORT needs edge ≥
`MIN_EDGE_R = 0.03R` and the pooled plan to have held up, else WAIT or NO EDGE. Ranking: edge first, then
readiness, then score.

### Invest (`scan._score_invest`, `pack.build_pack`)
Framework rules: O'Glove FAIL → Avoid; RVOL, EMA alignment, downtrend veto; fundamentals weighted by hold.
Verdicts Definitive Buy / Conditional Buy / Sell / Avoid. Thresholds and weights are judgement, untested.

### Emails, setups, AI
Emails: v3 / v2 rule sets plus the evidence-only gate (only groups with positive in-sample results; today v3 on
agricultural, v2 on index futures, both inside their error margins). Setups page: pre-registered setups with
the validation verdict (nothing Approved). AI: receives the data pack and is asked for a **Strategy Verdict**
and a **Trade Plan with entry, stop and targets** (`app/ai.py`, framework prompt); the evidence rules forbid
invented odds but not invented levels.

---

## 4. Problems, ranked by how much they could cost you

| # | Problem | Evidence | Cost to you |
|---|---|---|---|
| 1 | **The Trade dashboard issues BUY NOW / SELL NOW on plans that have lost money forward.** | Journal 5-13 Nov: `dash.breakout` 344 trades, 26% won, -0.42R; `dash.pullback` 188, 30%, -0.26R (after estimated costs, forward). The plan card now shows this record (since 13 Nov), but the live card above it still says BUY NOW with in-sample "37% profitable (643 past setups)" and a confidence bar | Direct losses if followed |
| 2 | **Five decision engines + the AI can disagree** | Dashboard, scan card, `live.js` call, email v2/v3, setups; the AI writes its own verdict and levels | Contradictory calls; no single thing to measure |
| 3 | **Signals use the forming candle** | `trade_pack` scores frames whose last bar is still open, including today's daily, this week and this month; swing low uses the open 15m bar; `scan.trade_card` uses the same series; `live.js` acts on 1m ticks. The emails and backtests use completed bars only (tested) | Calls flip within a bar (repaint); backtests don't describe what the dashboard does |
| 4 | **In-sample, overlapping "odds" shown as history** | `pack.trade_odds` → `scan.hit_odds`: every past 15m bar with the same geometry, 60 days, overlapping windows, no spread. Shown as "History of this plan here: X% profitable (N past setups)" with no "in-sample" label; also seeds the live confidence | Overstated confidence (and breaks the house evidence rule) |
| 5 | **Correlated indicators stacked as separate votes** | `score_frame`: 5 of 7 points are trend (price vs EMA, two EMA stacks, slope, structure) and 2 momentum (MACD, RSI) that are themselves derived from the same closes. Scan score and live confidence add more overlapping points | "Strong" readings that are one fact counted many times |
| 6 | **Stale data only produces a note** | `trade_pack` adds "Latest bar is N minutes old" after 20 min but keeps LONG/SHORT; futures on Yahoo are ~10 min late (CME), DAX/FTSE ~20 min. Emails do have freshness and live-price gates (13 Nov) | Entering on levels that have already moved |
| 7 | **Costs missing from the dashboard's R:R; fake 2R targets** | `build_plan` R:R uses raw prices; TP1 defaults to exactly 2R when no level is in range. Costs are in `data/costs.csv` (mostly `confirmed=false`) but only the scan, journal and backtests use them | Tight 15m stops: spread alone turned ~0R into -0.2R in research |
| 8 | **No hard "no trade" rules for events, the open or R:R** | The event calendar is displayed but never blocks a call; no first-minutes-after-open rule; no minimum R:R; no earnings-in-hold block | Avoidable losses around CPI / FOMC / earnings |
| 9 | **The AI decides, and can invent levels** | `app/ai.py` framework prompt asks for a Strategy Verdict and a full Trade Plan; the evidence rules stop invented odds only | Levels nobody tested, presented confidently |
| 10 | **Hand-weighted numbers look like measurements** | Live confidence 0-100, scan score/grade, invest verdict weights, bias weights (set from in-sample data), `SHRINK_N`, `MIN_EDGE_R`, thresholds ±2 / 55-45 RSI / 0.2% slope | False precision |
| 11 | **Three RVOL calculations** | `scan._tech` (`frac ** 0.7` curve), `flow.intraday_flow` (time-of-day profile), `data/rvol.rvol_now` (same time of day, 20 sessions) | Two screens can show different RVOL for the same moment |
| 12 | **SMC computed twice** | `smc.js` (browser, chart and live call) and `notify/smc.py` + `confluence_v3` (Python, emails). Definitions are mechanical and non-repainting once a pivot is confirmed, but the two versions aren't tested against each other | An order block on the chart may not be the one the email used |
| 13 | **"Order flow" and "big money" overclaim** | All from Yahoo OHLCV: buy/sell split by close location, not the tape or Level 2. "Large prints" are large-volume bars, not block trades. 13F is quarterly and 45 days late. Labels say "estimated" in places, but the card titles don't | Reads that look like institutional data but aren't |
| 14 | **Render free tier: cold starts** | Your test: 503 for 40 s+; 5 Nov audit: ~50 s. Today's first scan after a restart: 52 s; warm scan 1 s. In-memory caches are lost on every sleep | Missed entries at the open |
| 15 | **Calls made on the public site aren't logged** | `journal.autolog()` is on only on the Mac; the Render site doesn't log what it shows you. The plan record comes from Mac-logged plans | The scorecard misses calls you actually saw |
| 16 | **Third-party scripts without SRI, no CSP** | `index.html`: lightweight-charts (unpkg), marked, DOMPurify (jsDelivr) have no `integrity`; tesseract.js and jsPDF load dynamically; no Content-Security-Policy header. Your AI key is in `localStorage` (`qs_ak`) | A compromised CDN file could read your key |
| 17 | **Timezones mixed** | Server stores UTC; the dashboard computes sessions in ET; event times shown in ET; emails in UK time; your clock is Dublin (same offset as UK all year, so no error, but three conventions on screen) | Confusion near the open and around DST changes (US and EU switch on different dates in March / Oct-Nov) |
| 18 | **15m history is 60 days on Yahoo** | 2-3 years of 15m (your brief) is impossible from Yahoo; 1h is 730 days | Intraday setups can't reach 100+ out-of-sample trades on QQQ alone |
| 19 | **Survivorship bias in the stock universe** | Today's Nasdaq-100 members, back to 1980; `VALIDATION.md` caps stocks at Watch for this reason | Stock results flattered |

Setups in `/api/setups` (all pre-registered in `setups/`, backtested on development data, holdout read once on
5 Nov): `daily_pullback_uptrend`, `tight_base_breakout`, `orb_15m`, `orb_1h`, `stochrsi_vol_15m`, `stochrsi_vol_1h`,
`failed_breakout_15m/1h`, `vwap_pullback_15m/1h`, `edge_breakout_score` (untestable), `weekly_momentum_rotation`
(top-momentum Nasdaq-100 stocks rotated weekly vs QQQ: holdout +0.44% a week over 428 weeks, CI +0.16 to +0.74,
but PBO 0.86 and survivorship-biased, so **Watch**). None is Approved; the email confluence rules and event
setups are in-sample or forward-testing only.

Bugs and error handling found in the 13 Nov audit are fixed (AUDIT.md, Audit 2). Still open: plans shown while
the journal database is unreachable aren't recorded; the Mac-side jobs (alt-data refresh, scheduled Claude
tasks) only run while the Mac is awake.

## 5. Latency (live site, 19 Nov 2026 ~20:30 UK)

The site was already awake, so this is "first call to an uncached symbol" vs "repeat". A true cold start
(Render free plan, asleep after 15 minutes idle) adds ~40-50 s to the first request of any kind.

| Endpoint | First call | Repeat |
|---|---|---|
| `/` , `/api/status` | 0.2 s | 0.2 s |
| `/api/trade?symbol=QQQ` | 2.1 s | 0.5 s |
| `/api/trade?symbol=US100` | 4.7 s | 0.5 s |
| `/api/analyze?ticker=NVDA` | 2.2 s | 0.9 s |
| `/api/live` (US100) | 0.6 s | 0.6 s |
| `/api/orderflow` (US100) | 0.7 s | 0.2 s |
| `/api/livescan` (3 symbols) | 4.6 s | 0.4 s |
| `/api/eventrisk`, `/api/altdata`, `/api/setups`, `/api/library` | 0.2-0.6 s | 0.2-0.6 s |
| `/api/scan` (trade, hours) | **52 s** | 1 s |

So warm, everything except a fresh scan answers within 5 s; the pain is the cold start and the first scan.
Render's always-on plan (Starter, about $7 a month) removes the sleep; a GitHub Actions or Render cron "warm-up"
ping before the London and New York opens is the free half-measure.

## 6. What is genuinely good, and should be kept

- **The evidence discipline:** pre-registered setups, a variant registry, development/holdout split read once,
  bootstrap CIs, Deflated Sharpe, PBO, costs doubled, survivorship caps (`bt/validate.py`, `VALIDATION.md`). This
  is the "measured edge" machinery your brief asks for, already built and honest.
- **The journal settles every plan automatically** from later bars with the same rules as the backtester (tested
  to match), and the forward tests are pre-registered and hash-pinned. Phase 4's scorecard can sit on this.
- **Backtest engine semantics:** completed bars, next-bar fills, stop first, gap fills, costs in R.
- **The data layer** (`quantscreen/data/`: provider interface, UTC session-labelled bars, quality report,
  time-of-day RVOL, one cost table). The website just doesn't use it yet.
- **Futures/cash splicing with a basis shift and Trading 212 price alignment** for index CFDs.
- **The weekly-trend filter** on the dashboard: the one reading that held up in research.
- **Event calendar by public date** (no look-ahead on filings), Forex Factory feed.
- **Emails' accuracy gates** (freshness, live price re-check, evidence-only, sent-card tracking).

---

## Your brief vs what exists: what to reuse, and where I'd change the plan

| Brief | Already here | Gap |
|---|---|---|
| Phase 1 data providers, freshness, closed candles | `quantscreen/data/` (Yahoo + Alpaca interface, bar store, quality report, costs table); email freshness gates | The website doesn't use it; no freshness badge or stale downgrade on the dashboard; forming candles in the live engine; no market-context feed (VIX, DXY, 10y, sector ETF) |
| Phase 2 decision engine | Pieces in five places | One deterministic engine, factor groups, hard rules, Decision Card, position management: **all new** |
| Phase 3 backtester + validation | `bt/` engine, rules, validate (bootstrap, DSR, PBO), registry | Must replay the *new* engine's exact code; walk-forward; calibration of grades; Monte Carlo |
| Phase 3B replay (`as_of`), improve loop | Forward tests, library | `as_of` on the live endpoints and a look-ahead guard: new. The holdout was used on 5 Nov: a new holdout needs data the old studies never saw (after 5 Nov 2026), or a pre-registered fresh split |
| Phase 4 live tracking | Journal + settle + stats + plan record; email sent-card tracker | Log Decision Cards (not today's plans), website logging, drift auto-downgrade |
| Phase 5 risk module | Position sizer on the dashboard | Daily loss lockout, correlation cap, settings page |
| Phase 6 scanner by edge | Scan ranks by measured edge first | Only engine-valid setups; schedule; alerts (emails already run in GitHub Actions) |
| Phase 7 journal | Journal, screenshots, AI screenshot extraction, imports | Link to Decision Cards, mistake tags, execution vs system |
| Phase 8 AI explains only | Evidence rules in the prompt | Remove the AI's verdict and trade plan; JSON outputs; "second opinion" box |
| Phase 9 UI, tests, CSP | 201 tests (trading logic covered for the backtester, journal, emails) | Decision Card first, SRI/CSP, indicator unit tests vs known values |

Where I'd push back, before Phase 1:

1. **"Optimise weights with the backtest"**: with nothing yet showing an out-of-sample edge, tuning factor weights
   on the same data is how the existing in-sample "edges" were produced. I'd start the engine with equal group
   weights, freeze them, and let only the pre-registered improve loop change them on unseen data.
2. **2-3 years of 15m data** needs a different provider. Alpaca's free plan (IEX feed) has years of minute bars
   for US stocks and ETFs (QQQ, BE), not for the NDX index or crude futures; you'd need to confirm you can open an
   Alpaca paper account from Ireland. Polygon's free tier is limited to 2 years and 5 requests a minute.
3. **Win probability on cards** only where a measured, out-of-sample figure exists; today that means every card says
   "untested" or AVOID. That's the honest answer, and it will look sparse at first.
4. **Render:** the free tier can't meet "warm within 3 s at the open". Either the Starter plan, or move the always-on
   jobs (scan schedule, tracking) to GitHub Actions as the emails already are.

Decisions I need from you before Phase 1:
- Alpaca: can you open a free paper account (Ireland)? It decides the intraday data source.
- Render: upgrade to an always-on plan, or stay free with a warm-up ping?
- Should the Trade dashboard's live BUY NOW / SELL NOW be switched to WAIT now (a small change) while the engine is
  rebuilt, given its forward record?

## Live review, Fri 20 Nov 2026 ~10:55 ET (QQQ 628.94, VIX 28.4): the nine findings and what changed

| # | Finding | Cause found | Fix |
|---|---------|-------------|-----|
| 1 | `/api/trade` legacy plan SHORT while the engine said WAIT | the dashboard still drew `daytrade.trade_pack`'s own plan | `app/pack.subordinate_legacy`: `plan`, `direction`, `why` now come from the Decision Card (levels moved by the Trading 212 offset); `alt_plan`, `odds`, `record` removed; the live call says PAPER BUY / PAPER SELL, never BUY NOW, when the card says WAIT; legacy dashboard plans are no longer journal-logged |
| 2 | Targets unreachable intraday (TP1 2R = 1.4 daily ATR) | that was the legacy plan; the engine had no room check | engine v2 `rules.room_to_target`: WAIT when target 1 is beyond the day's remaining expected range (daily ATR less the range done); target 2 cut to that range. MFE/MAE-based stops and targets: Phase 2 |
| 3 | Move under the opening-range low undetected | setups only existed on their exact trigger bar | engine v2 setup state (armed / triggered / in-play / expired, `setups.follow`), re-entries as `<id>_reentry` (untested, paper), armed if/then plans on every card. Replay of 10:55 ET: ORB short from 10:15 in play, re-entry on a retest of 632.23, WAIT for room |
| 4 | 18 confluences, ~1 piece of information | one line per indicator; bias grid repeated EMA checks on 7 timeframes | one line per factor group with "n of m readings, one piece of information"; bias readings shared by 3+ timeframes shown once. The real test is the Phase 3 factor audit |
| 5 | Flip at 630.00 with price 628.94 | `_flip_none` used the nearest named level, round numbers included | `_flip_structural`: reclaim of VWAP / opening range / last 15m swing, at least half a 15m ATR away, then a higher low (lower high) |
| 6 | RVOL 10.82 on QQQ | not the formula: Yahoo sent the website (Render) 15m bars of 75-137M shares (QQQ's whole day is ~50-80M); the Mac got ~5M for the same bars, same yfinance 1.2.0 | `data/integrity.clean_intraday_volume` on every Yahoo intraday download (bar > 6x its time-of-day median and > 2.5x the largest of the previous 20 sessions); RVOL is shown as unknown on a day that needed repairs. Tests: slots, bar size, closed bars, bad prints, real surges kept |
| 7 | Intraday setups never validated; `odds` undocumented | `odds` was `scan.hit_odds` on the old plan's ATR multiples over the last 60 days: in-sample, overlapping, before costs | removed from the trade and invest packs. Intraday validation: Phases 1, 2 and 6 |
| 8 | Missing NVDA data shown as FAIL; T2 +78% | O'Glove 3-year sums treated a missing year as 0; T2 = 52-week high | missing statements make a check UNKNOWN (verdict UNKNOWN when nothing could be checked); `integrity.check_quote` lists null fields and price jumps on the card; invest T2 capped at the stock's 75th-percentile 40-session gain, engine invest T1 at the median. NVDA's FAIL on 20 Nov is real (three severe flags from full statements) |
| 9 | `/api/trade` 37 s, `/api/analyze` 41 s | cold downloads in series; Render sleeping | the snapshot fetches timeframes and 15 context markets in parallel; `build_trade` builds pack, card and backdrop side by side; the server keeps US100, QQQ, US500, gold, oil and GER40 warm every 4 min and pings itself on Render, weekdays 07:00-21:15 UTC. Local: cold 11.8 s, warm 0.05 s |

Not changed: the Scan page still uses the older scanner's cards (`scan.py`); Phase 5's universe ranking replaces it.

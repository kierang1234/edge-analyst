# Step 0 audit: the trading-system briefs (7 Dec 2026)

This answers the two briefs pasted on 7 Dec 2026: the "automated trading system" one (Oracle / Scout / Risk / Trader / Watchdog) and
the "advisory strategy library" one (strategies A–S). Nothing has been built yet. The strategy rules, data plan and test protocol are in
`docs/STRATEGY_LIBRARY.md`. (`STRATEGIES.md` in the root is already taken: the strategy book job rewrites it every week.)

## 0. The one decision you need to make

The two briefs disagree on a basic point:

| | Brief 1 (automated) | Brief 2 (advisory) | House rule (CLAUDE.md) |
|---|---|---|---|
| Who places orders | the bot, demo by default, live with `LIVE_TRADING=true` plus a typed confirmation | you, always; "never write any order-placing code" | "Paper trading only. Never place, or write code that places, real-money orders." |

So the live mode in Brief 1 can't be built under the house rules. My plan follows **Brief 2 (advisory)**. Everything else in Brief 1
fits inside it: Oracle = the backtests, Scout = the scanner, Risk = a risk *advisor* that warns, Watchdog and the dashboard.

Brief 1's Trader could also not work the way it's written:
- Trading 212's API doesn't cover CFD accounts at all, and US Tech 100 is a CFD there (section 2).
- Paper execution already exists here as a simulator (virtual trades, settled bar by bar).

**Option to decide:** if you still want automatic *paper* orders on a real broker's demo account, the only fit is the Alpaca paper account
you already have keys for. It covers US stocks and ETFs only: no CFDs, no indices, no commodities. Say if you want that added as Phase 3b.
Otherwise: no execution code at all.

## 1. What exists today (and what the new system reuses)

**Stack**
- Python 3 library in `quantscreen/`.
- FastAPI site in `app/`, a single page in `app/static/`: terminal theme, one bundled script, installable as an app.
- About 660 tests (`pytest tests -q`, no network).

**Deployment**
- The site runs on Render's free plan (512 MB, sleeps after 15 minutes idle). Deploys are manual (`python -m app.deploy`).
- All scheduled work runs in GitHub Actions (the repo is public, so the minutes are free):
  - 15-minute scan (`scan.yml`)
  - hourly emails (`emails.yml`)
  - 5-minute news (`news.yml`)
  - nightly book and research job (`book.yml`)
  - weekly edge / walk-forward jobs
- Two watchdogs start runs that GitHub's own timer skips: `app/dispatch.py` on Render, and a Mac launchd job.

**Data already wired in**

| Feed | What | History | Limits |
|---|---|---|---|
| Yahoo (yfinance) | stocks, indices, futures, FX, VIX, DXY, ^TNX: 1m / 15m / 1h / 1d | 1m about 7–30 days, 15m 60 days, 1h about 2 years, daily decades | ~15 min delayed; unofficial; sends bad volume now and then (cleaned) |
| Alpaca SIP (free paper keys) | US stocks / ETFs, 1m–1d | 1m from 2016 (QQQ SPY DIA IWM GLD SLV USO UNG + Nasdaq-100 stored) | latest 15 min withheld; IEX feed real time but ~2–3% of volume |
| SEC EDGAR | Form 4 insiders (by FILING date), 8-K items, 13D, XBRL company facts | 2006 on | contact e-mail in the User-Agent, ~4 req/s |
| House PTRs, USAspending | congress trades, government contracts | 2014 on / 2 years refreshed | public date stored |
| BLS, BEA, Census, Fed, Yahoo | economic and earnings *dates* | years | dates only, no consensus |
| Forex Factory feed (nfs.faireconomy.media) | this week's events with forecast | this week only | nothing older |
| FINRA | daily short-sale volume (CNMS) | Aug 2018 on | not short interest |
| News RSS (SEC, Fed, BLS, EIA, PR Newswire) | headlines with timestamps | forward only, from 29 Nov 2026 | |
| Alpaca news | headlines | only from 29 Apr 2026 (the Benzinga archive left the free API) | too short to backtest |
| Options collector | QQQ, SPY + 10 names, IV / skew / OI | from Dec 2026 | test after 12 months |

**Reusable for the new system**
- Bar store `data/bars.db`.
- Backtest engine `quantscreen/bt/`: next-bar fills, stop first, gaps fill at the open, costs in R, tested against the journal's settlement.
- Research harness `research/harness/`: anchored walk-forward with purge/embargo, T212 costs and financing, 1.5x cost stress, random /
  flipped / buy-and-hold baselines, deflated Sharpe, Monte Carlo.
- Pre-registration registry and one-look holdouts.
- ICT building blocks `engine/smc/blocks.py` (sweep, BOS, FVG, IFVG, OB, breaker, sessions).
- Cost table `data/costs.csv`: Trading 212's published spreads plus the nightly fee.
- Event risk `altdata/calendar.event_risk`.
- Setup list with an 8-check quality gate (`setuplist.quality`).
- Risk limits `engine/risk.py`: daily / weekly R, trade count, lockout; the device ledger in `risk.js`.
- Correlations `riskmath.py` / `riskboard.py`.
- Journal with screenshots, taken / skipped and mistake tags.
- E-mail plus Web Push alerts.
- Freshness checks `data/fresh.py`.
- Watchdogs.
- Strategy status boards (scoreboard, ladder, +R leaderboard).

**What's missing for the briefs**
- One instrument config with sessions, point value, financing and correlation groups. Today these are spread over `instruments.py`,
  `costs.csv` and `sessions.py`.
- Strategy status set by **you** (TESTING / APPROVED / RETIRED). Today statuses are rule-based.
- Fundamental feeds: earnings surprise, analyst actions, short interest, COT, EIA, macro consensus.
- A 0–100 score built from tested weights. Today's scan score is untested.
- A heartbeat alert ("the scanner went silent").
- Per-strategy live-vs-backtest drift. It exists for the book; it's missing for a new library.

## 2. Trading 212's API: what it can and can't do

From Trading 212's public API docs, checked today:
- **Account types:** the API works **only for Invest and Stocks ISA accounts. CFD accounts are not supported.** US Tech 100, US 500,
  Germany 40, gold, crude and so on are CFDs at Trading 212, so the API can't see or touch those positions.
- **Demo vs live:** separate hosts (`demo.trading212.com/api/v0`, `live.trading212.com/api/v0`) and separate keys.
- **Orders:** in live, only **market orders** can be placed through the API. Demo also takes limit / stop / stop-limit. Orders must be
  in the account's base currency. At most 50 pending orders per ticker.
- **Rate limits:** per account, set per endpoint (in each endpoint's reference). Orders are not idempotent: a retried request can place
  twice.
- **For this plan:** read-only use only (positions and cash on the Invest account), with a key **you** put in `.env`. Your CFD
  positions have to come from the journal (screenshots or T212 CSV import, which already exists).
- **Instrument names:** Trading 212 blocks automated reading of its instrument pages (403), so I can't list its catalogue. I'll use the
  names in your brief (US Tech 100, US 500, Wall Street 30, …) and your own list `data/t212_cfds.txt`. Please confirm availability for
  anything new.
- **If you ever want an execution API in Ireland:** Interactive Brokers (API, paper account, CFDs and futures; a live account is needed
  first) or Alpaca (US stocks / ETFs; paper is free). Neither is needed for the advisory plan.

## 3. Can Render's free plan run a 20–60 second scanner?

**No.** The free web service sleeps after 15 minutes without traffic, and it takes about a minute to wake. Render's own posts say not to
keep it awake artificially, and the 512 MB memory is already tight (the scans moved off it on 28 Nov 2026).

The options, cheapest first:

| Option | Cadence | Cost | Catch |
|---|---|---|---|
| **GitHub Actions** (what runs now) | every 5–15 min, plus watchdog dispatch | free (public repo) | GitHub delays or skips scheduled runs; the watchdogs cover that |
| **Mac launchd loop** | every 20–60 s | free | only while the Mac is awake and online; the Mac's network blocks the Neon journal port 5432 |
| Always-free VM (Oracle Cloud Free Tier) | any | free, card needed to sign up | setup and upkeep; your call |

**Recommendation:** keep GitHub Actions as the backbone, with a 5-minute scan during sessions.
- A 20–60 s loop adds nothing for these strategies: every rule here acts on **closed 15m / 1h / daily bars**, and the price feeds are
  delayed about 15 minutes anyway.
- The two exceptions are J (macro) and M (inventory). Their release minute matters, and they could run as a Mac launchd job during the
  release windows only.

## 4. Free data for the new inputs (detail in `docs/STRATEGY_LIBRARY.md`, section 1)

| Input | Best free source | History | Problem |
|---|---|---|---|
| Earnings EPS actual vs estimate, with time | Yahoo `earnings_dates` | about 5–8 years for large caps | **no revenue estimate history, no guidance** |
| Guidance raised / lowered | none free | — | **fallback:** reduced strategy (EPS surprise only), or guidance from 8-K text (Item 2.02) via keywords: untested |
| News with exact timestamps | GDELT (free, 15-min updates; BigQuery for older history) + SEC 8-K acceptance times (exact) | GDELT from 2015; 8-K from 2001 | GDELT's time is often "first seen", not "published" (only ~30% exact). Alpaca news only from Apr 2026 |
| Analyst upgrades / targets | Yahoo `upgrades_downgrades` | several years | **date only, no time of day**: intraday tests (H) can't know if it was pre-market |
| Short interest | FINRA equity short interest files (twice a month, published about 8 business days after settlement) | years | stale by design; the release date must be used, not the settlement date |
| Macro consensus vs actual | **no free history.** Actuals are free (BLS / BEA / FRED); consensus is not | — | **fallback:** collect Forex Factory's weekly forecasts from now on (forward-only), or a CSV you upload; J can't be backtested on surprise size meanwhile |
| EIA crude / gas storage | EIA API (free key) | 1982 on (weekly) | **no free consensus**: "surprise" = change vs the 5-year average change for that week (a proxy, labelled) |
| COT | CFTC public reporting API | 1986 on | released Fridays 15:30 ET for Tuesday's positions: use the release time |
| Breadth | computed from the stored S&P 500 / Nasdaq-100 daily bars | 2005 on | today's members only (survivorship); Nasdaq-100 point-in-time list exists |
| Slow fundamentals (revenue growth, debt) | SEC XBRL company facts, by **filing date** | 2009 on | estimate revisions are not free |
| European stocks | Yahoo daily / 1h | daily decades, 1h ~2 years | no free insider / filing feed like EDGAR |
| Agricultural / copper futures | Yahoo daily / 1h | as above | intraday history short |

## 5. What's already been tested that overlaps A–S

This matters because re-running a strategy on years already used is not a fresh test.

Most of the ICT / intraday families in A–S have been tested here, on 2016–2026 data, and **nothing passed after costs**:
- U1–U19 and S24–S60: sweeps, BOS, FVG, OB, Silver Bullet, Judas, SMT, killzones.
- X1601–X1603: your own method. X1603 failed its one look.
- The 5 Dec backtest lab (55 strategies): 0 validated.

Two cost facts carry through to everything:
1. The **0.27% stock-CFD spread** is about 0.15R a trade on a normal intraday stop. That alone sinks most intraday stock rules.
2. The **nightly CFD fee** (~0.017R a night long on gold with a 2 ATR stop) sinks multi-day CFD holds. Invest shares have no nightly
   fee, but no shorting.

The per-strategy table is in `docs/STRATEGY_LIBRARY.md`, section 5. Strategies whose idea is **new** here:
- C (news momentum), D (failed-news fade), G (squeeze), H (analyst), P (COT), Q (mega-cap earnings → index)
- the fundamental filters on A, B, E, I, L

## 6. Architecture (advisory, adapted to the above)

```
config/instruments.yaml     one row per instrument (sec. 2 of the library doc)
quantscreen/lib/            the new strategy library (separate from the book and engine, so nothing live changes)
  data/        one adapter per source, cached, every record stamped with when it became PUBLIC
  features/    reusable, unit-tested feature functions
  strategies/  A.py … S.py, one interface: eligible → fundamental → technical trigger → levels → exits → time stop
  backtest/    thin wrapper over bt/engine + research/harness (one engine, every asset class)
  scoring/     0–100 from tested weights (approved strategies only)
  advisor/     position size + warnings (never blocks, never executes)
  watchdog/    feed / scanner / alert checks + heartbeat
config/strategies.yaml      every threshold; status TESTING / APPROVED / RETIRED, changed only by you (dashboard button → commit)
```

Every module gets its own tests, and every strategy gets a no-look-ahead test (changing data after time t never changes a signal at t).

**Risk advisor** (Brief 1's Risk, made advisory). Size = account × risk % ÷ (stop distance × point value × FX). It warns on:
- max open positions
- −2R day / weekly loss / losing streak
- correlated exposure, using correlation groups plus 60-day rolling correlation **across asset classes**

Positions come from the journal (plus read-only Invest positions if you add a key). Every warning is logged.

**Watchdog** (Brief 1's Watchdog). Runs every scan:
- feed age per source
- the last scan's time
- the last alert sent
- API errors

If something breaks, no signal goes out and you get an e-mail plus push. A heartbeat check (on Render's dispatch watchdog and the Mac)
alerts you if no scan has finished for 30 minutes in session.

**Kill switch.** No orders exist, so this becomes "pause alerts": an env flag plus a dashboard button.

## 7. Rollout (Brief 2's phases, with Brief 1's gates)

1. **Phase 1:** instrument config, data adapters (earnings, analyst, FINRA SI, COT, EIA, GDELT / 8-K), features with tests.
2. **Phase 2:** backtests of A–S, **pre-registered before running**, then the results table by asset class. **Stop for you.**
3. **Phase 3:** only for strategies you approve: scoring, alerts, risk advisor, watchdog, dashboard pages.
4. **Phase 4:** monthly re-test that flags decaying strategies for your review.

The honest expectation, given section 5: most of A–S will fail after Trading 212's costs. The most likely survivors are:
- slow, fundamental-led swings held as Invest shares (E, I, B on stocks)
- the commodity positioning / seasonality ideas (P, S) if financing allows

The decision engine's intraday CFD setups have lost so far. "No strategy approved" is a valid result.

Sources:
[Trading 212 Public API](https://docs.trading212.com/api.md),
[API limitations](https://docs.trading212.com/api/section/general-information/api-limitations),
[equity orders](https://docs.trading212.com/api/equity-orders),
[Render free tier](https://render.com/docs/free),
[FINRA equity short interest](https://www.finra.org/finra-data/browse-catalog/equity-short-interest),
[EIA weekly petroleum](https://www.eia.gov/petroleum/supply/weekly),
[GDELT article list](https://blog.gdeltproject.org/announcing-the-gdelt-article-list-rss-feed/).

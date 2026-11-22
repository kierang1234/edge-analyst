# Strategy book

The strict, numbered strategies Edge Analyst follows. Each is built from a setup already in the system, written down
(`setups/book/S<n>_v<k>.json`) and committed before any test. A released version is never edited: a change is a new version.
The measured record of each lives in `backtests/book/book.json` (shown on the website's Strategy book page) and in `STRATEGIES.md`.

Every trade call, email card and scan card names the strategy (S1 to S11) and its historical win rate and expectancy: trades
won, net R a trade, trades counted and dates, all out-of-sample walk-forward (see "How a strategy is proven"). A win rate is
what happened on past unseen years, not a promise for the next trade.

## The strategies

| ID | Name | Timeframe | How it works | Data it uses |
|---|---|---|---|---|
| S1 | Trend pullback | Daily | Buys a dip in an uptrend: close above the 200-day average, 50-day average rising over 10 days, a day that dips to the 21-day EMA and closes above it. Stop 2 ATR below, half off at 1R, half at 3R, out after 15 days. | Daily bars (Yahoo, split/dividend adjusted) |
| S2 | Tight-base breakout | Daily | Buys a close above a 15-day range that is 10% or tighter, on 1.5x the 50-day average volume, above the 50-day average. Stop under the range (2.5 ATR at most), half at 2R, half at 4R, out after 20 days. | Daily bars and volume |
| S3 | Insider buy follow | Daily | Buys the day after an officer's or director's open-market purchase of $100k+ is filed with the SEC. Stop 2 ATR, half at 1R, half at 3R, out after 20 days. | SEC Form 4 data sets (2006 on), filing date only |
| S4 | Government contract follow | Daily | Buys after a federal contract of $10M+ to the company becomes public. Same exits as S3. | USAspending obligations; public date = action date + 90 days (Defense) or + 5 (others), an assumption; matched by company name |
| S5 | Congress buy follow | Daily | Buys the day after a House member's purchase of $15k+ is filed. Same exits as S3. | House periodic transaction reports (electronic, 2015 on usable), filing date only |
| S6 | Opening-range breakout | Hourly | Trades a break of the first hour's range in the break's direction until 12:00 New York. Stop at the other side of the range, half at 1R, half at 2R, out by the close. | Hourly bars, regular session (about 2 years from Yahoo) |
| S7 | VWAP pullback | Hourly | In a day trending for 4+ bars, trades a pullback to the session VWAP between 10:30 and 14:30 New York. Stop beyond the signal bar's extreme + 0.25 ATR, half at 1R, half at 2R, out by the close. | Hourly bars, session VWAP |
| S8 | Failed breakout | Hourly | Fades a break of the prior range that closes back inside within 2 bars, 10:00 to 15:00 New York. Stop beyond the break's extreme + 0.1 ATR, half at 1R, half at 2R, out by the close. | Hourly bars |
| S9 | StochRSI + volume | Hourly | Trades a Stochastic RSI (14/14/3) turn out of 20/80, with the 50-EMA trend and 1.5x the usual volume for that hour. Stop 1.5 ATR, target 2R, out after 16 bars or the close. | Hourly bars and volume |
| S10 | Email check v2 | Hourly + 4H | The email's ordered check: volume spike, 4H liquidity sweep, break of structure with FVG / IFVG / order block, a 2R+ draw, plus 2 of 5 confirmations. Full setups only. | Hourly futures bars (Yahoo continuous) |
| S11 | Email check v3 | Hourly + 4H | Liquidity sweep, 4H bias against it, 1H break of structure, IFVG / FVG / order block, target reachable before the 21:00 UK close-out. Full setups only. | Hourly futures bars |

| S19 | Day-trade trend pullback | Daily signal, one session | S1's signal from the previous day's close; buy at the next New York open, stop 1 daily ATR, half at 1R, half at 2R, the rest sold at that day's close. Never held overnight. | Daily bars (decades), open / high / low / close |
| S20 | Day-trade tight-base breakout | Daily signal, one session | S2's signal, traded the same way inside one session. | Daily bars and volume |
| S21 | Day-trade insider buy | Daily signal, one session | S3's signal (filing made public), traded inside one session. | SEC Form 4, filing date only |
| S22 | Day-trade government contract | Daily signal, one session | S4's signal, traded inside one session. | USAspending (public-date assumption as S4) |
| S23 | Day-trade congress buy | Daily signal, one session | S5's signal, traded inside one session. | House periodic transaction reports |

**Same day only (your call, 22 Nov 2026):** trade calls in scans and emails come only from strategies that close the same day
(S6 to S9, S11, S19 to S23, and the engine's intraday setups). Strategies that hold overnight (S1 to S5, S10) are shown as WATCH
with "holds overnight", even if proven. With daily bars a day's path is unknown, so when the stop and a target are both inside
the day's range the stop is counted first (the worst case).

Markets per strategy (each group judged on its own):
- Daily price strategies (S1, S2): US indices (SPY, QQQ, DIA, IWM, Germany 40, UK 100), about 1,500 US stocks (today's S&P 500,
  400 and 600 and Nasdaq-100 members, so survivorship bias flatters them), and 18 commodities.
- Same-day strategies (S19 to S23): US index ETFs (SPY, QQQ, DIA, IWM), the 40 ETFs and the US stocks; S21 to S23 the stocks with filings.
- Event strategies (S3 to S5): the US stocks with stored filings (the 346 large US stocks and the Nasdaq-100).
- Hourly strategies (S6 to S9): the US index ETFs and the commodities. S10 and S11: index, metal and energy futures.

## Refinements (the menu)
Each strategy may add any combination of up to three filters plus one exit choice: at most 16 variants, fixed before any test.
Every filter reads only data public before the signal bar closes:
- **Market trend:** SPY closed above its 200-day average (previous day for hourly strategies).
- **Calm market:** VIX closed below 25 (previous day for hourly strategies).
- **Relative strength** (stocks): the stock beat SPY over the last 63 trading days.
- **Volume:** the signal bar's volume is 1.5x its average (daily: last 20 days; hourly: the same hour over the last 20 sessions).
- **Insider buying** (stocks): an officer or director bought shares in the open market in the last 90 days, by filing date.
- **Wider targets:** 2R and 4R instead of the base targets.

Not used: company fundamentals (P/E, growth). Free sources only give today's figures, and using them on past dates would be
look-ahead. Earnings dates are stored for only 30 stocks, too few for a filter.

## How a strategy is proven (your call, 22 Nov 2026: walk-forward to 20 Nov 2026)
1. Daily strategies are scored one calendar year at a time from 2010 to 20 Nov 2026; hourly ones one quarter at a time from 2024-Q3.
2. Before each year, the variant is picked using only the years before it: the best lower 95% bound of net R a trade, with 30+
   training trades. If no variant is positive, the strategy sits that year out.
3. That year is scored with the picked variant only. The scored years are stitched into the strategy's record.
4. **Proven** = 100+ record trades, the day-blocked interval above zero at the strict level for the number of strategy x market
   groups judged (Bonferroni), the 12-month drawdown limit (`config/objective.json`), and better than 90% of random entries.
5. Costs: `data/costs.csv` estimates (unconfirmed); index and commodity trades held overnight also pay CFD financing (7% a year
   long, 2% short, assumed).
6. Only Proven strategies give LONG / SHORT in scans and emails. The rest are WATCH. After 30 live results averaging below zero
   (or below the backtest's 5th percentile), a strategy is demoted to WATCH.

## Updating
The weekly update re-runs the walk-forward with the newest completed period. The menu stays the same; only the pick can change.
Live signals are logged and settled the same way. A new idea becomes a new S-number or version, registered before it is run.

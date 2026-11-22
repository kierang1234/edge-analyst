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

### Added 22 Nov 2026 (each registered before any run)

ICT models (S24 to S29, and S40 to S44 built from the same confluences), the four archetypes (S30 to S34) and the insider
setups with the A+ checklist (S35 to S39). Intraday ones use Alpaca SIP 15m / 1h bars from 2016 on the ETF proxies for US500,
US100, US30, US2000, gold, silver, oil and gas, and on the Nasdaq-100 stocks. Every stop is at least 0.25 ATR from the entry
(amendment 1 for S24 to S39, built in for S40 on).

| ID | Name | Timeframe | How it works |
|---|---|---|---|
| S24 | ICT sweep + BOS + FVG (15m) | 15m | Liquidity sweep of a swing low / previous day's low (or high), a break of structure within 8 bars, then a limit at the FVG retest; stop beyond the sweep; half at 1R, half at 2R; closed by the New York close. Confluences on the menu: StochRSI, volume, order flow, discount (equilibrium), 4H bias. |
| S25 | ICT sweep + BOS + IFVG (15m) | 15m | Liquidity sweep of a swing low / previous day's low (or high), a break of structure within 8 bars, then a limit at the IFVG retest; stop beyond the sweep; half at 1R, half at 2R; closed by the New York close. Confluences on the menu: StochRSI, volume, order flow, discount (equilibrium), 4H bias. |
| S26 | ICT sweep + BOS + order block (15m) | 15m | Liquidity sweep of a swing low / previous day's low (or high), a break of structure within 8 bars, then a limit at the order block retest; stop beyond the sweep; half at 1R, half at 2R; closed by the New York close. Confluences on the menu: StochRSI, volume, order flow, discount (equilibrium), 4H bias. |
| S27 | ICT sweep + BOS + FVG (1h) | 1h | Liquidity sweep of a swing low / previous day's low (or high), a break of structure within 8 bars, then a limit at the FVG retest; stop beyond the sweep; half at 1R, half at 2R; closed by the New York close. Confluences on the menu: StochRSI, volume, order flow, discount (equilibrium), 4H bias. |
| S28 | ICT sweep + BOS + IFVG (1h) | 1h | Liquidity sweep of a swing low / previous day's low (or high), a break of structure within 8 bars, then a limit at the IFVG retest; stop beyond the sweep; half at 1R, half at 2R; closed by the New York close. Confluences on the menu: StochRSI, volume, order flow, discount (equilibrium), 4H bias. |
| S29 | ICT sweep + BOS + order block (1h) | 1h | Liquidity sweep of a swing low / previous day's low (or high), a break of structure within 8 bars, then a limit at the order block retest; stop beyond the sweep; half at 1R, half at 2R; closed by the New York close. Confluences on the menu: StochRSI, volume, order flow, discount (equilibrium), 4H bias. |
| S30 | Trend following, trailing stop | 1d | Archetype 1: uptrend (above the 200-day, rising 50-day, higher lows), pullback to the 21-day EMA; stop under the 10-day low (3 ATR at most); no fixed target, a 3-ATR trailing stop; out after 60 days. Holds overnight. |
| S31 | Squeeze breakout | 1d | Archetype 2: a Bollinger squeeze (width in the lowest 20% of 120 days), then a close beyond the 20-day range on 1.5x volume; stop under the trigger day; half at 2R, the rest trailed 2 ATR; out after 30 days. Holds overnight. |
| S32 | Opening-drive momentum pullback (15m) | 15m | Archetype 3: a strong first 30 minutes (1.5x the 15m ATR on high volume), then the first pullback that holds VWAP; buy stop above it until 12:00; stop under the pullback; target 2R; closed by the New York close. |
| S33 | Range mean reversion (daily) | 1d | Archetype 4: a range (ADX under 20), a close below the lower Bollinger band with RSI(2) under 10 (mirror for shorts); stop 1.5 ATR; half at 1R, half at 1.5R; out after 5 days. Holds overnight. |
| S34 | Range mean reversion (15m) | 15m | Archetype 4 intraday: a 15m range (ADX under 20), a close below the lower band with RSI(2) under 10, 10:00-15:00; stop 1 ATR; half at 1R, half at 1.5R; closed by the New York close. |
| S35 | Spring + insider buying | 1d | Failed breakdown (spring): an undercut of the 20-day low that closes back above it, with $100k+ of insider open-market buying filed in the last 14 days. Holds 2-7 days. Menu: the plain setup, or A+ only (every checkable checklist item passes). |
| S36 | RSI-2 snapback + insider buying | 1d | Oversold snapback: 3+ down closes with RSI(2) under 10 (or 2 ATR under the 10-day EMA), an insider open-market buy in 30 days; out at the first close above the 5-day EMA. Holds 2-5 days. Menu: the plain setup, or A+ only (every checkable checklist item passes). |
| S37 | CEO/CFO buy, VWAP reclaim | 15m | The session after a CEO / CFO open-market buy of $250k+ is filed: buy the first 15m close back above VWAP after the morning washout. Holds up to 3 sessions. Menu: the plain setup, or A+ only (every checkable checklist item passes). |
| S38 | Gap-down into demand + cluster buy | 1d | Gap below yesterday's low into a rising 100/200-day average, closing in the top third, with 2+ insiders buying in the last 10 trading days. Holds up to 10 days. Menu: the plain setup, or A+ only (every checkable checklist item passes). |
| S39 | Bull-trap short + cluster selling | 1d | Bull trap: a push above the 20-day high that closes back below on 1.5x volume, with 3+ insiders selling in the last 7 days; short on a break of that day's low. Holds 2-6 days. Menu: the plain setup, or A+ only (every checkable checklist item passes). |
| S40 | ICT Silver Bullet (15m) | 15m | Sweep of a swing low / previous day's low (or high), a break of structure and a fair-value gap inside the 10:00-11:00 New York hour; limit at the FVG's 50% until 11:00; stop beyond the sweep; half at 1R, half at 2R; closed by the New York close. Confluences on the menu: stoch_rsi, volume, order_flow, htf_bias, draw_2r (draw_2r = the previous session's opposite extreme is 2R+ away; killzone = break by 11:00). |
| S41 | ICT Judas swing, previous day's low/high (15m) | 15m | Only the previous session's low (or high) counts as liquidity: an early run through it that closes back inside (09:30-11:30), a break of structure, a limit at the FVG's 50%; stop beyond the sweep; half at 1R, half at 2R; closed by the New York close. Confluences on the menu: volume, order_flow, discount, htf_bias, draw_2r (draw_2r = the previous session's opposite extreme is 2R+ away; killzone = break by 11:00). |
| S42 | ICT opening-range sweep (15m) | 15m | Only the 09:30-10:00 range counts as liquidity: from 10:00 to 12:00 a run through its low (or high) that closes back inside, a break of structure, a limit at the FVG's 50%; stop beyond the sweep; half at 1R, half at 2R; closed by the New York close. Confluences on the menu: volume, order_flow, discount, htf_bias, draw_2r (draw_2r = the previous session's opposite extreme is 2R+ away; killzone = break by 11:00). |
| S43 | ICT optimal trade entry (15m) | 15m | Sweep of a swing low / previous day's low (or high) and a break of structure, then a limit at the 70.5% retracement of the sweep-to-break leg (the OTE band); stop beyond the sweep; half at 1R, half at 2R; closed by the New York close. Confluences on the menu: stoch_rsi, volume, order_flow, htf_bias, killzone (draw_2r = the previous session's opposite extreme is 2R+ away; killzone = break by 11:00). |
| S44 | ICT order block, New York killzone (15m) | 15m | Sweep, break of structure and a limit at the high of the last down candle before the break (the order block), all between 09:30 and 11:00 New York; stop beyond the sweep; half at 1R, half at 2R; closed by the New York close. Confluences on the menu: stoch_rsi, volume, order_flow, discount, draw_2r (draw_2r = the previous session's opposite extreme is 2R+ away; killzone = break by 11:00). |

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

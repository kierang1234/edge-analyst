# My Trading Rulebook (rebuilt from my handwritten notes)

> Source of truth for U1-U19 (saved 29 Nov 2026, as the user supplied it). Code references its section names. Never edit a rule
> here: a change is a new version (e.g. U19 v2) in `research/registry.md`.

This is my notebook (14 pages) rewritten as exact rules that a person or a computer can follow the same way every time. Wherever my notes were vague, I've added a **default value** in [brackets]. These defaults are starting points to test, not proven settings.

Times are given in **New York time (ET)** with **Dublin time** in brackets. The US and Europe change their clocks on different dates, so for a few weeks each year the gap between them is 4 hours instead of 5. Always convert from ET.

---

## Part A: Trading plan and risk (the pages I left blank are now filled in)

| Item | Rule |
|---|---|
| Markets | US100 (Nasdaq), US500 (S&P 500), forex (EURUSD, GBPUSD), commodities (GOLD, OIL), crypto (BTCUSD). Main focus: US100. |
| Risk per trade | [0.5%] of the account, never more than 1%. Decided **before** looking for trades. |
| Position size | Size = (account × risk %) ÷ (distance from entry to stop × value per point). Use the Trading 212 value per point for each market. |
| Max trades per day | [2]. A third trade is allowed only if the first two were both winners. |
| Daily stop | Stop for the day at [−2R]. |
| Weekly stop | Stop for the week at [−5R]. |
| Sessions I trade | NY AM 09:30–12:00 ET (14:30–17:00 Dublin) and NY PM 13:30–16:00 ET (18:30–21:00 Dublin). Forex also: London 03:00–06:00 ET (08:00–11:00 Dublin). |
| Best entry windows (from my notes) | 09:50–10:10 ET (14:50–15:10 Dublin) and 13:50–14:10 ET (18:50–19:10 Dublin). |
| News | No new entries from 15 min before until 15 min after high-impact news (CPI, NFP, FOMC, GDP, the market's own earnings). Check the calendar every morning. |
| Hold time | Prefer 1 hour to a few hours, closed the same day, to avoid overnight fees. Hold for a few days only when the strategy calls for it. |
| Minimum reward | Target at least [2R before costs] (my notes said "aim for R:R 1.7"; that is now the absolute minimum). |
| Journal | Every trade: screenshot, strategy ID (U1–U19), confluences, result in R, and one lesson. |

### Rules for changing a strategy
- Don't change a strategy after a loss. Only review it after [30] trades, using the journal.
- A new version gets a new version number (for example, U19 v2) and starts a fresh count.

---

## Part B: The building blocks, defined exactly

Each definition applies to whatever timeframe it is used on. ATR means ATR(14) on that timeframe.

**Swing high / swing low:** a candle whose high is higher than the [2] candles on each side (swing high), or whose low is lower than the [2] candles on each side (swing low). It is confirmed only once those right-hand candles have closed.

**Liquidity (draws on liquidity):** the price levels where stop orders are likely to be resting:
- previous day high/low (PDH/PDL) and previous week high/low (PWH/PWL);
- session highs/lows:
  - Asia: 20:00–00:00 ET (01:00–05:00 Dublin);
  - London: 02:00–05:00 ET (07:00–10:00 Dublin);
  - NY AM and NY PM;
- 1h and 4h swing highs/lows;
- equal highs/lows: two or more swings within [0.1 ATR] of each other.

**Liquidity sweep (L-sweep):** price trades beyond a liquidity level by at least [0.05 ATR], then a candle **closes back inside** the level within [3] candles. A wick through the level with a close back inside is the cleanest version. If price closes beyond the level and keeps going, it is a liquidity run, not a sweep.

**Liquidity run:** a single large candle (body at least [1.5 ATR]) that closes beyond an old high or low and leaves an FVG behind it. It signals that price will probably keep going in that direction.

**Break of structure (BOS):** a candle **closes** beyond the most recent swing high (bullish BOS) or swing low (bearish BOS). A wick alone does not count. The first BOS against the current trend is also called a change of character (CHoCH).

**Displacement:** the move that causes the BOS. It needs at least one candle with a body of at least [1.2 ATR], or 3 candles in a row in the same direction.

**Order block (OB):** the last opposite-colour candle before the displacement that caused a BOS. For a bullish OB, that is the last down candle before the up-move. The zone runs from that candle's open to its high (bearish OB) or low (bullish OB) [full candle, wicks included]. An OB that a later candle closes through is invalid.

**Fair value gap (FVG):** a 3-candle pattern where candle 1 and candle 3 don't overlap:
- bullish FVG: candle 1's high is below candle 3's low;
- bearish FVG: candle 1's low is above candle 3's high.

The gap must be at least [0.15 ATR]. The **midpoint (CE)** is half-way through the gap. It is filled once price trades through the whole gap.

**Inverse FVG (IFVG):** an FVG that a candle **closes** through the far side of. It then works the opposite way:
- a bullish FVG closed below becomes resistance (look for shorts);
- a bearish FVG closed above becomes support (look for longs).

**Breaker block (BB):** an order block that failed. Price closed through it, and the move that broke it also made a BOS. When price comes back to the broken OB, the OB now works the opposite way:
- a broken bullish OB becomes resistance;
- a broken bearish OB becomes support.

**Equilibrium (EQ), premium and discount:** take the current dealing range, from the swing low to the swing high of the leg that made the BOS. EQ is the 50% level. For longs, enter only below EQ (in discount). For shorts, enter only above EQ (in premium).

**Balanced price range (BPR):** a bullish FVG and a bearish FVG that overlap. The overlapping zone is the BPR, which price is likely to come back to.

**Fib golden zone:** draw the Fib from the swing low to the swing high of the last leg (for longs; the other way round for shorts). The zone is the area between the 0.618, 0.706 and 0.79 levels. The 0.79 **extension** used in U16 means price has pushed 79% beyond a level before reversing.

**Pressure candle (my "buying/selling pressure"):** a candle in the trade direction that:
- closes in the top [30%] of its range for longs, or the bottom 30% for shorts;
- has a body that is at least [50%] of its whole range.

**Order flow, respected or disrespected:** the direction of the most recent BOS is the order flow.
- **Respected** (expect continuation): price comes back to an FVG, OB, BB or EQ in the order-flow direction and reacts there with a pressure candle.
- **Disrespected** (expect a reversal): price closes through that zone, makes an opposite BOS, or turns an FVG into an IFVG.

**Daily bias:** use a line chart of daily closes.
- **Bullish:** the last daily close is above the previous daily swing high made by closes, or the daily closes are making higher highs and higher lows.
- **Bearish:** the reverse of bullish.
- **Neutral:** anything else, which means smaller size or no trade.

Rule: bullish bias → prefer longs; bearish bias → prefer shorts.

**4h/1h bias (from Strategy Creation #1):** the 4h trend decides the bias. If the 1h agrees with the 4h, execute on the 5m. If the 1h disagrees, execute only on the 15m.

**SMT divergence:** compare US100 with US500 (or EURUSD with GBPUSD) on the same timeframe, at the same swing points.
- **Bullish SMT:** one market makes a lower low while the other makes a higher low.
- **Bearish SMT:** one market makes a higher high while the other makes a lower high.

Trade the market that is lagging. Look for SMT on [5m or higher]; my notes say it works better on higher timeframes.

**Power of 3 (AMD):** a session pattern in three phases:
1. **Accumulation:** a sideways range, at most [1 ATR] high, lasting [6 or more] candles.
2. **Manipulation:** a false break of one side of the range (a sweep).
3. **Distribution:** the real move, the opposite way to the false break.

**Daily / session profiles:**
- (a) Previous session ranged → this session false-breaks, then reverses.
- (b) Previous session made the false break → this session reverses.
- (c) Previous session false-broke and reversed → this session continues in that direction.

### Fixes to things my notes contradicted
- "Extension always better than retracement" vs "use retracements for optimal entries": I now **enter on a retracement**, in the direction of the extension. Both rules are kept, and they no longer conflict.
- "Aim for R:R < 1.7": this was meant to say **at least 1.7**. The new minimum is 2R before costs.
- "If price goes into an OB/FVG and doesn't react, delete it": a zone that price closes through is invalid immediately (that's the IFVG / breaker rule).

---

## Part C: The strategies

Every strategy uses the risk rules in Part A, plus three common rules:
- **Stop:** beyond the sweep wick plus [0.1 ATR] buffer. Never move it further away.
- **Taking profit:** take half at T1 and move the stop to breakeven. Close the rest at T2. (Section D lists exits to test against this.)
- **Time stop:** intraday trades close by 15:45 ET (20:45 Dublin).

"Engine evidence" is what Edge Analyst has already measured for the closest existing setup (out-of-sample, after costs).

### U1: Sweep + BOS (aggressive entry; my "risky" version)
- **Bias:** with the daily bias.
- **Setup:** a liquidity sweep of a 1h/4h or session high or low.
- **Trigger:** a BOS on the 5m in the opposite direction to the sweep.
- **Entry:** at the close of the BOS candle.
- **Stop:** beyond the sweep wick.
- **T1:** the nearest opposite liquidity. **T2:** the next draw on liquidity.
- **No trade:** if the BOS comes more than [12] candles after the sweep.
- **Engine evidence:** the closest existing setup, `sweep_reclaim`, made −0.163R over 690 trades.

### U2: Sweep + BOS + OB retest
- Same as U1, but don't enter on the BOS. Wait for price to come back into the **OB** that caused the BOS.
- **Entry:** a limit order at the OB's near edge [or the OB midpoint].
- **Cancel:** if T1 is hit first, or after [20] candles with no fill.

### U3: Sweep + BOS + FVG retest (less risky)
- Same as U1, but enter on the return to the **FVG** left by the displacement.
- **Entry:** a limit order at the FVG's near edge [or its midpoint, CE].
- **Cancel:** if a candle closes through the FVG (it has become an IFVG), or after [20] candles.

### U4: Sweep + BOS + OB/FVG in discount (my "least risky" version)
- U2 or U3, but only when the OB or FVG sits **below EQ for longs** (above EQ for shorts) of the dealing range.

### U5: Multi-timeframe bias model (from "Strategy Creation #1")
1. **4h trend** gives the bias. Then:
   - if the **1h agrees**, the execution timeframe is the 5m;
   - if the **1h disagrees**, the execution timeframe is the 15m.
2. **Setup:** a liquidity sweep on the 1h or 4h, plus a BOS on the execution timeframe.
3. **Third confluence:** price comes back to an OB, FVG, BB or EQ on the execution timeframe.
4. **Trigger:** a pressure candle inside the zone, then a BOS one timeframe lower (5m → 1m, or 15m → 5m).
5. **Entry:** at the close of that lower-timeframe BOS candle.

### U6: Session range support and resistance (Forex Strategy #1, part 1)
1. On the **30m** chart, mark the opening candle of each session and that session's high and low.
2. **Trade:** a long at the session low or a short at the session high, in the direction of the 1h/4h trend. This needs a pressure candle at the level.
3. **Stop:** beyond the level plus [0.25 ATR].
4. **Target:** the middle of the range, then the opposite side.
5. **Markets:** EURUSD, GBPUSD, US500.

### U7: Weekly/daily level sweep on the 1h (Forex Strategy #1, part 2)
1. Mark the weekly high and low and the previous day's high and low.
2. On the **1h**, wait for one of those levels to be swept, then a 1h BOS.
3. **Entry:** at the close of the BOS candle.
4. **Target:** the previous day's low (shorts) or the previous day's high (longs).
5. **No trade:** if a 1h candle **closes** beyond the swept level.
6. **Markets:** forex and US500.

### U8: Inverse FVG reversal
1. **Setup:** a liquidity sweep of a low (or high).
2. **Trigger:** price closes back through a bearish FVG for longs (a bullish FVG for shorts), creating an IFVG.
3. **Entry:** on the retest of the IFVG.
4. **Stop:** beyond the sweep.
5. **Invalid:** if a candle closes back through the IFVG.
6. My notes say "FVG works best on lower timeframes to find the reversal", so the execution timeframe is the [5m].

### U9: NY PM session model
1. **Window:** 13:30–16:00 ET (18:30–21:00 Dublin), with the best entry window 13:50–14:10 ET (18:50–19:10 Dublin).
2. Find the **15m trend**.
3. Wait for a sweep on the 5m or 15m, followed by a BOS.
4. The **third confluence** is an FVG, OB or EQ on the 5m or 15m.
5. **Execution:** a 1m BOS. In testing, also try a 5m BOS (see Part D).
6. **Target:** the AM session high or low, or other opposite liquidity.

### U10: SMT divergence
1. **Setup:** a bullish or bearish SMT between US100 and US500 at a liquidity level, on the 5m, 15m or 1h.
2. **Trigger:** a BOS on the **lagging** market.
3. **Entry:** at the BOS close, or on the retest of the FVG left by that move.
4. **Stop:** beyond the sweep.
5. **Target:** the opposite liquidity.
6. **Also used as:** a filter on U1–U4 and U19.

### U11: BPR / overlapping-FVG return
1. **Setup:** a bullish FVG and a bearish FVG overlap, making a BPR.
2. **Expect:** price comes back into the BPR, then moves in the direction of the most recent displacement.
3. **Entry:** at the BPR, with a pressure candle.
4. **Stop:** beyond the far edge of the BPR plus [0.1 ATR].
5. **Target:** the next liquidity.

### U12: Fib golden zone + FVG (continuation)
1. **Fib:** draw it from the last higher low to the higher high (reverse for shorts).
2. **Setup:** price comes into the golden zone (0.618–0.79), **and** an FVG sits inside that zone.
3. **Entry:** at the first pressure candle in the zone.
4. **Stop:** beyond the swing low or high where the Fib starts.
5. **T1:** the swing high or low where the Fib ends (my "TP" on the drawing). **T2:** the next liquidity.

### U13: Breaker block continuation
1. **Setup:** a breaker block forms.
2. **Entry:** on the first return to the breaker, with a pressure candle.
3. **Stop:** beyond the breaker plus [0.1 ATR].
4. **Target:** the next liquidity in the new direction.

### U14: Liquidity run continuation
1. **Setup:** a liquidity-run candle closes beyond an old high or low and leaves an FVG.
2. **Entry:** on the first retrace into that FVG (at its near edge or midpoint).
3. **Stop:** beyond the FVG's far edge [or beyond the start of the run].
4. **Target:** [2R], then the next liquidity.

### U15: Power of 3 / session profiles
1. **Setup:** in the session before, or the opening hour of this one, an accumulation range forms.
2. **Manipulation:** a sweep of one side of that range.
3. **Entry:** a BOS back into the range, or price coming back to an FVG or OB (that's U1–U3, applied to the range).
4. **Target:** the opposite side of the range, then beyond it (distribution).
5. **Daily profiles:** use profiles (a)/(b)/(c) from Part B to decide whether to expect a reversal or a continuation.

### U16: "Strategy updated" (page 11): HTF draw → LTF reversal → continuation
1. **Mark draws on liquidity:** 1h highs and lows, 4h highs and lows, and session highs and lows.
2. **Wait** for one of these levels to be hit.
3. **Reversal confirmation:** on the 5m or 1m, look for an IFVG, a BOS, or a 0.79 Fib extension beyond the level.
4. **Continuation confluence:** price comes back to an FVG, EQ, BB or OB.
5. **Entry:** at that continuation zone.
6. **Exit:** at the opposite draw on liquidity.
7. **Invalid:** if a later session moves above the Asia session high (for shorts; below the Asia low for longs).

### U17: 15-minute opening range breakout (page 11)
1. **Range:** the high and low of the first 15m candle after the cash open, 09:30–09:45 ET (14:30–14:45 Dublin).
2. **Trigger:** a 5m candle closes outside the range. Above means long; below means short.
3. **Stop:** [the opposite side of the range, or the range midpoint].
4. **Target:** [2R], or the nearest liquidity. **Time stop:** 15:45 ET.
5. **Engine evidence:** `opening_range_breakout` made −0.070R over 187 trades overall. At 9 ET it made **+0.19R over 82 trades**, so this is a lead worth testing.

### U18: AMD + RSI + SMT confirmation model (page 13)
1. **Setup:** accumulation, then manipulation, as in U15.
2. **Mark** the key levels and bias, plus the FVG, IFVG, OB and EQ.
3. **Scale down** from the 1h/4h to the 15m/5m.
4. **Confirmation, all required:**
   - a **higher low on the RSI** while price makes a lower low (or the reverse for shorts);
   - a BOS;
   - converging SMT on the correlated market.
5. **Entry:** after a candle closes above the FVG, wait for price to come back to the EQ of that FVG, then enter.
6. **TP and SL:** set from the FVG's EQ. Minimum 2R.
7. **Timeframes:**
   - for a higher-timeframe trade, execute on the 15m;
   - for a lower-timeframe trade, execute on the 1m/5m, using the 15m and 1h for bias.

### U19: Asia/London sweep model ("Updated Strategy", page 14, my latest)
1. **Mark** the Asia and London highs and lows, plus the 4h and 1h draws on liquidity.
2. **Wait** for an Asia or London high or low to be swept during the NY session.
3. **Draw** the OB, FVG, IFVG and EQ of the move.
4. **On the 5m:** a BOS or IFVG in the reversal direction, then a return to the 5m EQ or FVG.
5. **On the 1m:** a BOS or IFVG for the entry (test a 5m entry as well).
6. **Logic:** entering on accumulation → manipulation → distribution.
7. **Stop:** beyond the sweep. **Target:** the opposite London or Asia high or low.

---

## Part D: What to test before trusting any of this

1. **Test one variable at a time,** and log at least 100 trades for each version, on FX Replay or with Edge Analyst.
2. **Entry timeframe:** try a 5m or 15m entry (wider stop) against the 1m. Tight stops on CFDs lose a lot to the spread.
3. **Exits:** try these against T1-half-and-breakeven:
   - a fixed 2R target;
   - a fixed 3R target;
   - a trailing stop;
   - "close at the opposite liquidity".
4. **Filters to test one at a time:**
   - daily bias;
   - the two time windows (09:50–10:10 and 13:50–14:10 ET);
   - SMT;
   - a discount/premium entry;
   - no news within 30 min.
5. **Blocks to test against each other:** OB vs FVG vs EQ entry, to find out which one actually adds edge.
6. **Change a rule only when 30+ trades say so.**

# Decision engine setups (engine version 1, 19 Nov 2026)

Code: `quantscreen/engine/setups.py` (detection), `quantscreen/engine/decision.py` (targets, rules, the card).
Parameters: `config/engine_params.yaml`. Every value there is a conventional starting setting, **not tuned on any data**.

**Status of every setup below: untested.** Until the Phase 3 backtest measures a positive out-of-sample expectancy after
costs on 100+ trades, the engine shows these setups with full levels but the action is **WAIT (paper only)**; a
negative measured expectancy makes it **AVOID**.

## How the engine decides (trade mode)

1. **Snapshot** (`engine/snapshot.py`): closed bars only. 15m (trigger) and 1h (structure) from the analysis feed
   (index futures shifted to the cash level, cash for stocks), daily from the cash market (levels), plus QQQ, SPY, VIX,
   10-year yield, dollar index, EURUSD and the stock's own daily bars. With `as_of` set, nothing that hadn't closed by
   then is kept (`guard()` raises `LookAhead` otherwise).
2. **Regime** per timeframe (`factors.regime`): *trending up* (ADX ≥ 20, EMA 20 > EMA 50, EMA 20 rising),
   *trending down* (mirror), *high-volatility chop* (ATR percentile ≥ 90 with ADX < 20), else *range*.
3. **Factor groups**, each one score from −1 to +1, correlated readings averaged inside their group:
   trend (daily EMA 20/50, daily close vs EMA 200, 1h EMA 20/50, 1h EMA slope, 1h swing structure, 1h ADX direction),
   momentum (RSI, Stochastic RSI cross and zone, MACD histogram, rate of change), volume (price vs VWAP, estimated
   buy/sell volume, OBV slope; RVOL reported), structure (place in the prior-day range, 1h swing break), context
   (QQQ trend, VIX change, relative strength vs QQQ). Equal weights. Volatility and catalysts have no direction:
   they feed the rules.
4. **Setup detection** on the last closed 15m bar (below). The with-trend, regime-allowed setup comes first.
5. **Targets**: target 1 is the nearest key level beyond the entry at least 0.5R away (prior-day high/low/close,
   opening range, prior-week high/low, 1h swing points, VWAP, round numbers); target 2 the next one 0.5R further. With
   no level within 6 ATR, a 2R projection labelled as such. R:R is after the cost table's round trip.
6. **Hard rules** (enforced):
   - WAIT if the data is stale or the market is closed; the 15m or 1h regime is chop; the setup isn't allowed in the 1h
     regime; daily and 1h trends conflict (unless the setup is counter-trend AND backtested as such); the first
     15 minutes after 09:30 ET (except the opening-range breakout); a macro release within 30 minutes; the ticker's
     earnings before the time stop; cost-adjusted R:R to target 1 below 1.5 (A grades) or 2.0 (B, C); no proven edge.
   - AVOID if the setup's measured expectancy is negative (backtest on 100+ or live on 30+ trades), costs are over 25%
     of the stop distance, or a stock trades under $50M a day.
7. **Conviction**: C unless the edge is proven; then A+ (100+ trades, CI above 0, 4+ groups aligned), A (100+, 3+),
   B (30+, 2+). Calibration against outcomes happens in Phase 3.
8. **Size** = (account × risk %) ÷ stop distance, risk % capped at 1%; EUR accounts converted at EURUSD.
9. **Time stop**: flat 15 minutes before the US close (16:00 ET), or the futures daily close (17:00 ET).

## The setups (15m trigger; stop = structure + 0.25 ATR; skipped if the stop is over 3 ATR)

| ID | Long rule (short is the mirror) | Entry | Stop | Invalidation | Allowed 1h regimes |
|---|---|---|---|---|---|
| `opening_range_breakout` | US session, 15–120 min after the open: the first 15m close above the 15-minute opening range high, with cumulative RVOL ≥ 1.5 (same time of day, 20 sessions) | market (next bar) | opening-range midpoint − buffer | a 15m close back inside the range | trending up, range |
| `trend_pullback` | 1h trending up; a low in the last 3 bars within 0.25 ATR of VWAP / EMA 20; close above EMA 20; Stochastic RSI %K crosses above %D from below 20 | stop, 0.02 ATR above the signal bar's high | pullback low − buffer | a 15m close below the pullback low | trending up |
| `level_break_retest` | a close above the prior-day high within the last 6 bars; this bar trades back to within 0.25 ATR of it and closes above | stop above the bar's high | min(bar low, prior-day high) − buffer | a 15m close back below the prior-day high | trending up, range |
| `sweep_reclaim` | the bar trades below the prior-day low or the 20-bar low, and closes back above it | stop above the bar's high | sweep low − buffer | a 15m close back below the swept level | any (counter-trend when against the 1h trend; needs its own backtest then) |
| `vwap_reclaim` | three closes below VWAP, then a close above it on volume ≥ 1.2× the 20-bar average (price only on feeds without volume) | stop above the bar's high | reclaim bar low − buffer | a 15m close back below VWAP | trending up, range |
| `squeeze_breakout` | Bollinger width (20, 2) in its lowest 10% of the last 100 bars within the last 5 bars, then a close above the upper band with RVOL ≥ 1.5 | market | low of the last 6 bars − buffer | a 15m close back inside the bands | range, trending up |
| `range_reversion` | price within 0.25 ATR of the 20-bar low and Stochastic RSI crosses up from below 20; target = range midpoint | stop above the bar's high | 20-bar low − buffer | a 15m close below the range low | range only |

## Invest mode

`weekly_trend_daily_pullback`: weekly regime trending up; a daily low in the last 5 sessions within 0.5 ATR of the
20- or 50-day EMA; daily Stochastic RSI crosses up from below 30. Stop: below the last daily swing low / 50-day EMA less
0.5 ATR. Target: last daily swing high, or 2R. The card states the thesis (weekly and daily regime, earnings-quality
verdict), a valuation check (PEG, FCF yield when statements are available) and the invalidation (weekly close below the
50-day EMA or the swing low). Fundamentals aren't point-in-time, so replays of invest mode use the technical rules only.

## Position management (`manage`)

Given side, entry, stop (optional) and target 1 (optional): EXIT on a 15m close beyond the stop, at the time stop, or
on an opposite setup with a proven edge; TRIM 50% at target 1 and move the stop to breakeven; move the stop to
breakeven at +1R and to the last 6-bar swing at +2R; warn before a release within 30 minutes; ADD only with a proven
A/A+ same-side setup and the stop at breakeven or better. A stop is only ever moved closer, never further away.

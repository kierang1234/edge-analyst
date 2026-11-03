# Accuracy testing (2 Nov 2026)

Run from the project root: `.venv/bin/python research/consistency_audit.py`, `research/bias_study.py <15m|1h|4h|d_fut|d_stk|w>`, `research/rule_study.py <15m|1h>`.

## 1. Consistency audit (every market + 8 stocks)
Checks: stop on the right side of entry, TP1/TP2 beyond entry in order, R:R matches the prices shown, risk 0.5-4 ATR,
chart's last close vs the live price, today's high/low vs price, VWAP inside today's range, PDC inside PDH/PDL,
LONG/SHORT on the correct side of VWAP, data age, invest levels in order.
- Fixed: R:R was computed from unrounded prices (EURUSD showed 2.0 vs 2.13).
- Fixed: US index 5m/15m bias used futures bars ~15 min late; the newest cash bars are now appended in-session.
- Fixed: bad futures ticks (a 29,562 print in a 28,300 market) are capped before charts, levels and bias.
- Fixed: the live status said "STOP HIT" for breakout plans that had never triggered; it now tracks whether an entry happened.
- Known: DAX/FTSE/VIX run ~15-20 min late on Yahoo; CME futures 10-15 min. The app labels the delay.

## 2. Does the bias predict the next move? (forward return in ATRs, share of up moves)
| Timeframe | Strong Bear | Strong Bull | Verdict |
|---|---|---|---|
| 15m (60d, 12 markets), +16 bars | -0.23 ATR, 49.8% up | -0.13 ATR, 47.4% up | no edge |
| 1H (2y, 12 markets), +24 bars | +0.12, 53.7% | +0.23, 51.3% | no directional edge (slight mean reversion in hit rate) |
| 4H (2y), +30 bars | +0.44, 55.1% | +0.30, 52.6% | no edge, slight mean reversion |
| Daily markets, +20 days | +0.39, 56.5% | +0.63, 58.1% | weak trend edge |
| Daily stocks, +20 days | +0.68, 57.8% | +0.74, 57.8% | none |
| Weekly (markets + stocks), +13 weeks | +0.61, 60.9% | +1.07, 64.4% | modest trend edge |

Changes: invest bias weights moved to Weekly 45% / Daily 25% / Monthly 25% / 1H 5% (was 30/35/20/15). The site now
says intraday readings are for timing, not direction.

## 3. Day-trade direction rules as simulated trades (avg result in R per trade, standard error)
1H bars, 2 years, 12 markets, stop 1.2 ATR, TP 2R, 8-bar window:
| Rule | n | avg R |
|---|---|---|
| Current long (HTF>=2, LTF>=0, above VWAP) | 37,201 | +0.028 (±0.006) |
| ...and weekly not bearish | 29,892 | +0.032 |
| ...but weekly bearish | 7,309 | +0.013 |
| Current short (HTF<=-2, LTF<=0, below VWAP) | 27,051 | 0.000 |
| ...and weekly not bullish | 11,560 | +0.036 |
| ...but weekly bullish | 15,491 | -0.027 |

15m bars, 60 days: current short +0.036 -> +0.057 with the weekly filter; against the weekly trend -0.082 (longs).

Change: LONG/SHORT now also require the weekly trend not to be against the trade; otherwise the call is WAIT with
an explanation. The scan penalises counter-weekly setups and the live status downgrades them.

Honest bottom line: even the best intraday rules average only a few hundredths of an R per trade before spreads.
The day-trade signals are a disciplined framework, not a proven money-maker; position sizing and skipping
counter-trend trades matter more than any single signal.

## Trade plans after spreads, out-of-sample (plan_study.py, Nov 2026)

16 scan markets x 5 holding times. Rules: entry {trend continuation, pullback to 21-EMA, 20-bar breakout}
x {no filter, weekly trend not against} x stop {0.75, 1, 1.5, 2 ATR} x target {1, 1.5, 2, 3R}, both sides.
One trade at a time, entry next bar's open, typical CFD spread charged, gaps through the stop filled at the open.
Chosen on the first 60% of each history, judged on the last 40%.

| Hold | Old plan (trend, 1.5 ATR, 2R) | Best plan in-sample | Same plan out-of-sample |
|---|---|---|---|
| 15 min | -0.27R | breakout, 2 ATR, 3R: -0.18R | -0.20R |
| 1 hour | -0.15R | trend, 2 ATR, 3R: -0.11R | -0.10R |
| A few hours | -0.04R | breakout + weekly, 2 ATR, 3R: -0.01R | -0.03R |
| 1 day | -0.05R | breakout + weekly, 2 ATR, 3R: +0.01R | -0.05R |
| 1 week | +0.03R | breakout + weekly, 1 ATR, 3R: +0.12R | **+0.06R (longs +0.10R)** |

Before spreads the intraday rules were about 0R; the spread turns them negative (worst on 15m, where stops are small).
Tuning the plan per market looked great in-sample and lost out-of-sample (overfitting), so the scan now uses one plan
per holding time and only trusts a single market's record if it made money in both halves of its history.

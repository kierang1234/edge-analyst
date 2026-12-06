# My strategy rules (read by the AI critic)

The critic, devil's advocate and judge read this file every time they review a setup (`quantscreen/agents/graph.py`). Edit it in
any text editor; no code changes are needed. Keep it short: the whole file goes into each request, and free models have small
context windows. The full rulebook is `docs/strategy-rulebook.md`; this is the checklist taken from it.

Fill in or change anything in [brackets].

## 1. Hard rules (any one broken = SKIP, score 3 or less)
- The data is fresh: the evidence's `data.stale` is false. Stale data means I can't see the market, so no trade.
- R:R to the final target is at least [2] after costs (`rr_after_costs`).
- No high-impact news (CPI, NFP, FOMC, GDP, the market's own earnings) within [30] minutes (`events`).
- The stop is beyond the swept level or the structure, not inside noise. A stop tighter than about [0.5] × the 15m ATR is a red flag.
- Not late: price hasn't already run 0.25R or more past the entry towards the target.
- Same-day trade: it must be able to reach T1 before my 21:00 UK close-out. Hold 1–5 days only when the setup says so.

## 2. My ICT checklist (each one met adds to the score)
1. **Liquidity sweep:** an Asia or London high/low (`sessions`), the previous day's high/low, or an equal high/low was swept, and a candle
   closed back inside.
2. **Break of structure:** a candle CLOSED beyond the last swing in the trade's direction (`structure` on the 15m / 1h).
3. **Entry zone:** an order block, FVG or IFVG left by the displacement, with entry on the retest (not the break).
4. **Higher-timeframe agreement:** the 1h and daily trend / structure point the same way as the trade, or the trade is a clean
   reversal from a daily draw on liquidity.
5. **Premium / discount:** longs from discount (below the range's 50%), shorts from premium.
6. **Session timing:** NY AM 09:30–12:00 ET or NY PM 13:30–16:00 ET; best windows 09:50–10:10 and 13:50–14:10 ET.
7. **Momentum and volume:** Stoch RSI turning from an extreme in the trade's direction; volume at or above its 20-bar average on the break.
8. **SMT divergence** (US100 vs US500), when the evidence includes it.
9. **Power of 3:** accumulation (Asia), manipulation (the London or NY-open sweep), distribution (the move I'm trading).
10. **A clear draw:** the target is the opposite session high/low or a 1h/4h swing.

## 3. How to score
- 9–10: every hard rule met and 7+ checklist items, with clean evidence.
- 7–8: hard rules met and 5–6 items.
- 5–6: hard rules met but key items missing (no sweep, or no BOS, or against the 1h trend).
- 0–4: a hard rule broken, or the evidence is missing or contradicts the setup.
- TAKE only at 7+, WAIT when it might become valid (armed, waiting for the retest), SKIP otherwise.

## 4. What my testing found (the critic must weigh this; never ignore it)
- Every intraday ICT model tested in Edge Analyst has LOST money after Trading 212 costs: S24–S60, the U1–U19 rulebook strategies,
  and X1603 on its locked years. Many lost before costs too. A setup with a negative record (`history_text`) is information, not a trade.
- My own winners came from entering AT the setup's price on the retest. Most of my losers came from entering early (before the retest)
  or late (chasing). Weigh `yours_caution` heavily.
- Win rates exist only where `history_text` gives them. Don't invent one.
- Tight stops on CFDs lose a lot to the spread.

## 5. My notes (add lessons here as you learn them)
- [e.g. "No longs on US100 when the daily is bearish and price is below the London low."]

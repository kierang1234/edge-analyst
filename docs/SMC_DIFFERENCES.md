# Rulebook building blocks vs the existing SMC code (29 Nov 2026)

The new library is `quantscreen/engine/smc/blocks.py`. It follows `docs/strategy-rulebook.md` Part B exactly and is unit-tested in
`tests/test_smc_blocks.py`.

The existing detectors are left unchanged, because emails and forward tests pin them:

- `quantscreen/notify/smc.py`, which mirrors `app/static/smc.js` (the chart and email drawings);
- `quantscreen/bt/ict.py`, used by book strategies S24-S60.

| Block | Rulebook (new library) | `notify/smc.py` / `smc.js` | `bt/ict.py` |
|---|---|---|---|
| Swing | 2 candles each side, strictly higher/lower; known 2 candles later | 3 each side, ties allowed, not causal (marks are drawn after the fact) | `swing_n` (2), strict, causal: matches |
| Sweep | ≥ 0.05 ATR beyond the level, then a CLOSE back inside within 3 candles (the piercing candle counts); otherwise it's a run | the same candle wicks through and closes back; no minimum distance | wick + close back on one bar, no ATR minimum |
| BOS / CHoCH | a CLOSE beyond the last confirmed swing; each swing breaks once; CHoCH = the first break against the previous BOS | the same idea, on k=3 swings | a close above the last confirmed swing high |
| Displacement | a body ≥ 1.2 ATR, or 3 candles in a row | not checked | not checked |
| Order block | the last opposite candle before the move's start (up to 5 back), full candle [default]; dead on a close through | the last opposite candle up to 12 bars back from the BOS, full candle; dead on a close through | not used the same way |
| FVG | ≥ 0.15 ATR; CE = midpoint; filled when traded right through; becomes an IFVG on a CLOSE through the far side | ≥ 0.15 ATR, but the gap shrinks as price trades into it and dies on a wick through | FVG/IFVG, from the ICT book rules |
| Equal highs/lows | within 0.1 ATR | within 0.15 ATR | not used |
| Breaker | a dead OB whose break made an opposite BOS within 20 bars | none | none |
| BPR, golden zone, pressure candle, daily bias by closes, SMT, AMD accumulation, session profiles | implemented | none | none |

Sessions are converted from New York time with the timezone database (`session_of`, `trading_day`), so the weeks when the US and
Europe change clocks on different dates are right (tested on 9 Mar 2026). The Asia session (20:00-24:00 ET) belongs to the NEXT
trading day.

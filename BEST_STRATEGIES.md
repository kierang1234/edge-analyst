# Best strategies (test ladder)

Built 2026-12-26 00:38 UTC by `python -m quantscreen.book ladder` from the results files. PASS = average R after costs above 0 with the 95% interval above 0; POSITIVE = above 0 but the interval includes 0; FAIL = 0 or below. CONSISTENT = nothing below 0, 2+ PASS including unseen data (new markets, earlier years or the locked years) and positive since 2010. Re-running the same data is not a new test.

A strategy's history is not a forecast. Live virtual trades are progress until each strategy's own judgement at 100 trades. Only the CONSISTENT set is a candidate for callouts.

## Ranked: never failed on unseen data, passed at least one unseen-data test

Ranked by the worst 95% lower bound across unseen-data tests (most cautious first). Average R is per trade after costs; holds differ.

| # | Strategy | Verdict | Hold | Unseen trades | Unseen avg R | Worst lower 95% | Since 2010 | Live virtual | Costs |
|---|---|---|---|---|---|---|---|---|---|
| 1 | B3 Index momentum rotation (top 3) | CONSISTENT | months | 572 | +0.517R | +0.137R | +0.226R | 0 (too few to judge) | CFD |
| 2 | N4 Halloween (hold Nov-Apr) | CONSISTENT | 6 months | 547 | +0.713R | +0.118R | +0.258R | 0 (too few to judge) | CFD |
| 3 | ETF-TREND Monthly ETF trend | CONSISTENT | months | 1806 | +0.578R | +0.098R |  | 4 (too few to judge) | Invest shares |
| 4 | E24 Turn of the month | CONSISTENT | ~4 days | 6632 | +0.091R | +0.039R | +0.002R | 0 (too few to judge) | CFD |
| 5 | C2 52-week-high momentum | CONSISTENT | weeks | 2401 | +0.074R | +0.032R | +0.002R | 1 (too few to judge) | CFD |
| 6 | B1 Pre-holiday (2 days) | CONSISTENT | 2 days | 4269 | +0.046R | +0.025R | +0.050R | 0 (too few to judge) | CFD |
| 7 | X2501 Breakout long hold (20-day high, 4 ATR trail) | CONSISTENT | weeks to months | 5028 | +0.277R | +0.022R | +0.032R | 0 (too few to judge) | Invest shares |
| 8 | C3 Sector rotation | PROMISING, NOT CONFIRMED | months | 273 | +0.200R | +0.018R |  | 0 (too few to judge) | Invest shares only (as CFDs it loses) |
| 9 | TREND Monthly index trend | HELD UP, FADED SINCE 2010 | months | 453 | +0.907R | -0.173R | -0.003R | 0 (too few to judge) | CFD |

## Every strategy that showed +R, and every test

### X2501 Breakout long hold (20-day high, 4 ATR trail): CONSISTENT (6 of 6 tests passed); locked years: T-bill ETFs BIL/SHV inflate R (+0.24R without the cash-like ETFs) and 2025 alone carries them; no better than random holds there. Unseen indices and commodities: most of the gain is before 2010 (+0.03R a trade since)
- PASS: Walk-forward, development 2010-2023 (40 ETFs): 1785 trades, +0.145R (95% +0.044 to +0.244)
- PASS: Walk-forward, development 2010-2023 (140 ETFs): 5990 trades, +0.182R (95% +0.072 to +0.308)
- PASS: Locked years 2024-2026, one look (140 ETFs): 1286 trades, +0.418R (95% +0.181 to +0.683)
- PASS: 15 international indices 1979-2026 (one look): 1717 trades, +0.268R (95% +0.172 to +0.364)
- PASS: US indices 1962-2009 (one look): 461 trades, +0.492R (95% +0.283 to +0.709)
- PASS: 17 commodity futures 1998-2026 (one look): 1564 trades, +0.107R (95% +0.022 to +0.192)
- Since 2010: 1794 trades, +0.032R
- Live virtual: 0 trades (too few to judge)

### ETF-TREND Monthly ETF trend: CONSISTENT (3 of 3 tests passed)
- PASS: Walk-forward, development (40 ETFs): 420 trades, +0.367R (95% +0.073 to +0.703)
- PASS: Walk-forward, development (140 new ETFs): 1396 trades, +0.478R (95% +0.098 to +0.892)
- PASS: Locked years 2024-2026, one look (pooled): 410 trades, +0.920R (95% +0.318 to +1.496)
- Live virtual: 4 trades (too few to judge)

### B3 Index momentum rotation (top 3): CONSISTENT (2 of 2 tests passed); unseen indices: one Mexican trade (2003-07, +69R) is 36% of the total (+0.44R without it), and since 2010 those markets made +0.18R over 154 trades with an interval that includes zero
- PASS: 8 index CFDs, whole history 1960-2026 (rule fixed before): 286 trades, +0.356R (95% +0.137 to +0.624)
- PASS: 11 unseen international indices 1979-2026 (round 46, one look): 286 trades, +0.678R (95% +0.279 to +1.277)
- Since 2010: 132 trades, +0.226R
- Live virtual: 0 trades (too few to judge)

### E24 Turn of the month: CONSISTENT (2 of 3 tests passed); barely positive since 2010 (+0.002R over 3030 trades)
- POSITIVE: Walk-forward, development (US indices): 860 trades, +0.023R (95% -0.045 to +0.090)
- PASS: 15 international indices: 6012 trades, +0.078R (95% +0.039 to +0.119)
- PASS: US indices 1960-1992: 620 trades, +0.209R (95% +0.132 to +0.286)
- Since 2010: 3030 trades, +0.002R
- Live virtual: 0 trades (too few to judge)

### N4 Halloween (hold Nov-Apr): CONSISTENT (2 of 3 tests passed)
- POSITIVE: Walk-forward, development (US indices): 60 trades, +0.646R (95% -0.120 to +1.400)
- PASS: 15 international indices: 493 trades, +0.658R (95% +0.252 to +1.091)
- PASS: US indices 1960-1992: 54 trades, +1.218R (95% +0.118 to +2.566)
- Since 2010: 240 trades, +0.258R
- Live virtual: 0 trades (too few to judge)

### C2 52-week-high momentum: CONSISTENT (2 of 3 tests passed); barely positive since 2010 (+0.002R over 1657 trades)
- POSITIVE: Development (US proxies): 628 trades, +0.049R (95% -0.004 to +0.108)
- PASS: 15 international indices: 2202 trades, +0.063R (95% +0.032 to +0.096)
- PASS: US indices, early years: 199 trades, +0.191R (95% +0.055 to +0.357)
- Since 2010: 1657 trades, +0.002R
- Live virtual: 1 trades (too few to judge)

### B1 Pre-holiday (2 days): CONSISTENT (2 of 3 tests passed)
- POSITIVE: Development (US proxies): 1066 trades, +0.016R (95% -0.013 to +0.046)
- PASS: US indices, early years: 461 trades, +0.099R (95% +0.054 to +0.144)
- PASS: 15 international indices, own holidays (amendment 8, one look): 3808 trades, +0.040R (95% +0.025 to +0.054)
- Since 2010: 628 trades, +0.050R
- Live virtual: 0 trades (too few to judge)

### TREND Monthly index trend: HELD UP, FADED SINCE 2010 (1 of 2 tests passed)
- PASS: 15 international indices: 407 trades, +0.928R (95% +0.388 to +1.601)
- POSITIVE: US indices 1960-1992: 46 trades, +0.722R (95% -0.173 to +1.685)
- Since 2010: 246 trades, -0.003R
- Live virtual: 0 trades (too few to judge)

### X4401 Earnings-announcement premium (buy 5 sessions before the predicted report): PROMISING, NOT CONFIRMED (2 of 3 tests passed)
- PASS: Walk-forward, development 2010-2023 (today's members): 4103 trades, +0.068R (95% +0.046 to +0.089)
- PASS: Point-in-time Nasdaq-100 members 2010-2023: 2743 trades, +0.067R (95% +0.041 to +0.094)
- POSITIVE: Locked years 2024-2026, one look: 1078 trades, +0.025R (95% -0.020 to +0.068)
- Live virtual: not tracked

### C3 Sector rotation: PROMISING, NOT CONFIRMED (1 of 1 tests passed)
- PASS: 9 sector ETFs 1999-2026, as Invest shares (as CFDs: -0.71R, batch3.json): 273 trades, +0.200R (95% +0.018 to +0.412)
- Live virtual: 0 trades (too few to judge)

### X702 ICT search X702: PROMISING, NOT CONFIRMED (1 of 2 tests passed)
- PASS: Walk-forward, development 2016-2023: 132 trades, +0.337R (95% +0.157 to +0.512)
- POSITIVE: Locked years 2024-2026, one look: 18 trades, +0.130R (95% -0.293 to +0.561)
- Live virtual: 1 trades (too few to judge)

### S4 Government contract follow (book): PROMISING, NOT CONFIRMED (1 of 1 tests passed)
- PASS: Walk-forward 2014-2026, filings stocks: 2291 trades, +0.090R (95% +0.030 to +0.150)
- Live virtual: 11 trades (too few to judge)

### E22 Weekly trend, daily pullback: PROMISING, NOT CONFIRMED (0 of 3 tests passed)
- POSITIVE: Walk-forward, development (US indices): 560 trades, +0.089R (95% -0.005 to +0.180)
- POSITIVE: 15 international indices: 2462 trades, +0.028R (95% -0.019 to +0.077)
- POSITIVE: US indices 1960-1992: 283 trades, +0.061R (95% -0.064 to +0.178)
- Since 2010: 1327 trades, -0.029R
- Live virtual: 0 trades (too few to judge)

### E21a Daily trend, <=5 days: PROMISING, NOT CONFIRMED (0 of 3 tests passed)
- POSITIVE: Walk-forward, development (US indices): 1232 trades, +0.006R (95% -0.062 to +0.075)
- POSITIVE: 15 international indices: 13740 trades, +0.025R (95% -0.001 to +0.050)
- POSITIVE: US indices 1960-1992: 1340 trades, +0.055R (95% -0.008 to +0.126)
- Since 2010: 7177 trades, -0.039R
- Live virtual: 4 trades (too few to judge)

### B2 Options-expiry week (with trend): PROMISING, NOT CONFIRMED (0 of 3 tests passed); barely positive since 2010 (+0.016R over 2672 trades)
- POSITIVE: Development (US proxies): 1011 trades, +0.046R (95% -0.005 to +0.098)
- POSITIVE: 15 international indices: 3822 trades, +0.029R (95% -0.009 to +0.064)
- POSITIVE: US indices 1983-1992: 182 trades, +0.023R (95% -0.109 to +0.159)
- Since 2010: 2672 trades, +0.016R
- Live virtual: 8 trades (too few to judge)

### S2 Tight-base breakout (book): PROMISING, NOT CONFIRMED (0 of 1 tests passed)
- POSITIVE: Walk-forward 2017-2026, today's stocks: 25632 trades, +0.032R (95% +0.000 to +0.066)
- Live virtual: 0 trades (too few to judge)

### S3 Insider buy follow (book): PROMISING, NOT CONFIRMED (0 of 1 tests passed)
- POSITIVE: Walk-forward 2014-2026, filings stocks: 1102 trades, +0.056R (95% -0.017 to +0.127)
- Live virtual: 0 trades (too few to judge)

### E20 Index dip-buy: FAILED ON UNSEEN DATA (2 of 3 tests passed)
- PASS: Walk-forward, development (US indices): 548 trades, +0.068R (95% +0.007 to +0.128)
- PASS: 15 international indices 1980-2026: 3757 trades, +0.030R (95% +0.005 to +0.055)
- FAIL: US indices 1963-1992: 443 trades, -0.029R (95% -0.098 to +0.036)
- Since 2010: 1978 trades, +0.024R
- Live virtual: 0 trades (too few to judge)

### N3 Turnaround Tuesday: FAILED ON UNSEEN DATA (2 of 3 tests passed)
- PASS: Walk-forward, development (US indices): 508 trades, +0.061R (95% +0.022 to +0.099)
- PASS: 15 international indices: 4049 trades, +0.025R (95% +0.008 to +0.040)
- FAIL: US indices 1962-1992: 328 trades, -0.025R (95% -0.062 to +0.009)
- Since 2010: 1666 trades, +0.022R
- Live virtual: 6 trades (too few to judge)

### E34 Daily index ensemble: FAILED ON UNSEEN DATA (1 of 3 tests passed)
- PASS: Walk-forward, development (US indices): 497 trades, +0.118R (95% +0.041 to +0.194)
- FAIL: 15 international indices: 3068 trades, -0.003R (95% -0.038 to +0.032)
- FAIL: US indices 1960-1992: 366 trades, -0.017R (95% -0.096 to +0.068)
- Live virtual: not tracked

### S43 ICT OTE (book): FAILED ON UNSEEN DATA (1 of 2 tests passed)
- PASS: Walk-forward 2017-2026 (8 CFD proxies): 215 trades, +0.167R (95% +0.023 to +0.308)
- FAIL: New CFD-proxy markets (one look): 98 trades, -0.218R (95% -0.413 to -0.019)
- Live virtual: 0 trades (too few to judge)

### X1603 Your sweep + FVG equilibrium model: FAILED ON UNSEEN DATA (1 of 2 tests passed)
- PASS: Walk-forward, development 2018-2023: 148 trades, +0.154R (95% +0.021 to +0.277)
- FAIL: Locked years 2024-2026, one look: 61 trades, -0.065R (95% -0.301 to +0.164)
- Live virtual: not tracked

### S25 ICT sweep + FVG (book): FAILED ON UNSEEN DATA (0 of 2 tests passed)
- POSITIVE: Walk-forward 2017-2026 (8 CFD proxies): 66 trades, +0.110R (95% -0.127 to +0.352)
- FAIL: New CFD-proxy markets (one look): 47 trades, -0.125R (95% -0.398 to +0.145)
- Live virtual: 0 trades (too few to judge)

### S26 ICT sweep + IFVG (book): FAILED ON UNSEEN DATA (0 of 2 tests passed)
- POSITIVE: Walk-forward 2017-2026 (8 CFD proxies): 133 trades, +0.050R (95% -0.105 to +0.205)
- FAIL: New CFD-proxy markets (one look): 72 trades, -0.173R (95% -0.383 to +0.038)
- Live virtual: 0 trades (too few to judge)


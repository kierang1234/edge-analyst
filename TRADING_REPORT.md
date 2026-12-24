# Trading report

Built 2026-12-24 11:52 UTC by `python -m quantscreen.book trading-report`. R = result against the planned risk, after costs.

**Nothing is proven yet, so the system's answer is still "no trade" with real money. CONSISTENT means a rule held up on data it wasn't built on; it is not proof.**

## 1. What made money on historical data

Rules that never failed on data they weren't built on, most cautious first. Average R isn't comparable across different holds.

| Strategy | Verdict | Hold | Unseen trades | Average | Worst lower 95% | Since 2010 | Virtual trades closed |
|---|---|---|---|---|---|---|---|
| B3 Index momentum rotation (top 3) | CONSISTENT | months | 572 | +0.517R | +0.137R | +0.226R | 0 |
| N4 Halloween (hold Nov-Apr) | CONSISTENT | 6 months | 547 | +0.713R | +0.118R | +0.258R | 0 |
| ETF-TREND Monthly ETF trend | CONSISTENT | months | 1806 | +0.578R | +0.098R | – | 4 |
| E24 Turn of the month | CONSISTENT | ~4 days | 6632 | +0.091R | +0.039R | +0.002R | 0 |
| C2 52-week-high momentum | CONSISTENT | weeks | 2401 | +0.074R | +0.032R | +0.002R | 1 |
| B1 Pre-holiday (2 days) | CONSISTENT | 2 days | 4269 | +0.046R | +0.025R | +0.050R | 0 |
| X2501 Breakout long hold (20-day high, 4 ATR trail) | CONSISTENT | weeks to months | 5028 | +0.277R | +0.022R | +0.032R | 0 |
| C3 Sector rotation | PROMISING, NOT CONFIRMED | months | 273 | +0.200R | +0.018R | – | 0 |
| TREND Monthly index trend | HELD UP, FADED SINCE 2010 | months | 453 | +0.907R | -0.173R | -0.003R | 0 |

- **B3**: unseen indices: one Mexican trade (2003-07, +69R) is 36% of the total (+0.44R without it), and since 2010 those markets made +0.18R over 154 trades with an interval that includes zero
- **E24**: barely positive since 2010 (+0.002R over 3030 trades)
- **C2**: barely positive since 2010 (+0.002R over 1657 trades)
- **X2501**: locked years: T-bill ETFs BIL/SHV inflate R (+0.24R without the cash-like ETFs) and 2025 alone carries them; no better than random holds there. Unseen indices and commodities: most of the gain is before 2010 (+0.03R a trade since)

**Intraday setups on the CFD markets lose:** 6925 replayed trades, 2016-2026, won 36.8%, -0.204R a trade.

## 2. What the virtual trades did

3593 settled trades (to 2026-12-24 09:01 UK): won 38.3%, -0.235R a trade, -844.6R in all, 95% range -0.332R to -0.138R: **NOT WORKING**. No strategy is flagged WORKING.

| Group | Trades | Won | Average | 95% range | Verdict |
|---|---|---|---|---|---|
| Your rulebook (U17, H1) | 65 | 50.8% | +0.178R | -0.297R to +0.652R | POSITIVE, NOT CLEAR |
| Scan cards | 605 | 45.3% | -0.053R | -0.168R to +0.062R | LOSING, NOT CLEAR |
| Live scanner setups | 124 | 36.3% | -0.110R | -0.400R to +0.180R | LOSING, NOT CLEAR |
| Forward tests (strategy book, frozen) | 2719 | 36.6% | -0.291R | -0.417R to -0.165R | NOT WORKING |
| Short-term daily trial | 61 | 32.8% | -0.296R | -0.745R to +0.152R | LOSING, NOT CLEAR |
| more | 9 | 77.8% | +0.176R | -0.017R to +0.369R | TOO FEW TO JUDGE |
| Best strategies (daily) | 6 | 33.3% | -0.109R | -0.306R to +0.088R | TOO FEW TO JUDGE |
| Research strategies | 4 | 0.0% | -0.718R | -0.718R to -0.718R | TOO FEW TO JUDGE |
| rb.U17.rulebook | 36 | 50.0% | +0.153R | -0.293R to +0.598R | POSITIVE, NOT CLEAR |
| fwd.S25.nasdaq_stocks | 40 | 40.0% | -0.225R | -0.391R to -0.060R | NOT WORKING |
| fwd.S26.nasdaq_stocks | 69 | 34.8% | -0.269R | -0.431R to -0.107R | NOT WORKING |
| fwd.S6.etfs_1h | 53 | 34.0% | -0.320R | -0.579R to -0.061R | NOT WORKING |
| fwd.S24.nasdaq_stocks | 36 | 38.9% | -0.357R | -0.610R to -0.105R | NOT WORKING |
| fwd.S8.etfs_1h | 71 | 42.3% | -0.388R | -0.701R to -0.074R | NOT WORKING |
| fwd.S34.nasdaq_stocks | 65 | 41.5% | -0.474R | -0.722R to -0.227R | NOT WORKING |
| fwd.S31.stocks | 75 | 22.7% | -0.619R | -0.868R to -0.370R | NOT WORKING |
| fwd.S1.stocks | 324 | 14.8% | -0.690R | -0.866R to -0.515R | NOT WORKING |
| fwd.S7.etfs_1h | 39 | 20.5% | -0.821R | -1.136R to -0.506R | NOT WORKING |
| fwd.S30.stocks | 91 | 2.2% | -1.071R | -1.184R to -0.957R | NOT WORKING |

Positive but under 30 trades (far too few to judge): rb.H1.rulebook +0.208R (29), short.B2.short +0.049R (19), live.S26.base +0.100R (16), fwd.S21.stocks_filings +0.358R (14), fwd.X1701.cfd_proxies +0.042R (13), fwd.S6.indices_1h +0.369R (9), more.B2.more +0.254R (8), live.S26.bias +0.539R (7), fwd.S33.etfs +0.543R (6), fwd.S29.cfd_proxies +0.249R (5).

## 3. Trades from the best-supported strategies

| Strategy | Market | Since | Entry | Stop | Now | Way out | Kind |
|---|---|---|---|---|---|---|---|
| B3 | US30 | 2026-12-01 | 50771.17 | 46374.25 | -0.15R | re-ranked at each month-end | virtual trade |
| B3 | DE40 | 2026-12-01 | 25558.6 | 23531.62 | +0.37R | re-ranked at each month-end | virtual trade |
| B3 | UK100 | 2026-12-01 | 10694.3 | 10115.48 | +0.37R | re-ranked at each month-end | virtual trade |
| X2501 | AGG | 2026-10-23 | 95.76 | 95.05 | -0.29R | trailing stop | rule's current holding |
| X2501 | ARKK | 2026-12-21 | 77.8 | 70.4 | -0.14R | trailing stop | rule's current holding |
| X2501 | BND | 2026-10-23 | 71.03 | 70.5 | -0.29R | trailing stop | rule's current holding |
| X2501 | FDN | 2026-12-18 | 275.25 | 259.25 | +0.44R | trailing stop | rule's current holding |
| X2501 | HACK | 2026-12-04 | 141.09 | 128.81 | +0.60R | trailing stop | rule's current holding |
| X2501 | IBB | 2026-12-03 | 226.21 | 208.74 | -0.27R | trailing stop | rule's current holding |
| X2501 | IGV | 2026-12-21 | 105.65 | 96.44 | -0.22R | trailing stop | rule's current holding |
| X2501 | INDA | 2026-11-03 | 48.82 | 51.39 | +2.20R | trailing stop | rule's current holding |
| X2501 | ITA | 2026-12-04 | 73.84 | 68.77 | +0.29R | trailing stop | rule's current holding |
| X2501 | IYZ | 2026-12-04 | 40.32 | 40.36 | +1.23R | trailing stop | rule's current holding |
| X2501 | JETS | 2026-11-05 | 29.39 | 26.59 | -0.43R | trailing stop | rule's current holding |
| X2501 | LQD | 2026-10-23 | 103.58 | 102.34 | -0.29R | trailing stop | rule's current holding |
| X2501 | MBB | 2026-10-23 | 91.07 | 90.18 | -0.15R | trailing stop | rule's current holding |
| X2501 | SKYY | 2026-12-09 | 154.97 | 141.03 | +0.40R | trailing stop | rule's current holding |
| X2501 | SOXX | 2026-12-18 | 145.73 | 123.46 | -0.12R | trailing stop | rule's current holding |
| X2501 | SPTL | 2026-10-23 | 24.85 | 24.31 | -0.53R | trailing stop | rule's current holding |
| X2501 | TLT | 2026-10-23 | 81.45 | 79.44 | -0.62R | trailing stop | rule's current holding |
| X2501 | UNG | 2026-12-11 | 11.29 | 9.76 | -0.62R | trailing stop | rule's current holding |
| X2501 | VCIT | 2026-10-23 | 78.95 | 78.29 | -0.19R | trailing stop | rule's current holding |
| X2501 | VOX | 2026-12-02 | 187.19 | 180.59 | +0.78R | trailing stop | rule's current holding |
| X2501 | XBI | 2026-12-01 | 159.9 | 146.3 | -0.18R | trailing stop | rule's current holding |
| X2501 | XLC | 2026-12-02 | 111.28 | 106.48 | +0.69R | trailing stop | rule's current holding |
| X2501 | XLK | 2026-12-22 | 164.99 | 150.26 | +0.12R | trailing stop | rule's current holding |
| X2501 | XPH | 2026-12-03 | 69.29 | 64.12 | -0.11R | trailing stop | rule's current holding |
| X2501 | XSD | 2026-12-18 | 444.09 | 385.85 | -0.14R | trailing stop | rule's current holding |

**ETF-TREND** after the 2026-11-30 month-end: new buys BNDX, JETS, VCR, XLY; holds BIL, BKLN, DBE, DBO, DVY, EWD, EWL, GSG, HACK, IBB, ICF, IJR, IWB, IWD, IWR, IWS, IYF, IYH, IYR, IYT, KIE, PPH, QUAL, RSP, RWR, SCHD, SDY, SHV, SHY, SKYY, SPLV, USMV, USO, UUP, VCSH, VDC, VDE, VFH, VHT, VIG, VLUE, VNQ, VTI, VTV, VYM, XBI, XLB, XLE, XLF, XLP, XLRE, XLV, XOP, XPH, XRT.

**Next dated entries**

| Strategy | Market | In | Out | Stop |
|---|---|---|---|---|
| E24 | QQQ, SPY, DIA, IWM | the open of 2026-12-30 | the close of 2027-01-06 (trading day 3) | 3 ATR(14) from the fill |
| B1 | US500, US100, US30, US2000 | the open of 2026-12-30 | the close of 2026-12-31 | 3 ATR(14) from the fill |
| B3 and ETF-TREND | 8 index CFDs / 180 ETFs | re-ranked after the month's last close | next month-end | set at entry |

N4 Halloween isn't virtually held: this season began on 2 November, before its virtual test started.

## 4. Can direction be predicted?

Registered test `research/direction/prereg.json`, daily bars, forecasts 2005-2023 (development). The question: does a model beat simply quoting how often the market rose before?

| Group | Horizon | Right side | Always "up" | Direction | 80% price range |
|---|---|---|---|---|---|
| indices | 1 day | 53.26% | 53.44% | DOES NOT BEAT THE BASE RATE | HOLDS |
| indices | 1 week | 56.44% | 56.81% | DOES NOT BEAT THE BASE RATE | HOLDS |
| indices | 1 month | 60.33% | 60.67% | DOES NOT BEAT THE BASE RATE | HOLDS |
| indices | 3 months | 63.7% | 64.32% | DOES NOT BEAT THE BASE RATE | DOES NOT HOLD |
| commodities | 1 day | 51.85% | 51.36% | DOES NOT BEAT THE BASE RATE | HOLDS |
| commodities | 1 week | 51.57% | 52.26% | DOES NOT BEAT THE BASE RATE | HOLDS |
| commodities | 1 month | 51.9% | 52.53% | DOES NOT BEAT THE BASE RATE | DOES NOT HOLD |
| commodities | 3 months | 53.93% | 55.45% | DOES NOT BEAT THE BASE RATE | DOES NOT HOLD |
| stocks | 1 day | 49.97% | 51.7% | DOES NOT BEAT THE BASE RATE | HOLDS |
| stocks | 1 week | 53.81% | 54.94% | DOES NOT BEAT THE BASE RATE | HOLDS |
| stocks | 1 month | 58.56% | 58.83% | DOES NOT BEAT THE BASE RATE | HOLDS |
| stocks | 3 months | 64.06% | 64.1% | DOES NOT BEAT THE BASE RATE | HOLDS |

The scanner's intraday direction reading, replayed 2016-2026 on 8 ETF proxies: 1h ahead right 50.1% of 388,615 readings, 4h ahead right 50.7% of 388,565 readings, eod ahead right 50.2% of 388,489 readings, 5d ahead right 51.3% of 388,011 readings. A coin flip is 50%.

## 5. Ready for real money?

Each strategy has to pass all four checks:

1. history held up on unseen data (test ladder: CONSISTENT)
2. 30+ closed virtual trades
3. virtual average above 0R after costs
4. passed its own pre-registered judgement (100 virtual trades, range above 0)

| Strategy | 1 | 2 | 3 | 4 | Ready |
|---|---|---|---|---|---|
| B3 | yes | no | no | no | **NO** |
| N4 | yes | no | no | no | **NO** |
| ETF-TREND | yes | no | no | no | **NO** |
| E24 | yes | no | no | no | **NO** |
| C2 | yes | no | no | no | **NO** |
| B1 | yes | no | no | no | **NO** |
| X2501 | yes | no | no | no | **NO** |
| C3 | no | no | no | no | **NO** |
| TREND | no | no | no | no | **NO** |

The system never places orders. Any real trade is your own decision, placed by you in Trading 212.

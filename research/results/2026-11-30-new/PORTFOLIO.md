# The strategies that held up, combined (descriptive)

Trades from the one-look replications on 15 international indices (1979-2026) and the index rotation on 8 index CFDs, after Trading 212 costs and financing. Sizing: 0.5% risk per SIGNAL, split across the markets signalling that day (so a 15-market turn of the month risks 0.5% in total, not 7.5%); P&L on the exit day. Nothing is fitted here. Markets are cash indices standing in for their CFDs.

| Strategy | Signals | R a year | % a year at 0.5% risk | Max drawdown | Losing months | Sharpe |
|---|---|---|---|---|---|---|
| Turn of the month (E24) | 788 | +1.93 | +0.97% | 6.3% | 39.4% | 0.72 |
| Monthly index trend | 206 | +4.61 | +2.30% | 8.2% | 15.6% | 0.38 |
| Index dip-buy (E20) | 2205 | +1.30 | +0.65% | 8.5% | 32.7% | 0.28 |
| Halloween Nov-Apr (N4) | 50 | +0.92 | +0.46% | 2.6% | 3.0% | 0.45 |
| Turnaround Tuesday (N3) | 1211 | +0.57 | +0.29% | 2.1% | 39.1% | 0.49 |
| Index momentum rotation (B3, top 3) | 239 | +1.67 | +0.84% | 4.7% | 14.0% | 0.42 |
| 52-week-high momentum (C2) | 1693 | +2.68 | +1.34% | 16.3% | 48.5% | 0.45 |
| **All combined** | 6392 | +13.69 | +6.85% | 16.3% | 35.3% | 0.82 |

## By era (R a year)

| Strategy | 1980-2009 | 2010-2026 |
|---|---|---|
| Turn of the month (E24) | +3.03 | -0.02 |
| Monthly index trend | +7.12 | +0.14 |
| Index dip-buy (E20) | +1.19 | +1.51 |
| Halloween Nov-Apr (N4) | +1.37 | +0.14 |
| Turnaround Tuesday (N3) | +0.51 | +0.68 |
| Index momentum rotation (B3, top 3) | +1.68 | +1.67 |
| 52-week-high momentum (C2) | +4.44 | -0.44 |
| **Combined** | +19.34 (+9.67%/yr, max DD 8.4%) | +3.68 (+1.84%/yr, max DD 16.3%) |

## Monthly correlation (2000 on)

```
                                     Turn of the month (E24)  Monthly index trend  Index dip-buy (E20)  Halloween Nov-Apr (N4)  Turnaround Tuesday (N3)  Index momentum rotation (B3, top 3)  52-week-high momentum (C2)
Turn of the month (E24)                                 1.00                 0.06                 0.29                    0.08                     0.12                                 0.06                       -0.01
Monthly index trend                                     0.06                 1.00                 0.04                    0.00                     0.07                                 0.02                       -0.03
Index dip-buy (E20)                                     0.29                 0.04                 1.00                    0.03                     0.16                                 0.12                        0.09
Halloween Nov-Apr (N4)                                  0.08                 0.00                 0.03                    1.00                     0.02                                -0.00                        0.16
Turnaround Tuesday (N3)                                 0.12                 0.07                 0.16                    0.02                     1.00                                 0.07                       -0.09
Index momentum rotation (B3, top 3)                     0.06                 0.02                 0.12                   -0.00                     0.07                                 1.00                        0.13
52-week-high momentum (C2)                             -0.01                -0.03                 0.09                    0.16                    -0.09                                 0.13                        1.00
```

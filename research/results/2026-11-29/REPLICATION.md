# Replication: every positive strategy on data it has never seen (one look)

Pre-registration: `research/replicate_positive.json` (frozen rules, nothing re-picked). After Trading 212 CFD costs (index spreads as today's % of price; estimates outside DE40 / UK100 / JP225 / US500 / US100), financing every night held, stop slippage.

| Strategy | Dataset | Trades | Won | Avg R | At 1.5x costs | 95% interval | Markets positive | Longest losing run | Verdict |
|---|---|---|---|---|---|---|---|---|---|
| E20 | international (1980-04-16 to 2026-11-19) | 3757 | 64.0% | +0.030 | +0.020 | 0.0051 to 0.0554 | 93% | 8 | **replicates** |
| E20 | us_early (1963-02-11 to 1992-12-15) | 443 | 58.2% | -0.029 | -0.038 | -0.0975 to 0.0358 | 25% | 9 | **fails** |
| E21a | international (1980-07-04 to 2026-11-20) | 13740 | 51.3% | +0.025 | +0.013 | -0.0005 to 0.0497 | 80% | 19 | **consistent** |
| E21a | us_early (1963-01-04 to 1992-12-31) | 1340 | 52.5% | +0.055 | +0.042 | -0.0084 to 0.1258 | 100% | 9 | **consistent** |
| E22 | international (1980-03-06 to 2026-11-19) | 2462 | 52.3% | +0.028 | +0.014 | -0.0187 to 0.0767 | 67% | 8 | **consistent** |
| E22 | us_early (1963-02-11 to 1992-12-16) | 283 | 53.7% | +0.061 | +0.046 | -0.0635 to 0.1781 | 75% | 5 | **consistent** |
| E24 | international (1979-07-27 to 2026-10-28) | 6012 | 57.0% | +0.078 | +0.069 | 0.0386 to 0.1191 | 100% | 8 | **replicates** |
| E24 | us_early (1962-01-29 to 1992-12-29) | 620 | 66.9% | +0.209 | +0.199 | 0.1321 to 0.2861 | 100% | 3 | **replicates** |
| E34 | international (1980-06-20 to 2026-11-19) | 3068 | 55.8% | -0.003 | -0.015 | -0.0377 to 0.0324 | 47% | 8 | **fails** |
| E34 | us_early (1963-02-11 to 1992-12-16) | 366 | 52.7% | -0.017 | -0.029 | -0.0959 to 0.0684 | 50% | 8 | **fails** |
| H1 | intraday_early (2016-01-05 to 2019-12-30) | 1209 | 41.6% | -0.067 | -0.118 | -0.1464 to 0.0142 | 0% | 13 | **fails** |
| TREND | international (1980-07-31 to 2026-07-31) | 407 | 35.4% | +0.928 | +0.753 | 0.3878 to 1.6013 | 100% | 10 | **replicates** |
| TREND | international (as shares, no financing) (1980-07-31 to 2026-07-31) | 407 | 39.6% | +1.276 | +0.753 | 0.678 to 2.0117 | 100% | 7 | **replicates** |
| TREND | us_early (1963-04-30 to 1992-10-30) | 46 | 39.1% | +0.722 | +0.527 | -0.1729 to 1.6847 | – | 7 | **consistent** |
| TREND | us_early (as shares, no financing) (1963-04-30 to 1992-10-30) | 46 | 43.5% | +1.107 | +0.527 | 0.0644 to 2.2167 | – | 7 | **consistent** |
| U17 | intraday_early (2016-01-05 to 2019-12-31) | 1996 | 40.5% | -0.101 | -0.158 | -0.1643 to -0.0432 | 0% | 17 | **fails** |
| U17 | intraday_new_markets (2016-01-05 to 2026-11-20) | 5415 | 43.4% | -0.044 | -0.072 | -0.0772 to -0.0107 | 0% | 14 | **fails** |

By market: `backtests/research/replication.json`.

## By era (same trades, split by decade; not a new look)

| Strategy | Era | Trades | Avg R after costs |
|---|---|---|---|
| E24 | 1960-89 | 701 | +0.205 |
| E24 | 1990-99 | 1284 | +0.171 |
| E24 | 2000-09 | 1617 | +0.144 |
| E24 | 2010-19 | 1800 | -0.029 |
| E24 | 2020-26 | 1230 | +0.047 |
| TREND | 1960-89 | 42 | +0.779 |
| TREND | 1990-99 | 92 | +1.924 |
| TREND | 2000-09 | 73 | +2.769 |
| TREND | 2010-19 | 156 | -0.201 |
| TREND | 2020-26 | 90 | +0.340 |
| E20 | 1960-89 | 485 | -0.011 |
| E20 | 1990-99 | 885 | +0.035 |
| E20 | 2000-09 | 852 | +0.030 |
| E20 | 2010-19 | 1148 | +0.034 |
| E20 | 2020-26 | 830 | +0.011 |
| E22 | 1960-89 | 314 | +0.028 |
| E22 | 1990-99 | 544 | +0.099 |
| E22 | 2000-09 | 560 | +0.113 |
| E22 | 2010-19 | 762 | -0.011 |
| E22 | 2020-26 | 565 | -0.054 |
| E21a | 1960-89 | 1436 | +0.086 |
| E21a | 1990-99 | 2798 | +0.097 |
| E21a | 2000-09 | 3669 | +0.082 |
| E21a | 2010-19 | 4246 | -0.036 |
| E21a | 2020-26 | 2931 | -0.043 |

**Most of the replicated edge comes from before 2010: turn of the month made +0.14 to +0.28R a trade up to 2009 but -0.03R in 2010-19 and +0.05R in 2020-26 (international); the monthly trend rule +2.2 to +2.8R in 1990-2009, -0.20R in 2010-19, +0.34R in 2020-26. Consistent with published anomalies fading once known. The forward record decides whether either still works.**

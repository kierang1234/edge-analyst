# Batch 2 (registry amendment 6): fixed rules, one look

| Strategy | Data | Trades | Won | Avg R | At 1.5x costs | 95% interval | Markets positive | Verdict |
|---|---|---|---|---|---|---|---|---|
| B1_1d | development (US proxies) | 1066 | 53.5% | -0.001 | -0.006 | -0.0188 to 0.0171 | 75% | **fails** |
| B1_1d | us_early | 466 | 67.6% | +0.067 | +0.064 | 0.0432 to 0.0896 | 100% | **replicates** |
| B1_2d | development (US proxies) | 1066 | 56.2% | +0.016 | +0.010 | -0.0135 to 0.0459 | 75% | **consistent** |
| B1_2d | us_early | 461 | 62.0% | +0.099 | +0.095 | 0.0545 to 0.1438 | 100% | **replicates** |
| B2_always | development (US proxies) | 1400 | 53.9% | +0.038 | +0.029 | -0.008 to 0.0847 | 100% | **consistent** |
| B2_always | international | 6007 | 53.2% | +0.022 | +0.015 | -0.0111 to 0.0574 | 93% | **consistent** |
| B2_always | us_early (1983-92) | 269 | 53.2% | +0.034 | +0.025 | -0.0803 to 0.1543 | 67% | **consistent** |
| B2_trend | development (US proxies) | 1011 | 55.0% | +0.046 | +0.036 | -0.0046 to 0.0979 | 100% | **consistent** |
| B2_trend | international | 3822 | 54.4% | +0.029 | +0.021 | -0.009 to 0.0643 | 80% | **consistent** |
| B2_trend | us_early (1983-92) | 182 | 52.2% | +0.023 | +0.014 | -0.1093 to 0.1586 | 33% | **consistent** |
| B3_top2 | 8 index CFDs, whole history | 249 | 51.4% | +0.367 | +0.290 | 0.1353 to 0.6074 | 100% | **replicates** |
| B3_top2 | 8 index CFDs, whole history (as shares) | 249 | 53.0% | +0.518 | +0.290 | 0.2668 to 0.7857 | 100% | **replicates** |
| B3_top3 | 8 index CFDs, whole history | 286 | 50.0% | +0.356 | +0.265 | 0.1365 to 0.6236 | 100% | **replicates** |
| B3_top3 | 8 index CFDs, whole history (as shares) | 286 | 52.1% | +0.535 | +0.265 | 0.2925 to 0.8315 | 100% | **replicates** |
| B4_trend_commodities | commodity futures (unseen) | 388 | 16.0% | -0.619 | -1.224 | -0.8583 to -0.3497 | 0% | **fails** |
| B4_trend_commodities | commodity futures (unseen) (as shares) | 388 | 34.5% | +0.585 | -1.224 | 0.2402 to 0.9729 | 100% | **replicates** |

## By era

- B1_1d: 1960-89 +0.077 (370), 1990-99 -0.004 (174), 2000-09 -0.021 (360), 2010-19 +0.016 (364), 2020-26 +0.016 (264)
- B1_2d: 1960-89 +0.097 (365), 1990-99 +0.034 (174), 2000-09 -0.026 (360), 2010-19 +0.058 (364), 2020-26 +0.038 (264)
- B2_always: 1960-89 +0.115 (384), 1990-99 +0.064 (1357), 2000-09 -0.005 (2087), 2010-19 +0.066 (2276), 2020-26 -0.048 (1572)
- B2_trend: 1960-89 +0.123 (261), 1990-99 +0.056 (894), 2000-09 +0.029 (1188), 2010-19 +0.062 (1550), 2020-26 -0.046 (1122)
- B3_top2: 1960-89 +0.721 (39), 1990-99 +0.698 (57), 2000-09 +0.292 (42), 2010-19 +0.089 (69), 2020-26 +0.123 (42)
- B3_top3: 1960-89 +0.393 (37), 1990-99 +0.815 (63), 2000-09 +0.114 (54), 2010-19 +0.173 (84), 2020-26 +0.320 (48)
- B4_trend_commodities: 1990-99 +1.218 (3), 2000-09 -0.460 (131), 2010-19 -0.997 (157), 2020-26 -0.280 (97)

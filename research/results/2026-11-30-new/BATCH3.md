# Batch 3 (registry amendment 7): fixed rules, one look

| Strategy | Data | Trades | Won | Avg R | At 1.5x costs | 95% interval | Markets positive | Verdict |
|---|---|---|---|---|---|---|---|---|
| C1_oops | development (US proxies) | 1982 | 46.6% | -0.084 | -0.100 | -0.1207 to -0.0474 | 0% | **fails** |
| C1_oops | international | 5262 | 49.8% | -0.030 | -0.040 | -0.0501 to -0.0105 | 40% | **fails** |
| C1_oops | us_early | 228 | 28.1% | -0.371 | -0.383 | -0.4507 to -0.2941 | 0% | **fails** |
| C2_52w_high | development (US proxies) | 628 | 30.7% | +0.049 | +0.030 | -0.0041 to 0.108 | 75% | **consistent** |
| C2_52w_high | development (US proxies) (as shares) | 628 | 32.2% | +0.082 | +0.030 | 0.0238 to 0.1467 | 100% | **replicates** |
| C2_52w_high | international | 2202 | 28.2% | +0.063 | +0.045 | 0.032 to 0.0956 | 80% | **replicates** |
| C2_52w_high | international (as shares) | 2202 | 29.8% | +0.096 | +0.045 | 0.0624 to 0.1306 | 87% | **replicates** |
| C2_52w_high | us_early | 199 | 32.7% | +0.191 | +0.166 | 0.0554 to 0.3572 | 100% | **replicates** |
| C2_52w_high | us_early (as shares) | 199 | 33.2% | +0.238 | +0.166 | 0.094 to 0.414 | 100% | **replicates** |
| C3_sector_rotation | 9 sector ETFs 1999-2026 | 273 | 20.9% | -0.712 | -1.192 | -0.8378 to -0.58 | 0% | **fails** |
| C3_sector_rotation | 9 sector ETFs 1999-2026 (as shares) | 273 | 49.8% | +0.200 | -1.192 | 0.0179 to 0.4123 | 25% | **consistent** |
| C4_pairs | development pairs | 450 | 46.9% | -0.075 | -0.097 | -0.1088 to -0.0384 | 0% | **fails** |
| C4_pairs | unseen pairs | 489 | 48.5% | -0.043 | -0.061 | -0.0778 to -0.0088 | 0% | **fails** |
| C5_fx_trend | 7 FX majors 2003-2026 | 261 | 22.2% | -0.284 | -0.411 | -0.415 to -0.1393 | 14% | **fails** |

## By era

- C1_oops: 1960-89 -0.160 (319), 1990-99 +0.019 (1143), 2000-09 -0.050 (1695), 2010-19 -0.075 (2553), 2020-26 -0.058 (1762)
- C2_52w_high: 1960-89 +0.280 (214), 1990-99 +0.191 (511), 2000-09 +0.071 (647), 2010-19 -0.014 (945), 2020-26 +0.024 (712)
- C3_sector_rotation: 1990-99 -1.011 (8), 2000-09 -0.695 (97), 2010-19 -0.777 (100), 2020-26 -0.607 (68)
- C4_pairs: 1990-99 -0.073 (87), 2000-09 -0.028 (198), 2010-19 -0.081 (390), 2020-26 -0.042 (264)
- C5_fx_trend: 1990-99 -0.494 (3), 2000-09 -0.139 (51), 2010-19 -0.230 (118), 2020-26 -0.430 (89)

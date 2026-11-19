# Engine changelog (edge)

Every improvement run, accepted or not. Parameter versions are never overwritten: accepted changes become proposals in config/proposals/ until you approve them.

## 2026-11-19 21:41 UTC: improve on run 20261119-2125
Variants tried so far (all runs): 2. Baseline: 1126 trades, -0.044R a trade after costs.
- sweep_reclaim lost -0.26R at 13:00 ET in development (25 trades) -> test: -0.046R (307) vs -0.027R (302), bar 0.02R: **rejected** (expectancy gain +0.019R is not above the bar 0.020R)
- sweep_reclaim lost -0.34R in a 1h 'range' regime in development (23 trades) -> test: -0.046R (307) vs -0.026R (290), bar 0.034R: **rejected** (expectancy gain +0.020R is not above the bar 0.034R)
- No proposal: config/engine_params.yaml unchanged.

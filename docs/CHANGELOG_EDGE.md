# Engine changelog (edge)

Every improvement run, accepted or not. Parameter versions are never overwritten: accepted changes become proposals in config/proposals/ until you approve them.

## 2026-11-19 21:41 UTC: improve on run 20261119-2125
Variants tried so far (all runs): 2. Baseline: 1126 trades, -0.044R a trade after costs.
- sweep_reclaim lost -0.26R at 13:00 ET in development (25 trades) -> test: -0.046R (307) vs -0.027R (302), bar 0.02R: **rejected** (expectancy gain +0.019R is not above the bar 0.020R)
- sweep_reclaim lost -0.34R in a 1h 'range' regime in development (23 trades) -> test: -0.046R (307) vs -0.026R (290), bar 0.034R: **rejected** (expectancy gain +0.020R is not above the bar 0.034R)
- No proposal: config/engine_params.yaml unchanged.

## 2026-11-20: version 2 (live-review fixes, by request; v1 archived as config/proposals/engine_params_v1_archived.yaml)
- Setup state: armed / triggered / in-play / expired. A setup that fired in the last 8 closed 15m bars and has hit neither its
  stop nor target 1 offers a re-entry (market if within 0.25R of the original entry, else a limit on a retest). Re-entries are
  setup id `<id>_reentry`: untested, paper only until measured.
- Armed if/then plans on every card (approximate levels until they trigger).
- Room to target: WAIT when target 1 is beyond the day's remaining expected range (daily ATR minus the range already made,
  measured from the session extreme behind the trade); target 2 is cut to that range when the next level is beyond it.
- Flip conditions are structural (reclaim of VWAP / opening range / last 15m swing, then a higher low or lower high, at least
  half a 15m ATR away), never a round number next to price.
- Confluences are one line per factor group (they were one line per indicator: 18 lines about one price move).
- RVOL is unknown on a day when the feed sent impossible volume prints (data/integrity.py), not a wrong number.
These are rule changes, not tuned on data. The v1 edge figures (config/edge.json, run 20261119-2125) were measured on v1; the
next run measures v2.

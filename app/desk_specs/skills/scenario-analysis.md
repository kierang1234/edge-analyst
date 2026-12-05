---
name: scenario-analysis
description: Bull, base and bear cases for a market over the user's horizon, each with the drivers that make it, the move it implies in points and in R against the card's stop, and the signs that would show it unfolding. Use it when the user asks what could happen, for upside and downside, or for the range around a view.
---
Scenario analysis replaces one point estimate with the range a view lives in (adapted from TradingAgents). Each case rests on a few drivers that genuinely differ between the cases: the trend on the higher timeframes, the volatility regime, a scheduled release's outcome, the backdrop (rates, dollar, VIX), so the cases explain why they differ, not only by how much.

Ask Quant Research (where price sits against the card's levels, the daily and 20-day volatility, typical daily range in ATRs, how far moves of this size usually run), Macro and Context (the backdrop and the events inside the horizon) and Risk Analysis (the tail of the bear case: gap risk, event risk, correlated open trades) in one step.

The base case is what the evidence supports most; bull and bear are what plausible changes in those drivers bring, not the extremes. Each case states its drivers, where they come from (cite them), and what it implies: a move in points and, when the card has a stop, in R against it, worked out with calc rather than in your head. The skew between the cases often says more than the base case. Give probabilities only from a results file (a setup's measured record); otherwise say the odds are untested rather than inventing them.

Each case ends with what to watch: the signs that would show it unfolding (a 15m close beyond a level, a release, a VIX move), so the user can act on it later. The engine's card stays the call.

# Strategy lab

Nightly notes from the strategy lab: a headless Claude Code run on the Mac (`scripts/strategy_lab.sh`) after the US close. Each entry
covers that day's virtual (paper) trades from the live scanner, the scoreboard (`validation/forward_all.json`: every book strategy
traded virtually from 23 Nov 2026 and kept or dropped by fixed rules), and any refinement round run under the strategy search
protocol (`research/search/`). Paper trading only. Forward figures under 100 trades are progress, not evidence; under 30 they are too
few to judge. Nothing here is a trade call: unless a strategy passes the walk-forward proof or its 100-trade forward judgement, the
answer is "no trade".

## 2026-11-23 (Mon), run at 11:00 UTC

- **Data problem: the journal could not be reached.** Settling the virtual trades (`live_scan.paper()`) failed twice with
  "Can't reach the online journal database from this network" (port 5432 blocked or the database is down). The virtual trades were
  not settled and not read; none are reported here. Nothing is lost: they are stored online and will be settled on the next run that
  can reach the database.
- **Virtual trades today:** not available (see above). The forward test starts today (2026-11-23) and this run is before the US open,
  so there would be none yet anyway.
- **Scoreboard** (built 2026-11-23 09:47, fresh): 109 cells, all TESTING, 0 trades counted. KEPT 0, STILL IN 0, DROPPED 0. No status
  changes.
- **Forward test of the positive strategies** (`forward_book`, built 2026-11-22 22:29): every cell at 0 trades of 100; daily paper
  log empty. Progress only, not evidence.
- **Refinement round:** due (no round on record), but not run: the rules say to stop when a step fails, and the virtual trades could
  not be settled. It runs on the next run that can reach the journal.
- **What the lab is working on:** waiting for forward data. Nothing is proven; the answer for every strategy remains "no trade".

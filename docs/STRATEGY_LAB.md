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

## 2026-11-23 (Mon), second run at 11:15 UTC

- **Virtual trades today:** none. The website summary (`/api/book/paper`, read because this Mac can't reach the journal) shows 0
  logged, 0 open, 0 settled. The run is before the US open on the first forward day, so none were expected.
- **Scoreboard** (built 2026-11-23 09:47, fresh): 109 cells, all TESTING, 0 trades. KEPT 0, STILL IN 0, DROPPED 0. No status changes.
- **Forward test** (`forward_book`, built 2026-11-22 22:29): every cell at 0 of 100 trades. Progress only, not evidence.
- **Refinement round (search round 10)**, run because this file had no round on record. Rounds 1-9 were run on 22 Nov, before this
  file existed: see `research/search/SEARCH.md`. Forward results were not used: there are none.
  - Idea (1 of max 3): **X1001**, X702's rule (sweep + break, limit at the 79% retracement, half at 1R and half at 2R, flat by the New
    York close) but skipping any setup whose stop is under 1 ATR (15m) from the entry. Why: Trading 212's spread is a fixed amount of
    price, so on small stops it takes a large share of R. Rounds 8-9 found the deep entry was positive before costs but negative after
    costs on new markets and on 5m. Registered and committed before the run (eaa2fc4). Two cells: the 8 CFD proxies and the 11
    round-8 markets.
  - Results (development data, bars before 2024-01-01, walk-forward, Trading 212 costs; in-sample development): **CFD proxies: 18
    trades, 2021-07 to 2023-11, -0.29R net** (gross -0.15R), 95% interval -0.77 to +0.43, beat only 22% of random entries.
    **11 new markets: 0 walk-forward trades** (no variant was positive on earlier data; over all development years the base
    rule made 76 trades at -0.06R net and +0.15R gross).
  - Verdict: **no finalist**, so the locked years were not used. The filter removes most setups (60 base trades over all development
    years on the proxies) and doesn't turn the new markets positive after costs. So the cost share of R isn't the only problem.
    The search now has 57 cells, and the strict bar is 99.912%.
  - Nothing joined the forward test.
- **What the lab is working on:** waiting for forward trades. The deep-entry (OTE) family has now had 15 search cells, so the
  next round should try a different idea rather than refine it again. Nothing is proven. For every strategy the answer is still
  "no trade".

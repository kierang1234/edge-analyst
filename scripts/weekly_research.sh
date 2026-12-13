#!/bin/zsh
# Weekly re-run of the research and rulebook backtests (user's request, 29 Nov 2026): Saturdays 11:00 local (launchd job
# com.edgeanalyst.weekly-research). Same frozen rules, newest bars; the one-look tests (replication, extension) are NOT re-run.
# Writes research/results/weekly/, refreshes backtests/research/leaderboard.json and my_strategies.json, commits, pushes, redeploys.
# Needs the Mac on. Log: data/weekly_research.log. Manual: scripts/weekly_research.sh [--dry-run]
export PATH="/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin"
cd "${0:A:h}/.." || exit 1
LOG=data/weekly_research.log
OUT=research/results/weekly
PY=.venv/bin/python
if [[ "$1" == "--dry-run" ]]; then
  echo "would run in $(pwd): refresh_bars, run_all, tier3, report, rulebook run/report/phase3 into $OUT, then commit, push, deploy"; exit 0
fi
{
  echo "===== $(date) weekly research start"
  git pull -q --rebase --autostash origin main
  $PY -W ignore -m research.refresh_bars
  $PY -W ignore -m research.run_all --out $OUT --workers 6 && \
  $PY -W ignore -m research.tier3 --out $OUT && \
  $PY -W ignore -m research.report --out $OUT && \
  $PY -W ignore -m research.rulebook.run --out $OUT && \
  $PY -W ignore -m research.rulebook.report --out $OUT && \
  $PY -W ignore -m research.rulebook.phase3 --out $OUT && \
  git add $OUT/*.md $OUT/*.json $OUT/*.csv $OUT/trades/*_record.csv.gz $OUT/rulebook/*_record.csv.gz $OUT/rulebook/runs.json backtests/research research/phase-2-summary.md 2>/dev/null && \
  git commit -qm "Weekly research and rulebook backtests $(date +%Y-%m-%d) (frozen rules, newest bars; Mac launchd)" && \
  git pull -q --rebase --autostash origin main && git push -q origin HEAD:main && $PY -m app.deploy
  echo "===== $(date) weekly research end (exit $?)"
} >> $LOG 2>&1

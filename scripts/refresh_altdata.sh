#!/bin/bash
# Refresh the public alt data and put the new snapshot live (run by launchd on the Mac; see CLAUDE.md).
#   update all feeds -> ALTDATA.md -> backtests/altdata/snapshot.json -> commit ONLY those two files -> push -> deploy
# Safe by design: never force-pushes, never commits anything else, stops at the first failure. Log: data/altdata_refresh.log
set -uo pipefail
cd "$(dirname "$0")/.." || exit 1
LOG="data/altdata_refresh.log"
mkdir -p data
exec >>"$LOG" 2>&1
echo "=== $(date '+%Y-%m-%d %H:%M:%S') refresh start"
PY=".venv/bin/python -W ignore"
DRY="${1:-}"

$PY -m quantscreen.altdata update || echo "some feeds failed (see ALTDATA.md): continuing with what was fetched"
$PY -m quantscreen.altdata report || { echo "report failed"; exit 1; }
$PY -m quantscreen.altdata snapshot || { echo "snapshot failed"; exit 1; }
if [ "$DRY" = "--dry-run" ]; then echo "dry run: not committing"; exit 0; fi

if [ "$(git rev-parse --abbrev-ref HEAD)" != "main" ]; then echo "not on main: not committing"; exit 1; fi
git fetch -q origin main || { echo "fetch failed"; exit 1; }
if [ -n "$(git rev-list HEAD..origin/main)" ]; then
  git merge -q --ff-only origin/main || { echo "main has diverged from GitHub: not committing (resolve by hand)"; exit 1; }
fi
git commit -q -m "Alt-data snapshot refresh $(date '+%Y-%m-%d') (scheduled)" -- backtests/altdata/snapshot.json ALTDATA.md \
  || { echo "nothing to commit"; exit 0; }
git push -q origin main || { echo "push failed"; exit 1; }
$PY -m app.deploy || { echo "deploy failed"; exit 1; }
echo "=== $(date '+%Y-%m-%d %H:%M:%S') refresh done"

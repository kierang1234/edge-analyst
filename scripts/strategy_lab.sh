#!/bin/zsh
# Daily strategy lab (user's request, 23 Nov 2026): runs Claude Code headless after the US close, Tue-Sat 00:30 local
# (launchd job com.edgeanalyst.strategy-lab). Needs the Mac on, not the Claude app. Log: data/strategy_lab.log.
# Manual run: scripts/strategy_lab.sh --force
export PATH="$HOME/.local/bin:/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin"
cd "${0:A:h}/.." || exit 1
LOG=data/strategy_lab.log
STAMP=data/strategy_lab.last
TODAY=$(date +%Y-%m-%d)
mkdir -p data
# 22 Dec 2026: a headless run stops background tasks 10 minutes after its last turn; the full test suite takes ~9, so round 46 was cut off
# before its commit. Allow an hour.
export CLAUDE_CODE_PRINT_BG_WAIT_CEILING_MS=3600000
if [[ "$1" != "--force" && -f $STAMP && "$(cat $STAMP)" == "$TODAY" ]]; then
  echo "$(date) already ran today" >> $LOG; exit 0
fi
if [[ "$1" == "--dry-run" ]]; then
  echo "would run: claude -p (scripts/strategy_lab_prompt.md) --permission-mode auto in $(pwd)"; exit 0
fi
echo "$TODAY" > $STAMP
echo "===== $(date) strategy lab start" >> $LOG
RUNLOG=$(mktemp)
# caffeinate: no idle sleep while it runs (6 Dec 2026: the Mac slept mid-run on battery and the run ended "Request timed out"
# after committing round 21 but before pushing). A closed lid on battery can still sleep it: plug in for the night if you can.
caffeinate -is claude -p "$(cat scripts/strategy_lab_prompt.md)" --permission-mode auto > $RUNLOG 2>&1
RC=$?
cat $RUNLOG >> $LOG
if [[ $RC -ne 0 ]] || tail -5 $RUNLOG | grep -qiE "request timed out|api error|connection error|overloaded"; then
  echo "===== $(date) cut off (exit $RC): resuming once to finish" >> $LOG
  caffeinate -is claude -c -p "The previous strategy-lab run was cut off by a network or API error. Check git status and the log, then finish only the remaining steps of scripts/strategy_lab_prompt.md (results, docs/STRATEGY_LAB.md notes, commit, pull, push, deploy). Don't redo finished work or re-run any one-look test." --permission-mode auto >> $LOG 2>&1
  RC=$?
fi
rm -f $RUNLOG
echo "===== $(date) strategy lab end (exit $RC)" >> $LOG

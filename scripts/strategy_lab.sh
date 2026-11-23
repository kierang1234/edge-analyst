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
if [[ "$1" != "--force" && -f $STAMP && "$(cat $STAMP)" == "$TODAY" ]]; then
  echo "$(date) already ran today" >> $LOG; exit 0
fi
if [[ "$1" == "--dry-run" ]]; then
  echo "would run: claude -p (scripts/strategy_lab_prompt.md) --permission-mode auto in $(pwd)"; exit 0
fi
echo "$TODAY" > $STAMP
echo "===== $(date) strategy lab start" >> $LOG
claude -p "$(cat scripts/strategy_lab_prompt.md)" --permission-mode auto >> $LOG 2>&1
echo "===== $(date) strategy lab end (exit $?)" >> $LOG

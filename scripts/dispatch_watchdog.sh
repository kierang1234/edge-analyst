#!/bin/zsh
# Watchdog for GitHub's scheduler (user's request, 30 Nov 2026: GitHub skipped most scheduled runs that morning). Every 5 minutes on
# weekdays (launchd com.edgeanalyst.dispatch-watchdog), start a job GitHub has missed, with the Mac's gh login. Duplicate runs are
# harmless (alerts and virtual trades are recorded once each). Only while the Mac is on. Log: data/watchdog.log. --dry-run to see.
export PATH="/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin"
cd "${0:A:h}/.." || exit 1
LOG=data/watchdog.log
DRY=$([[ "$1" == "--dry-run" ]] && echo 1 || echo 0)
dow=$(date -u +%u); hm=$(( 10#$(date -u +%H) * 60 + 10#$(date -u +%M) ))
check() {  # workflow, max age in minutes, start minute UTC, end minute UTC, extra args
  local wf=$1 max=$2 from=$3 to=$4; shift 4
  (( hm < from || hm > to )) && return
  local info  # on its own line: "local x=$(...)" hides a failure
  info=$(gh run list --workflow "$wf" --limit 1 --json createdAt,status -q '.[0] | "\(.createdAt) \(.status)"' 2>/dev/null) || return  # no network isn't "never ran" (2 Jan 2027)
  local created=${info%% *} st=${info##* }
  [[ "$st" == "queued" || "$st" == "in_progress" ]] && return
  local age=9999
  if [[ -n "$created" ]]; then
    age=$(( ( $(date -u +%s) - $(date -j -u -f "%Y-%m-%dT%H:%M:%SZ" "$created" +%s) ) / 60 ))
  fi
  if (( age > max )); then
    if (( DRY )); then echo "would start $wf (last run $age min ago)"; return; fi
    gh workflow run "$wf" "$@" >/dev/null 2>&1 && echo "$(date -u '+%F %H:%M') started $wf (last run $age min ago)" >> $LOG
  elif (( DRY )); then echo "$wf ok (last run $age min ago)"; fi
}
# Saturdays (GitHub skipped all three on 5 Dec 2026): a job's last run must be newer than its slot, else start the weekly mode.
# Nothing else runs on a Saturday morning, so "a run since the slot" is the weekly one. edge.yml and book.yml share one queue.
if (( dow == 6 )); then
  check book.yml 1200 30 600 -f mode=signals                    # Friday's 23:15 nightly, if GitHub hasn't run it by 00:30
  check edge.yml $(( hm - 420 )) 450 1200 -f mode=weekly        # 07:00 weekly backtest + improve
  check schedules.yml $(( hm - 600 )) 630 1200 -f job=weekly    # 10:00 weekly review email
  check book.yml $(( hm - 630 )) 660 1200 -f mode=weekly        # 10:30 walk-forward + signals
  exit 0
fi
(( dow == 7 )) && exit 0
check news.yml 8 360 1320
check scan.yml 17 420 1290
check emails.yml 70 360 1320 -f mode=due
# nightly strategy book (signals, scoreboard, virtual trades; 23:15 UTC Mon-Fri): GitHub skipped it on 1 Dec 2026. Tue-Fri mornings
# 00:30-10:00 UTC, start it if the last run is over 20 hours old (Monday mornings follow Friday's run, so they're skipped).
(( dow != 1 )) && check book.yml 1200 30 600
# insider filings (Form 4) before the US open: once a weekday morning
check insider.yml 1080 375 840

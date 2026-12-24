#!/bin/zsh
# Live scanner, weekdays (launchd com.edgeanalyst.live-scanner). Paper-test alerts only; it never places an order. Ends itself after New York closes.
cd /Users/kierangavin/edge-analyst || exit 1
[[ $(date +%u) -gt 5 ]] && exit 0
exec >> data/live_scanner.log 2>&1
run() { caffeinate -i .venv/bin/python -u -W ignore -m quantscreen.scanner "$@"; }
# no Wi-Fi yet, or a crash: try again each minute (it returns success once the session is over; saved alerts are never sent twice)
until run run --send --until-close; do caffeinate -i sleep 60; done
caffeinate -i sleep 780   # the last candles arrive 15 minutes late
run settle

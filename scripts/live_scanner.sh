#!/bin/zsh
# Live scanner, weekdays (launchd com.edgeanalyst.live-scanner). Paper-test alerts only; it never places an order. Ends itself after New York closes.
cd /Users/kierangavin/edge-analyst || exit 1
[[ $(date +%u) -gt 5 ]] && exit 0
exec caffeinate -i .venv/bin/python -u -W ignore -m quantscreen.scanner run --send --until-close >> data/live_scanner.log 2>&1

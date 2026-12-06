#!/bin/zsh
# Daily AI desk (quantscreen/agents/desk_daily.py): weekday evenings after the US close, on this Mac's Ollama (free, local).
# Then your-trades pattern report (private, reports/yourtrades/). Log: data/ai_desk.log.  --dry-run: one market, nothing published.
set -u
REPO="${0:A:h:h}"
cd "$REPO" || exit 1
export PATH="/opt/homebrew/bin:/usr/local/bin:$PATH"
LOG="$REPO/data/ai_desk.log"
mkdir -p "$REPO/data"
STARTED=""
if ! curl -sf http://localhost:11434/api/tags >/dev/null; then   # Ollama not running: start it for this run only
  ollama serve >> "$LOG" 2>&1 &
  STARTED=$!
  for i in {1..30}; do curl -sf http://localhost:11434/api/tags >/dev/null && break; sleep 1; done
fi
ollama list 2>/dev/null | grep -q "^edge-weekly" || ollama create edge-weekly -f recipes/ollama/edge-weekly.Modelfile >/dev/null
{ echo "===== $(date '+%Y-%m-%d %H:%M') AI desk start"
  if [[ " $* " == *" --dry-run "* ]]; then
    caffeinate -i .venv/bin/python -W ignore -u -m quantscreen.agents desk US100 --no-publish
  else
    caffeinate -i .venv/bin/python -W ignore -u -m quantscreen.agents desk
    .venv/bin/python -W ignore -u -m quantscreen.agents yourtrades || echo "your-trades report skipped"
  fi
  echo "===== $(date '+%Y-%m-%d %H:%M') AI desk end (exit $?)"; } 2>&1 | grep -v 'possibly delisted\|quoteSummary' >> "$LOG"
[[ -n "$STARTED" ]] && kill "$STARTED" 2>/dev/null
exit 0

#!/bin/zsh
# Phase 3 (AGENTS_SETUP.md): last week's Edge Analyst report, written on this Mac by Goose + a local Ollama model.
#
#   scripts/weekly_report.sh            fetch the week's figures from the site, write reports/weekly/<friday>.md
#   scripts/weekly_report.sh --no-ai    the figures only (no Goose / Ollama)
#
# The figures are calculated in code (quantscreen/agents/weekly.py, served by /api/agents/weekly because this Mac can't reach the online
# journal). The model only writes the words; every number it writes is checked against the figures. Free: Goose (open source) and Ollama
# run locally; nothing is sent to a paid service. Scheduled Saturdays 12:30 by scripts/com.edgeanalyst.weekly-report.plist.
set -u
REPO="${0:A:h:h}"
cd "$REPO" || exit 1
export PATH="/opt/homebrew/bin:/usr/local/bin:$PATH"
MODEL="${AGENTS_WEEKLY_MODEL:-edge-weekly}"   # qwen3:14b with a 16k context (recipes/ollama/edge-weekly.Modelfile)
LOG="$REPO/data/weekly_report.log"
mkdir -p "$REPO/data"
STARTED=""
if [[ " $* " != *" --no-ai "* ]]; then
  command -v goose >/dev/null || { echo "Goose isn't installed: brew install block-goose-cli"; exit 1; }
  if ! curl -sf http://localhost:11434/api/tags >/dev/null; then   # Ollama not running: start it for this run only
    ollama serve >> "$LOG" 2>&1 &
    STARTED=$!
    for i in {1..30}; do curl -sf http://localhost:11434/api/tags >/dev/null && break; sleep 1; done
  fi
  if [[ "$MODEL" == "edge-weekly" ]] && ! ollama list 2>/dev/null | grep -q "^edge-weekly"; then
    ollama list 2>/dev/null | grep -q "^qwen3:14b" || { echo "pull the base model first: ollama pull qwen3:14b"; exit 1; }
    ollama create edge-weekly -f recipes/ollama/edge-weekly.Modelfile >/dev/null || exit 1
  fi
  ollama list 2>/dev/null | grep -q "^${MODEL%%:*}" || { echo "model $MODEL isn't pulled: ollama pull $MODEL"; exit 1; }
fi
{ echo "== $(date '+%Y-%m-%d %H:%M') weekly report ($MODEL)"
  caffeinate -i .venv/bin/python -W ignore -m quantscreen.agents weekly --model "$MODEL" "$@"
  echo "exit $?"; } 2>&1 | tee -a "$LOG"
[[ -n "$STARTED" ]] && kill "$STARTED" 2>/dev/null
exit 0

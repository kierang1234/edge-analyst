#!/bin/zsh
# Phase 2 (AGENTS_SETUP.md): run the self-hosted n8n alert workflow on this Mac and expose its webhook to GitHub Actions.
#
#   scripts/n8n_start.sh setup     one time: install n8n's workflow + the webhook secret credential, make the secret and the ntfy topic
#   scripts/n8n_start.sh           start n8n (http://localhost:5678) and a Cloudflare quick tunnel; store the tunnel's webhook URL in
#                                  the GitHub secret N8N_WEBHOOK_URL (a quick tunnel gets a new address on every start)
#   scripts/n8n_start.sh test      send a made-up alert to the local webhook (a real ntfy push to your topic, marked TEST)
#
# Free: n8n community edition, cloudflared quick tunnels (no account), ntfy.sh. Needs this Mac awake; when it isn't, the e-mail and
# Web Push still arrive from GitHub Actions. Secrets live in .env (gitignored) and GitHub; this script never prints them.
set -u
REPO="${0:A:h:h}"
N8N_HOME="$HOME/.edge-n8n"
N8N="$N8N_HOME/node_modules/.bin/n8n"
LOG="$REPO/data/n8n.log"
mkdir -p "$REPO/data"
export N8N_USER_FOLDER="$N8N_HOME/data" N8N_PORT=5678 N8N_BLOCK_ENV_ACCESS_IN_NODE=false N8N_DIAGNOSTICS_ENABLED=false \
       N8N_PERSONALIZATION_ENABLED=false N8N_VERSION_NOTIFICATIONS_ENABLED=false N8N_HIRING_BANNER_ENABLED=false \
       GENERIC_TIMEZONE=Europe/London N8N_SECURE_COOKIE=false

envget() { grep -E "^$1=" "$REPO/.env" 2>/dev/null | tail -1 | cut -d= -f2- | sed 's/ #.*//; s/^["'\'']//; s/["'\'']$//'; }
envset() {  # add or replace KEY=VALUE in .env without echoing it
  touch "$REPO/.env"; grep -v -E "^$1=" "$REPO/.env" > "$REPO/.env.tmp"; print -r -- "$1=$2" >> "$REPO/.env.tmp"; mv "$REPO/.env.tmp" "$REPO/.env"
}

[[ -x "$N8N" ]] || { echo "n8n isn't installed: cd ~/.edge-n8n && npm install n8n"; exit 1; }

if [[ "${1:-}" == "setup" ]]; then
  [[ -n "$(envget NTFY_TOPIC)" ]] || envset NTFY_TOPIC "edge-$(openssl rand -hex 8)"   # unguessable: anyone who knows a topic can read it
  [[ -n "$(envget N8N_WEBHOOK_SECRET)" ]] || envset N8N_WEBHOOK_SECRET "$(openssl rand -hex 24)"
  tmp=$(mktemp -d)
  python3 - "$tmp/cred.json" "$(envget N8N_WEBHOOK_SECRET)" <<'EOF'
import json, sys
json.dump([{"id": "edgeSecret000001", "name": "Edge webhook secret", "type": "httpHeaderAuth",
            "data": {"name": "X-Edge-Secret", "value": sys.argv[2]}}], open(sys.argv[1], "w"))
EOF
  "$N8N" import:credentials --input="$tmp/cred.json" >/dev/null 2>&1 && echo "credential imported" || echo "credential import FAILED"
  rm -rf "$tmp"
  "$N8N" import:workflow --input="$REPO/n8n/edge-alerts.json" >/dev/null 2>&1 && echo "workflow imported" || echo "workflow import FAILED"
  echo "the workflow is switched on each time scripts/n8n_start.sh starts n8n"
  if command -v gh >/dev/null; then
    print -rn -- "$(envget N8N_WEBHOOK_SECRET)" | gh secret set N8N_WEBHOOK_SECRET -R kierang1234/edge-analyst >/dev/null && echo "GitHub secret N8N_WEBHOOK_SECRET set"
  fi
  echo "ntfy topic saved in .env as NTFY_TOPIC: subscribe to it in the ntfy app (see AGENTS_SETUP.md)"
  exit 0
fi

if [[ "${1:-}" == "test" ]]; then
  curl -s -o /dev/null -w "local webhook: HTTP %{http_code}\n" -X POST "http://localhost:5678/webhook/edge-alert" \
    -H "Content-Type: application/json" -H "X-Edge-Secret: $(envget N8N_WEBHOOK_SECRET)" \
    -d '{"source":"edge-analyst","site":"https://edge-analyst.onrender.com/?m=trade","setups":[{"market":"US100","side":"LONG","name":"TEST alert (made up)","order":"BUY LIMIT at 21,000","entry":21000,"stop":20950,"t1":21100,"t2":21150,"r_t1":1.95,"r_t2":2.93,"news_ticker":"^NDX","family_label":"TEST: not a real setup","code":"TEST-0000","valid_until":"-","ai":null}]}'
  exit 0
fi

export NTFY_TOPIC="$(envget NTFY_TOPIC)"
[[ -n "$NTFY_TOPIC" ]] || { echo "run: scripts/n8n_start.sh setup"; exit 1; }
"$N8N" start >> "$LOG" 2>&1 &
NPID=$!
for i in {1..60}; do curl -sf http://localhost:5678/healthz >/dev/null && break; sleep 2; done
curl -sf http://localhost:5678/healthz >/dev/null || { echo "n8n didn't start: see data/n8n.log"; kill $NPID 2>/dev/null; exit 1; }
"$N8N" publish:workflow --id=edgeAlerts000001 >/dev/null 2>&1  # publishing applies only while n8n runs (tested 6 Dec 2026)
sleep 5
echo "n8n running on http://localhost:5678 (workflow published)"
TLOG=$(mktemp)
cloudflared tunnel --no-autoupdate --url http://localhost:5678 > "$TLOG" 2>&1 &
TPID=$!
trap 'kill $NPID $TPID 2>/dev/null; rm -f "$TLOG"' EXIT INT TERM
URL=""
for i in {1..30}; do URL=$(grep -oE 'https://[a-z0-9-]+\.trycloudflare\.com' "$TLOG" | head -1); [[ -n "$URL" ]] && break; sleep 2; done
if [[ -n "$URL" ]] && command -v gh >/dev/null; then
  print -rn -- "$URL/webhook/edge-alert" | gh secret set N8N_WEBHOOK_URL -R kierang1234/edge-analyst >/dev/null \
    && echo "tunnel up; GitHub secret N8N_WEBHOOK_URL updated" || echo "tunnel up, but the GitHub secret wasn't updated (gh login?)"
else
  echo "no tunnel URL (cloudflared): alerts still arrive by e-mail and Web Push"
fi
wait $NPID

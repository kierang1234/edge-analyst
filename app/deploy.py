"""Put the latest pushed commit live on Render: python -m app.deploy

Uses the Render deploy hook URL in RENDER_DEPLOY_HOOK_URL (.env or .env.local, gitignored). The URL
is a secret and is never printed. Then waits until /api/status reports the new commit."""
from __future__ import annotations

import os
import subprocess
import sys
import time
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parents[1]
SITE = os.environ.get("QS_SITE_URL", "https://edge-analyst.onrender.com")


def main() -> int:
    from quantscreen.data.alpaca import load_dotenv
    load_dotenv()
    hook = os.environ.get("RENDER_DEPLOY_HOOK_URL", "").strip()
    if not hook.startswith("https://api.render.com/deploy/"):
        print("No deploy hook set: add RENDER_DEPLOY_HOOK_URL=... (Render > edge-analyst > Settings > Deploy Hook) to .env.local")
        return 2
    head = subprocess.run(["git", "rev-parse", "--short=7", "HEAD"], cwd=ROOT, capture_output=True, text=True).stdout.strip()
    behind = subprocess.run(["git", "status", "-sb"], cwd=ROOT, capture_output=True, text=True).stdout.splitlines()[0]
    if "ahead" in behind:
        print("Local commits haven't been pushed yet: push first, Render deploys what's on GitHub.")
        return 2
    r = requests.post(hook, timeout=30)
    if r.status_code >= 300:
        print(f"Render refused the deploy hook ({r.status_code}). Check the URL in .env.local.")
        return 1
    print(f"Deploy of {head} started. Waiting for it to go live (usually 2-4 minutes)...", flush=True)
    for _ in range(60):
        time.sleep(10)
        try:
            live = requests.get(f"{SITE}/api/status", timeout=20).json().get("commit")
        except Exception:
            live = None
        if live and head.startswith(live):
            print(f"Live: {SITE} is running {live}.")
            return 0
    print("Still deploying after 10 minutes: check the Events tab in Render.")
    return 1


if __name__ == "__main__":
    sys.path.insert(0, str(ROOT))
    sys.exit(main())

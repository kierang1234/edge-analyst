"""Polite HTTP for public data sources: a fixed User-Agent, a pause between requests, and a download cache.

SEC (sec.gov) and BLS (bls.gov) refuse automated requests without a contact email in the User-Agent.
Set QS_CONTACT_EMAIL in .env (or the environment). It is sent only to those two hosts and never logged."""
from __future__ import annotations

import os
import time
from pathlib import Path
from urllib.parse import urlparse

import requests

from ..data.alpaca import load_dotenv

ROOT = Path(__file__).resolve().parents[2]
CACHE = ROOT / ".cache" / "altdata"
CONTACT_HOSTS = ("sec.gov", "bls.gov")
_last: dict = {}


class NeedsContact(RuntimeError):
    pass


def user_agent(url: str) -> str:
    host = urlparse(url).hostname or ""
    if any(host == h or host.endswith("." + h) for h in CONTACT_HOSTS):
        load_dotenv()
        email = os.environ.get("QS_CONTACT_EMAIL", "").strip()
        if not email:
            raise NeedsContact(f"{host} needs a contact email: add QS_CONTACT_EMAIL=you@example.com to .env")
        return f"EdgeAnalyst personal research {email}"
    return "EdgeAnalyst personal research script"


def _pause(url: str, gap: float) -> None:
    host = urlparse(url).hostname
    wait = _last.get(host, 0) + gap - time.time()
    if wait > 0:
        time.sleep(wait)
    _last[host] = time.time()


def get(url: str, *, gap: float = 0.25, timeout: int = 60, cache: str | None = None, **kw) -> bytes:
    """GET with a per-host pause. With cache=<name>, the body is kept in .cache/altdata/<name> and reused."""
    path = CACHE / cache if cache else None
    if path is not None and path.exists() and path.stat().st_size:
        return path.read_bytes()
    _pause(url, gap)
    r = requests.get(url, headers={"User-Agent": user_agent(url)}, timeout=timeout, **kw)
    r.raise_for_status()
    if path is not None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(r.content)
    return r.content


def post_json(url: str, body: dict, *, gap: float = 0.25, timeout: int = 60) -> dict:
    _pause(url, gap)
    r = requests.post(url, json=body, headers={"User-Agent": user_agent(url)}, timeout=timeout)
    r.raise_for_status()
    return r.json()

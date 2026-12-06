"""Free models in a fixed order: Groq's free tier -> OpenRouter ':free' models -> Ollama (only when reachable, i.e. on the Mac).

complete(messages, schema, budget) returns (validated pydantic object, model id). A provider that errors, times out or rate-limits
(429) is skipped for the rest of the run. A reply that isn't valid JSON for the schema gets ONE retry (on the same model, told what
was wrong); after that the call moves on. Every HTTP request counts against the review's budget (AGENTS_MAX_CALLS, default 4), so
one setup never costs more than a handful of requests. Keys come from the environment and are never logged."""
from __future__ import annotations

import json
import re
import time

import requests
from pydantic import BaseModel, ValidationError

from . import _env

GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"
OPENROUTER_URL = "https://openrouter.ai/api/v1/chat/completions"
DEFAULTS = {
    "groq": "llama-3.3-70b-versatile,openai/gpt-oss-120b",
    # free tier without credits: 20 a minute, 50 a day (openrouter.ai/docs/api-reference/limits, read 6 Dec 2026): a backup only
    "openrouter": "google/gemma-4-31b-it:free,nvidia/nemotron-3-ultra-550b-a55b:free",
    "ollama": "qwen3:14b",
}
MIN_GAP = {"groq": 2.5, "openrouter": 3.5, "ollama": 0.0}  # seconds between requests to one provider (per-minute limits)


class Unavailable(Exception):
    """No model could answer within the budget: the alert goes out marked 'unreviewed'."""


class Budget:
    def __init__(self, max_calls: int, timeout: float):
        self.max_calls, self.timeout, self.calls = max_calls, timeout, 0
        self.models: list = []

    def take(self) -> None:
        if self.calls >= self.max_calls:
            raise Unavailable(f"request budget of {self.max_calls} used")
        self.calls += 1


_dead: set = set()  # providers/models that failed this run
_last: dict = {}
last_bad: list = []  # the last reply that failed validation, and why


def reset() -> None:
    _dead.clear()
    _last.clear()


def _ollama_up(url: str) -> bool:
    try:
        return requests.get(url.rstrip("/") + "/api/tags", timeout=1.5).ok
    except requests.RequestException:
        return False


def chain() -> list:
    """[(provider, url, model, headers)] in order, only those with a key (or a reachable Ollama)."""
    out = []
    g = _env("GROQ_API_KEY", "")
    if g:
        for m in _env("AGENTS_GROQ_MODELS", DEFAULTS["groq"]).split(","):
            out.append(("groq", GROQ_URL, m.strip(), {"Authorization": f"Bearer {g}"}))
    o = _env("OPENROUTER_API_KEY", "")
    if o:
        for m in _env("AGENTS_OPENROUTER_MODELS", DEFAULTS["openrouter"]).split(","):
            out.append(("openrouter", OPENROUTER_URL, m.strip(), {"Authorization": f"Bearer {o}", "X-Title": "Edge Analyst"}))
    ou = _env("AGENTS_OLLAMA_URL", "http://localhost:11434")
    if _env("AGENTS_OLLAMA", "auto") != "0" and _ollama_up(ou):
        out.append(("ollama", ou.rstrip("/") + "/v1/chat/completions", _env("AGENTS_OLLAMA_MODEL", DEFAULTS["ollama"]), {}))
    return [c for c in out if c[0] + ":" + c[2] not in _dead and c[0] not in _dead]


def _json_from(text: str) -> dict:
    text = re.sub(r"<think>.*?</think>", "", text or "", flags=re.S).strip()
    m = re.search(r"\{.*\}", text, flags=re.S)
    if not m:
        raise ValueError("no JSON object in the reply")
    return json.loads(m.group(0))


class _Native:
    """Ollama's own /api/chat reply, shaped like an OpenAI-style one for complete()."""
    def __init__(self, r):
        self.status_code, self.text, self._r = r.status_code, r.text[:300], r

    def json(self):
        return {"choices": [{"message": {"content": (self._r.json().get("message") or {}).get("content") or ""}}]}


def _post(url, headers, model, messages, timeout, provider):
    gap = MIN_GAP.get(provider, 0) - (time.time() - _last.get(provider, 0))
    if gap > 0:
        time.sleep(gap)
    _last[provider] = time.time()
    if url.endswith("/api/chat"):  # Ollama native: thinking off (qwen3 took ~8x longer with it on the Mac, 6 Dec 2026), JSON mode
        body = {"model": model, "messages": messages, "stream": False, "think": False, "format": "json", "options": {"temperature": 0.2}}
        return _Native(requests.post(url, json=body, timeout=timeout))
    body = {"model": model, "messages": messages, "temperature": 0.2, "response_format": {"type": "json_object"}}
    r = requests.post(url, headers={**headers, "Content-Type": "application/json"}, json=body, timeout=timeout)
    if r.status_code == 400 and "response_format" in r.text:  # a model without JSON mode: ask in the prompt only
        body.pop("response_format")
        r = requests.post(url, headers={**headers, "Content-Type": "application/json"}, json=body, timeout=timeout)
    return r


def complete(messages: list, schema: type[BaseModel], budget: Budget, post=_post, providers=None):
    """Validated answer and the model that gave it. Raises Unavailable when every model fails or the budget runs out."""
    last_err = "no model configured (set GROQ_API_KEY or OPENROUTER_API_KEY, or run Ollama locally)"
    for provider, url, model, headers in (providers if providers is not None else chain()):
        if provider in _dead or f"{provider}:{model}" in _dead:  # rate-limited / down earlier in this run
            continue
        msgs = list(messages)
        for attempt in range(2):  # the answer, then one retry if the JSON is bad
            budget.take()
            try:
                r = post(url, headers, model, msgs, budget.timeout, provider)
            except requests.RequestException as e:
                last_err = f"{provider} {type(e).__name__}"
                _dead.add(provider)
                break
            if r.status_code == 429 or r.status_code >= 500:
                last_err = f"{provider} HTTP {r.status_code}"
                _dead.add(provider)  # rate-limited or down: skip it for the rest of this run
                break
            if r.status_code != 200:
                last_err = f"{provider}:{model} HTTP {r.status_code}"
                _dead.add(provider + ":" + model)  # e.g. a retired model id: try the next one
                break
            text = ""
            try:
                text = r.json()["choices"][0]["message"]["content"] or ""
                obj = schema.model_validate(_json_from(text))
                budget.models.append(f"{provider}:{model}")
                return obj, f"{provider}:{model}"
            except (ValueError, KeyError, IndexError, TypeError, ValidationError) as e:
                last_err = f"{provider}:{model} bad JSON ({type(e).__name__})"
                last_bad[:] = [text[:3000], str(e)[:500]]  # for debugging a run (never contains a key)
                if attempt == 0:
                    msgs = msgs + [{"role": "assistant", "content": text[:2000] or "(empty)"},
                                   {"role": "user", "content": "That was not valid JSON for the schema: " + str(e)[:300] +
                                    ". Reply again with ONLY the JSON object, exactly the keys asked for."}]
    raise Unavailable(last_err)

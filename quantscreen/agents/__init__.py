"""Free AI agent layer (user's request, 6 Dec 2026): a LangGraph strategy critic that reviews each setup before it's e-mailed.

evidence.py builds the numbers in code (the models never calculate prices or levels), llm.py calls free models in a fixed order
(Groq -> OpenRouter ':free' -> Ollama when local), graph.py runs critic -> devil's advocate -> judge, gate.py decides in code,
store.py logs every review and settles it from later bars, report.py shows whether the scores predict results.

Behind flags: AGENTS_ENABLED (off by default) and AGENTS_SHADOW (on by default: reviews are logged, alerts are unchanged).
Analysis only: nothing here places orders. Scores are untested opinions until report.py says otherwise."""
from __future__ import annotations

import os


def _env(name: str, default: str) -> str:
    v = os.environ.get(name)
    v = None if v is None else v.split(" #")[0].split("\t#")[0].strip()  # an inline comment copied from .env.example
    return default if not v else v


def load_env() -> None:
    """Local runs: read .env / .env.local (keys stay in the environment, never printed)."""
    try:
        from ..data.alpaca import load_dotenv
        load_dotenv()
    except Exception:
        pass


def config() -> dict:
    def flag(n, d):
        return _env(n, d).lower() in ("1", "true", "yes", "on")
    return {
        "enabled": flag("AGENTS_ENABLED", "0"),
        "shadow": flag("AGENTS_SHADOW", "1"),
        "min_score": float(_env("AGENTS_MIN_SCORE", "7")),
        "min_rr": float(_env("AGENTS_MIN_RR", "2")),
        "max_per_run": int(_env("AGENTS_MAX_PER_RUN", "6")),
        "max_calls": int(_env("AGENTS_MAX_CALLS", "4")),
        "timeout": float(_env("AGENTS_TIMEOUT", "25")),
        "run_seconds": float(_env("AGENTS_RUN_SECONDS", "240")),
    }

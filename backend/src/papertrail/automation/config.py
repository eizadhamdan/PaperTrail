"""Settings for the n8n automation layer.

Values are read from the environment on every call (not at import time) so tests
and `docker compose` overrides take effect without reloading modules.
"""

import os

MIN_KEY_LENGTH = 16


def _int_env(name: str, default: int, minimum: int, maximum: int) -> int:
    raw = os.getenv(name, "").strip()
    try:
        value = int(raw) if raw else default
    except ValueError:
        value = default
    return max(minimum, min(maximum, value))


def automation_key() -> str:
    """Shared secret n8n sends in the `X-API-Key` header. Empty disables the API."""
    return os.getenv("PAPERTRAIL_AUTOMATION_KEY", "").strip()


def webhook_url() -> str:
    """n8n Webhook node URL that PaperTrail posts events to. Empty disables events."""
    return os.getenv("N8N_WEBHOOK_URL", "").strip()


def webhook_token() -> str:
    """Value sent in the `X-PaperTrail-Token` header so n8n can authenticate events."""
    return os.getenv("PAPERTRAIL_WEBHOOK_TOKEN", "").strip()


def ingest_max_papers() -> int:
    """Largest number of papers accepted by one /ingest request."""
    return _int_env("PAPERTRAIL_INGEST_MAX_PAPERS", 100, 1, 500)


def ingest_max_llm() -> int:
    """Gemini concept-extraction calls allowed per /ingest request (cost control)."""
    return _int_env("PAPERTRAIL_INGEST_MAX_LLM", 25, 0, 200)


def ingest_model() -> str | None:
    """Optional Gemini model id for concept extraction; defaults to the catalog default."""
    return os.getenv("PAPERTRAIL_INGEST_MODEL", "").strip() or None

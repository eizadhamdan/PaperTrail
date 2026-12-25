"""Fire-and-forget outbound events to an n8n Webhook node.

PaperTrail never waits for n8n and never fails a user request because n8n is
down: events are posted from a daemon thread with a short timeout and every
error is logged and swallowed.
"""

import logging
import threading
from datetime import datetime, timezone
from typing import Any

import requests

from . import config

logger = logging.getLogger(__name__)

EVENT_TIMEOUT_SECONDS = 3
MAX_STRING_LENGTH = 500


def _truncate(value: Any, depth: int = 0) -> Any:
    """Keeps payloads small and JSON-safe; abstracts and answers can be long."""
    if isinstance(value, str):
        return value if len(value) <= MAX_STRING_LENGTH else value[:MAX_STRING_LENGTH] + "…"
    if depth >= 4:
        return str(value)[:MAX_STRING_LENGTH]
    if isinstance(value, dict):
        return {str(key): _truncate(item, depth + 1) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_truncate(item, depth + 1) for item in list(value)[:50]]
    if isinstance(value, (int, float, bool)) or value is None:
        return value
    return str(value)[:MAX_STRING_LENGTH]


def _post(url: str, token: str, payload: dict[str, Any]) -> None:
    headers = {"Content-Type": "application/json"}
    if token:
        headers["X-PaperTrail-Token"] = token
    try:
        response = requests.post(
            url, json=payload, headers=headers, timeout=EVENT_TIMEOUT_SECONDS
        )
        if response.status_code >= 400:
            logger.warning(
                "n8n webhook rejected event %s with HTTP %s",
                payload.get("event"),
                response.status_code,
            )
    except Exception as error:  # noqa: BLE001 - events must never raise
        logger.warning("Could not deliver event %s to n8n: %s", payload.get("event"), error)


def emit_event(event_type: str, data: dict[str, Any], *, wait: bool = False) -> None:
    """Send `{event, occurred_at, source, data}` to N8N_WEBHOOK_URL, if configured.

    `wait=True` blocks until delivery finishes (used by tests); the default hands
    the request to a daemon thread and returns immediately.
    """
    url = config.webhook_url()
    if not url:
        return
    payload = {
        "event": event_type,
        "occurred_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "source": "papertrail",
        "data": _truncate(data),
    }
    token = config.webhook_token()
    if wait:
        _post(url, token, payload)
        return
    threading.Thread(
        target=_post, args=(url, token, payload), daemon=True, name="n8n-event"
    ).start()

"""API-key guard for the endpoints n8n calls."""

import hmac
import logging

from fastapi import Header, HTTPException

from . import config

logger = logging.getLogger(__name__)


def require_automation_key(
    x_api_key: str | None = Header(default=None, alias="X-API-Key"),
) -> None:
    """FastAPI dependency. Fails closed: no configured key means no access.

    - key unset or too short -> 503 (the API is switched off, not "open")
    - header missing or wrong -> 401
    """
    expected = config.automation_key()
    if len(expected) < config.MIN_KEY_LENGTH:
        raise HTTPException(
            status_code=503,
            detail=(
                "The automation API is disabled. Set PAPERTRAIL_AUTOMATION_KEY "
                f"to a secret of at least {config.MIN_KEY_LENGTH} characters."
            ),
        )
    if not x_api_key or not hmac.compare_digest(
        x_api_key.encode("utf-8"), expected.encode("utf-8")
    ):
        logger.warning("Rejected automation request with a missing or invalid API key")
        raise HTTPException(
            status_code=401,
            detail="Invalid or missing API key.",
            headers={"WWW-Authenticate": "ApiKey"},
        )

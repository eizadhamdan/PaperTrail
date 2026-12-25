import base64
import binascii
import hmac
import os
import time
from collections import deque

from fastapi import Header, HTTPException


def require_ui_credentials(authorization: str | None = Header(default=None)) -> None:
    if os.getenv("PAPERTRAIL_AUTH_DISABLED", "").lower() == "true":
        return
    expected_username = os.getenv("PAPERTRAIL_USERNAME", "admin")
    expected_password = os.getenv("PAPERTRAIL_PASSWORD", "admin")
    if not expected_username or not expected_password:
        raise HTTPException(503, "Set PAPERTRAIL_USERNAME and PAPERTRAIL_PASSWORD.")

    scheme, _, token = (authorization or "").partition(" ")
    if scheme.lower() != "basic" or not token:
        raise HTTPException(401, "Invalid or missing username or password.")
    try:
        decoded = base64.b64decode(token, validate=True).decode("utf-8")
    except (binascii.Error, UnicodeDecodeError, ValueError):
        raise HTTPException(401, "Invalid or missing username or password.") from None

    username, separator, password = decoded.partition(":")
    valid_username = hmac.compare_digest(
        username.encode("utf-8"), expected_username.encode("utf-8")
    )
    valid_password = hmac.compare_digest(
        password.encode("utf-8"), expected_password.encode("utf-8")
    )
    if not separator or not valid_username or not valid_password:
        raise HTTPException(401, "Invalid or missing username or password.")


_recent: deque[float] = deque()


def limit_chat() -> None:
    if os.getenv("PAPERTRAIL_AUTH_DISABLED", "").lower() == "true":
        return
    now = time.monotonic()
    while _recent and now - _recent[0] > 60:
        _recent.popleft()
    if len(_recent) >= 10:
        raise HTTPException(429, "Too many requests. Try again in a minute.")
    _recent.append(now)

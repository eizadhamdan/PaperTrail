import hmac
import os
import time
from collections import deque

from fastapi import Header, HTTPException


def require_ui_key(authorization: str | None = Header(default=None)) -> None:
    if os.getenv("PAPERTRAIL_AUTH_DISABLED", "").lower() == "true":
        return
    expected = os.getenv("PAPERTRAIL_UI_KEY", "")
    if len(expected) < 16:
        raise HTTPException(503, "Set PAPERTRAIL_UI_KEY (16+ characters).")
    scheme, _, token = (authorization or "").partition(" ")
    if scheme.lower() != "bearer" or not hmac.compare_digest(
        token.encode(), expected.encode()
    ):
        raise HTTPException(401, "Invalid or missing key.")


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

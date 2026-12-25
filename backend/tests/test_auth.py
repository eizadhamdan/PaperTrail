import base64

import pytest
from fastapi import HTTPException

from papertrail.auth import require_ui_credentials


def _basic_auth(username: str, password: str) -> str:
    credentials = f"{username}:{password}".encode("utf-8")
    return f"Basic {base64.b64encode(credentials).decode('ascii')}"


def test_ui_credentials_accept_configured_username_and_password(monkeypatch):
    monkeypatch.delenv("PAPERTRAIL_AUTH_DISABLED", raising=False)
    monkeypatch.setenv("PAPERTRAIL_USERNAME", "admin")
    monkeypatch.setenv("PAPERTRAIL_PASSWORD", "admin")

    require_ui_credentials(_basic_auth("admin", "admin"))


@pytest.mark.parametrize(
    "authorization",
    [None, "Bearer admin:admin", "Basic !!!!", _basic_auth("admin", "wrong")],
)
def test_ui_credentials_reject_invalid_authentication(authorization, monkeypatch):
    monkeypatch.delenv("PAPERTRAIL_AUTH_DISABLED", raising=False)
    monkeypatch.setenv("PAPERTRAIL_USERNAME", "admin")
    monkeypatch.setenv("PAPERTRAIL_PASSWORD", "admin")

    with pytest.raises(HTTPException) as error:
        require_ui_credentials(authorization)

    assert error.value.status_code == 401


def test_ui_credentials_fail_closed_when_configuration_is_empty(monkeypatch):
    monkeypatch.delenv("PAPERTRAIL_AUTH_DISABLED", raising=False)
    monkeypatch.setenv("PAPERTRAIL_USERNAME", "")
    monkeypatch.setenv("PAPERTRAIL_PASSWORD", "admin")

    with pytest.raises(HTTPException) as error:
        require_ui_credentials(_basic_auth("admin", "admin"))

    assert error.value.status_code == 503

import os

from papertrail import config


def test_ensure_app_keys_generates_and_persists_missing_values(tmp_path, monkeypatch):
    env_file = tmp_path / ".env"
    for name in config.APP_SECRET_KEYS:
        monkeypatch.delenv(name, raising=False)

    assert config.ensure_app_keys(env_file)

    generated = {name: os.environ[name] for name in config.APP_SECRET_KEYS}
    assert all(len(value) >= 16 for value in generated.values())
    assert env_file.read_text(encoding="utf-8").splitlines() == [
        f"{name}={generated[name]}" for name in config.APP_SECRET_KEYS
    ]

    assert not config.ensure_app_keys(env_file)
    assert {name: os.environ[name] for name in config.APP_SECRET_KEYS} == generated


def test_ensure_app_keys_preserves_configured_values(tmp_path, monkeypatch):
    env_file = tmp_path / ".env"
    configured_key = config.APP_SECRET_KEYS[0]
    env_file.write_text(f"{configured_key}=already-configured-key\n", encoding="utf-8")
    for name in config.APP_SECRET_KEYS:
        monkeypatch.delenv(name, raising=False)

    assert config.ensure_app_keys(env_file)

    assert os.environ[configured_key] == "already-configured-key"
    assert env_file.read_text(encoding="utf-8").splitlines()[0] == (
        f"{configured_key}=already-configured-key"
    )
    assert all(len(os.environ[name]) >= 16 for name in config.APP_SECRET_KEYS)

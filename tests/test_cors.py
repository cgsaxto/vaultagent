"""Tests for environment-configurable CORS origins."""

from vaultagent.api.app import _DEFAULT_DEV_ORIGINS, _cors_allowed_origins


def test_cors_allowed_origins_defaults_to_local_dev(monkeypatch):
    monkeypatch.delenv("CORS_ALLOWED_ORIGINS", raising=False)

    assert _cors_allowed_origins() == _DEFAULT_DEV_ORIGINS


def test_cors_allowed_origins_uses_configured_origins(monkeypatch):
    configured_origins = [
        "https://app.example.com",
        "https://staging.example.com",
    ]
    monkeypatch.setenv("CORS_ALLOWED_ORIGINS", ",".join(configured_origins))

    origins = _cors_allowed_origins()

    assert origins == configured_origins
    assert not set(origins) & set(_DEFAULT_DEV_ORIGINS)

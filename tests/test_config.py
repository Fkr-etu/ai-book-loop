import pytest
from pydantic import ValidationError

from book_loop.infrastructure.config import Settings


def test_auth_security_settings_are_configurable():
    settings = Settings(
        auth_secret_key="long-random-secret-with-at-least-32-characters",
        auth_cookie_secure=True,
        auth_cookie_samesite="strict",
        cors_allowed_origins=["https://app.example.com"],
    )
    assert settings.auth_secret_key == "long-random-secret-with-at-least-32-characters"
    assert settings.auth_cookie_secure is True
    assert settings.auth_cookie_samesite == "strict"
    assert settings.cors_allowed_origins == ["https://app.example.com"]


def test_secure_cookie_configuration_rejects_short_secret():
    with pytest.raises(ValidationError, match="AUTH_SECRET_KEY"):
        Settings(
            app_environment="production",
            auth_secret_key="too-short",
            auth_cookie_secure=True,
        )


def test_cookie_samesite_configuration_rejects_unknown_value():
    with pytest.raises(ValidationError, match="AUTH_COOKIE_SAMESITE"):
        Settings(auth_cookie_samesite="invalid")


def test_production_requires_secure_cookie():
    with pytest.raises(ValidationError, match="AUTH_COOKIE_SECURE"):
        Settings(
            app_environment="production",
            auth_secret_key="long-random-secret-with-at-least-32-characters",
            auth_cookie_secure=False,
        )


def test_production_requires_strong_auth_secret():
    with pytest.raises(ValidationError, match="AUTH_SECRET_KEY"):
        Settings(
            app_environment="production",
            auth_secret_key="too-short",
            auth_cookie_secure=True,
        )


def test_auth_session_ttl_is_configurable():
    settings = Settings(auth_session_ttl_seconds=3600)
    assert settings.auth_session_ttl_seconds == 3600


def test_auth_session_ttl_must_be_positive():
    with pytest.raises(ValidationError, match="AUTH_SESSION_TTL_SECONDS"):
        Settings(auth_session_ttl_seconds=0)

from __future__ import annotations

import os

import pytest
from fastapi.testclient import TestClient

from book_loop.api.app import create_app
from book_loop.infrastructure.auth import COMPROMISED_PASSWORD_MESSAGE, validate_password
from book_loop.infrastructure.config import Settings
from book_loop.infrastructure.container import Container

DATABASE_URL = os.getenv("DATABASE_URL", "postgresql://book_loop:book_loop@localhost:5432/book_loop_test")
VALID_PASSWORD = "SecurePassword123!"
UNICODE_PASSWORD = "  Lune-pâssphrase-Ω-🙂  "
DECOMPOSED_PASSWORD = "  Lune-passe\u0301phrase-Ω-🙂  "
NORMALIZED_PASSWORD = "  Lune-passéphrase-Ω-🙂  "


@pytest.mark.parametrize("password", ["Short1!", "a" * 14, "a" * 129])
def test_validate_password_rejects_lengths_outside_policy(password: str) -> None:
    with pytest.raises(ValueError):
        validate_password(password)


@pytest.mark.parametrize(
    "password",
    [
        VALID_PASSWORD,
        "alllowercase123!",
        "ALLUPPERCASE123!",
        "phrase simple avec espaces",
        UNICODE_PASSWORD,
    ],
)
def test_validate_password_accepts_long_passphrases_without_composition_rules(password: str) -> None:
    assert validate_password(password) == password


@pytest.mark.parametrize(
    "password",
    [
        "Password123456!",
        "pAsSwOrD123456!",
        "P@SSW0RD123456!",
        "motdepasse1234!",
        "azerty12345678!",
        "aaaaaaaaaaaaaaa",
        "111111111111111",
    ],
)
def test_validate_password_rejects_compromised_or_repetitive_passwords(password: str) -> None:
    with pytest.raises(ValueError, match="courant, répétitif ou compromis"):
        validate_password(password)


def test_validate_password_normalizes_unicode_to_nfc() -> None:
    assert validate_password(DECOMPOSED_PASSWORD) == NORMALIZED_PASSWORD


def test_register_rejects_weak_password() -> None:
    settings = Settings(database_url=DATABASE_URL, auth_secret_key="test-secret-key-for-password-policy")
    client = TestClient(create_app(Container(settings=settings)))
    response = client.post(
        "/api/auth/register",
        json={"email": "weak-password@example.com", "password": "password123"},
    )
    assert response.status_code == 422


def test_register_rejects_compromised_password() -> None:
    settings = Settings(database_url=DATABASE_URL, auth_secret_key="test-secret-key-for-password-policy")
    client = TestClient(create_app(Container(settings=settings)))
    response = client.post(
        "/api/auth/register",
        json={"email": "compromised-password@example.com", "password": "Password123456!"},
    )
    assert response.status_code == 422
    assert response.json()["detail"] == COMPROMISED_PASSWORD_MESSAGE


def test_register_accepts_strong_password() -> None:
    settings = Settings(database_url=DATABASE_URL, auth_secret_key="test-secret-key-for-password-policy")
    client = TestClient(create_app(Container(settings=settings)))
    response = client.post(
        "/api/auth/register",
        json={"email": "strong-password@example.com", "password": VALID_PASSWORD},
    )
    assert response.status_code == 201


def test_unicode_register_and_login_do_not_rehash_normalized_hash() -> None:
    container = Container(Settings(database_url=DATABASE_URL, auth_secret_key="test-secret-key-for-password-policy"))
    client = TestClient(create_app(container))
    email = "unicode-password@example.com"
    registered = client.post(
        "/api/auth/register",
        json={"email": email, "password": DECOMPOSED_PASSWORD},
    )
    assert registered.status_code == 201
    user_id = registered.json()["user"]["id"]
    before = container.repository.get_user_by_id(user_id).password_hash

    assert client.post("/api/auth/logout").status_code == 200
    login = client.post("/api/auth/login", json={"email": email, "password": DECOMPOSED_PASSWORD})
    assert login.status_code == 200
    assert client.get("/api/auth/me").status_code == 200
    assert container.repository.get_user_by_id(user_id).password_hash == before

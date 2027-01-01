from __future__ import annotations

import os
import unicodedata

import argon2
from argon2.low_level import Type
import pytest
from fastapi.testclient import TestClient

from book_loop.api.app import create_app
from book_loop.domain.models import User
from book_loop.infrastructure.auth import (
    ARGON2_HASH_LEN,
    ARGON2_MEMORY_COST,
    ARGON2_PARALLELISM,
    ARGON2_SALT_LEN,
    ARGON2_TIME_COST,
    hash_password,
    verify_password,
    verify_password_for_login,
)
from book_loop.infrastructure.config import Settings
from book_loop.infrastructure.container import Container

DATABASE_URL = os.environ.get("DATABASE_URL", "postgresql://book_loop:book_loop@localhost:5432/book_loop_test")
VALID_PASSWORD = "SecurePassword123!"
DECOMPOSED_PASSWORD = "Lune-passe\u0301phrase-Ω-🙂"
NORMALIZED_PASSWORD = unicodedata.normalize("NFC", DECOMPOSED_PASSWORD)
CURRENT_HASH_PREFIX = "$argon2id$v=19$m=65536,t=3,p=4$"


def _legacy_hasher(algorithm: Type) -> argon2.PasswordHasher:
    return argon2.PasswordHasher(
        time_cost=1,
        memory_cost=1024,
        parallelism=1,
        hash_len=16,
        salt_len=8,
        type=algorithm,
    )


def _container() -> Container:
    return Container(Settings(database_url=DATABASE_URL, auth_secret_key="test-secret-key-for-password-migration"))


def _create_user(container: Container, email: str, password_hash: str) -> None:
    container.repository.create_user(
        User(
            id=f"usr-{email.split('@', 1)[0]}",
            email=email,
            password_hash=password_hash,
            name="Legacy Password",
        )
    )


def test_argon2id_parameters_are_explicit() -> None:
    assert ARGON2_TIME_COST == 3
    assert ARGON2_MEMORY_COST == 65536
    assert ARGON2_PARALLELISM == 4
    assert ARGON2_HASH_LEN == 32
    assert ARGON2_SALT_LEN == 16
    hashed = hash_password(VALID_PASSWORD)
    assert hashed.startswith(CURRENT_HASH_PREFIX)
    assert verify_password(VALID_PASSWORD, hashed) is True


@pytest.mark.parametrize("algorithm", [Type.ID, Type.I])
def test_legacy_algorithm_and_parameters_need_rehash(algorithm: Type) -> None:
    legacy_hash = _legacy_hasher(algorithm).hash(VALID_PASSWORD)
    verification = verify_password_for_login(VALID_PASSWORD, legacy_hash)
    assert verification.valid is True
    assert verification.needs_rehash is True


def test_login_migrates_legacy_parameters_once() -> None:
    container = _container()
    email = "legacy-parameters@example.com"
    legacy_hash = _legacy_hasher(Type.ID).hash(VALID_PASSWORD)
    _create_user(container, email, legacy_hash)
    client = TestClient(create_app(container))

    assert client.post("/api/auth/login", json={"email": email, "password": VALID_PASSWORD}).status_code == 200
    migrated = container.repository.get_user_by_email(email).password_hash
    assert migrated != legacy_hash
    assert migrated.startswith(CURRENT_HASH_PREFIX)
    verification = verify_password_for_login(VALID_PASSWORD, migrated)
    assert verification.valid is True
    assert verification.needs_rehash is False

    assert client.post("/api/auth/logout").status_code == 200
    assert client.post("/api/auth/login", json={"email": email, "password": VALID_PASSWORD}).status_code == 200
    assert container.repository.get_user_by_email(email).password_hash == migrated


def test_login_migrates_legacy_unnormalized_unicode_hash_once() -> None:
    container = _container()
    email = "legacy-unicode@example.com"
    legacy_hasher = argon2.PasswordHasher(
        time_cost=ARGON2_TIME_COST,
        memory_cost=ARGON2_MEMORY_COST,
        parallelism=ARGON2_PARALLELISM,
        hash_len=ARGON2_HASH_LEN,
        salt_len=ARGON2_SALT_LEN,
        type=Type.ID,
    )
    legacy_hash = legacy_hasher.hash(DECOMPOSED_PASSWORD)
    _create_user(container, email, legacy_hash)
    client = TestClient(create_app(container))

    assert verify_password_for_login(NORMALIZED_PASSWORD, legacy_hash).needs_rehash is True
    assert client.post("/api/auth/login", json={"email": email, "password": NORMALIZED_PASSWORD}).status_code == 200
    migrated = container.repository.get_user_by_email(email).password_hash
    assert migrated != legacy_hash
    verification = verify_password_for_login(DECOMPOSED_PASSWORD, migrated)
    assert verification.valid is True
    assert verification.needs_rehash is False

    assert client.post("/api/auth/logout").status_code == 200
    assert client.post("/api/auth/login", json={"email": email, "password": DECOMPOSED_PASSWORD}).status_code == 200
    assert container.repository.get_user_by_email(email).password_hash == migrated


def test_wrong_password_does_not_rehash_legacy_hash() -> None:
    container = _container()
    email = "legacy-wrong-password@example.com"
    legacy_hash = _legacy_hasher(Type.ID).hash(VALID_PASSWORD)
    _create_user(container, email, legacy_hash)
    client = TestClient(create_app(container))

    response = client.post("/api/auth/login", json={"email": email, "password": "WrongPassword123!"})
    assert response.status_code == 401
    assert container.repository.get_user_by_email(email).password_hash == legacy_hash

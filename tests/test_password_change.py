from __future__ import annotations

import os

import pytest
from fastapi.testclient import TestClient

from book_loop.api.app import create_app
from book_loop.infrastructure.auth import COOKIE_NAME
from book_loop.infrastructure.config import Settings
from book_loop.infrastructure.container import Container

DATABASE_URL = os.environ.get("DATABASE_URL", "postgresql://book_loop:book_loop@localhost:5432/book_loop_test")
OLD_PASSWORD = "SecurePassword123!"
NEW_PASSWORD = "NewSecurePassword456!"


def _container() -> Container:
    return Container(Settings(database_url=DATABASE_URL, auth_secret_key="test-secret-key-for-password-change"))


def _register(client: TestClient, email: str) -> tuple[dict, str]:
    response = client.post(
        "/api/auth/register",
        json={"email": email, "password": OLD_PASSWORD, "name": "Password Change"},
    )
    assert response.status_code == 201
    token = client.cookies.get(COOKIE_NAME)
    assert token
    return response.json()["user"], token


def _login(client: TestClient, email: str, password: str):
    return client.post("/api/auth/login", json={"email": email, "password": password})


def _change(client: TestClient, current_password: str, new_password: str):
    return client.post(
        "/api/auth/change-password",
        json={"current_password": current_password, "new_password": new_password},
    )


def test_password_change_revokes_all_sessions_and_requires_new_password() -> None:
    container = _container()
    app = create_app(container)
    first = TestClient(app)
    second = TestClient(app)
    bearer = TestClient(app)
    email = "password-change-all-sessions@example.com"
    user, first_token = _register(first, email)
    assert _login(second, email, OLD_PASSWORD).status_code == 200
    second_token = second.cookies.get(COOKIE_NAME)
    assert second_token
    assert first_token != second_token

    response = _change(first, OLD_PASSWORD, NEW_PASSWORD)
    assert response.status_code == 200
    assert first.get("/api/auth/me").status_code == 401
    assert second.get("/api/auth/me").status_code == 401
    assert bearer.get("/api/auth/me", headers={"Authorization": f"Bearer {first_token}"}).status_code == 401
    assert bearer.get("/api/auth/me", headers={"Authorization": f"Bearer {second_token}"}).status_code == 401
    sessions = container.repository._connection.execute(
        "SELECT revoked_at FROM auth_sessions WHERE user_id = ?",
        (user["id"],),
    ).fetchall()
    assert len(sessions) == 2
    assert all(session["revoked_at"] is not None for session in sessions)

    assert _login(TestClient(app), email, OLD_PASSWORD).status_code == 401
    new_login = TestClient(app)
    assert _login(new_login, email, NEW_PASSWORD).status_code == 200
    assert new_login.get("/api/auth/me").status_code == 200


def test_wrong_current_password_preserves_hash_and_session() -> None:
    container = _container()
    client = TestClient(create_app(container))
    user, _ = _register(client, "password-change-wrong-current@example.com")
    before = container.repository.get_user_by_id(user["id"]).password_hash

    response = _change(client, "WrongPassword123!", NEW_PASSWORD)
    assert response.status_code == 401
    assert response.json()["detail"] == "Mot de passe actuel incorrect."
    assert client.get("/api/auth/me").status_code == 200
    assert container.repository.get_user_by_id(user["id"]).password_hash == before


def test_compromised_new_password_preserves_hash_and_session() -> None:
    container = _container()
    client = TestClient(create_app(container))
    user, _ = _register(client, "password-change-compromised-new@example.com")
    before = container.repository.get_user_by_id(user["id"]).password_hash

    response = _change(client, OLD_PASSWORD, "Password123456!")
    assert response.status_code == 422
    assert client.get("/api/auth/me").status_code == 200
    assert container.repository.get_user_by_id(user["id"]).password_hash == before


def test_password_change_requires_authentication() -> None:
    client = TestClient(create_app(_container()))
    assert _change(client, OLD_PASSWORD, NEW_PASSWORD).status_code == 401


def test_revocation_failure_rolls_back_password_and_sessions(monkeypatch: pytest.MonkeyPatch) -> None:
    container = _container()
    client = TestClient(create_app(container))
    user, _ = _register(client, "password-change-rollback@example.com")
    before = container.repository.get_user_by_id(user["id"]).password_hash

    def fail_revocation(user_id: str) -> None:
        raise RuntimeError(f"Forced revocation failure for {user_id}")

    monkeypatch.setattr(container.token_service, "revoke_all_for_user", fail_revocation)
    with pytest.raises(RuntimeError, match="Forced revocation failure"):
        _change(client, OLD_PASSWORD, NEW_PASSWORD)

    assert container.repository.get_user_by_id(user["id"]).password_hash == before
    assert client.get("/api/auth/me").status_code == 200
    sessions = container.repository._connection.execute(
        "SELECT revoked_at FROM auth_sessions WHERE user_id = ?",
        (user["id"],),
    ).fetchall()
    assert len(sessions) == 1
    assert sessions[0]["revoked_at"] is None

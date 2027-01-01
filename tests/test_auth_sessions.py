from __future__ import annotations

import base64
from dataclasses import replace
from datetime import datetime, timedelta, timezone
import hashlib
import hmac
import json
import os

from fastapi.testclient import TestClient

from book_loop.api.app import create_app
from book_loop.application.ports.auth import AuthSession
from book_loop.domain.models import UserPublic
from book_loop.infrastructure.auth import COOKIE_NAME, OpaqueTokenService
from book_loop.infrastructure.config import Settings
from book_loop.infrastructure.container import Container

TEST_SECRET = "test-secret-key-for-auth-sessions"
DATABASE_URL = os.environ.get("DATABASE_URL", "postgresql://book_loop:book_loop@localhost:5432/book_loop_test")
VALID_PASSWORD = "SecurePassword123!"


class MemoryAuthRepository:
    def __init__(self) -> None:
        self.sessions: dict[str, AuthSession] = {}

    def create_auth_session(self, session: AuthSession) -> None:
        self.sessions[session.token_hash] = session

    def get_auth_session_by_token_hash(self, token_hash: str) -> AuthSession | None:
        return self.sessions.get(token_hash)

    def revoke_auth_session(self, token_hash: str, *, revoked_at: datetime) -> None:
        session = self.sessions.get(token_hash)
        if session is not None and session.revoked_at is None:
            self.sessions[token_hash] = replace(session, revoked_at=revoked_at)


def _digest(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _container(*, ttl_seconds: int = 3600) -> Container:
    return Container(
        Settings(
            database_url=DATABASE_URL,
            auth_secret_key=TEST_SECRET,
            auth_session_ttl_seconds=ttl_seconds,
        )
    )


def _register(client: TestClient, email: str) -> tuple[dict, str]:
    response = client.post(
        "/api/auth/register",
        json={"email": email, "password": VALID_PASSWORD, "name": "Session Test"},
    )
    assert response.status_code == 201
    token = client.cookies.get(COOKIE_NAME)
    assert token
    return response.json()["user"], token


def _legacy_jwt(user_id: str) -> str:
    def encode(value: bytes) -> str:
        return base64.urlsafe_b64encode(value).rstrip(b"=").decode("ascii")

    header = encode(json.dumps({"alg": "HS256", "typ": "JWT"}, separators=(",", ":")).encode())
    payload = encode(
        json.dumps(
            {
                "sub": user_id,
                "exp": int((datetime.now(timezone.utc) + timedelta(days=1)).timestamp()),
            },
            separators=(",", ":"),
        ).encode()
    )
    signing_input = f"{header}.{payload}"
    signature = encode(hmac.new(TEST_SECRET.encode(), signing_input.encode(), hashlib.sha256).digest())
    return f"{signing_input}.{signature}"


def test_opaque_token_service_persists_only_hash_and_generates_unique_tokens() -> None:
    repository = MemoryAuthRepository()
    service = OpaqueTokenService(repository, ttl_seconds=60)
    user = UserPublic(id="usr-1", email="author@example.com")

    first = service.issue(user).value
    second = service.issue(user).value

    assert first != second
    assert len(repository.sessions) == 2
    assert _digest(first) in repository.sessions
    assert first not in repository.sessions
    assert all(len(session.token_hash) == 64 for session in repository.sessions.values())
    assert service.decode(first) == {"sub": user.id}


def test_opaque_token_service_rejects_token_at_expiration_boundary() -> None:
    current = datetime(2027, 1, 1, tzinfo=timezone.utc)
    repository = MemoryAuthRepository()
    service = OpaqueTokenService(repository, ttl_seconds=60, clock=lambda: current)
    token = service.issue(UserPublic(id="usr-1", email="author@example.com")).value

    current += timedelta(seconds=59)
    assert service.decode(token) == {"sub": "usr-1"}
    current += timedelta(seconds=1)
    assert service.decode(token) is None


def test_opaque_token_service_revocation_is_immediate_and_idempotent() -> None:
    current = datetime(2027, 1, 1, tzinfo=timezone.utc)
    repository = MemoryAuthRepository()
    service = OpaqueTokenService(repository, ttl_seconds=60, clock=lambda: current)
    token = service.issue(UserPublic(id="usr-1", email="author@example.com")).value

    service.revoke(token)
    revoked_at = repository.sessions[_digest(token)].revoked_at
    assert service.decode(token) is None
    current += timedelta(seconds=1)
    service.revoke(token)
    assert repository.sessions[_digest(token)].revoked_at == revoked_at


def test_logout_revokes_copied_cookie_and_bearer_token() -> None:
    container = _container()
    app = create_app(container)
    owner = TestClient(app)
    copied_cookie = TestClient(app)
    copied_bearer = TestClient(app)
    _, token = _register(owner, "logout-replay@example.com")
    copied_cookie.cookies.set(COOKIE_NAME, token)

    assert copied_cookie.get("/api/auth/me").status_code == 200
    assert copied_bearer.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"}).status_code == 200
    assert owner.post("/api/auth/logout").status_code == 200
    assert copied_cookie.get("/api/auth/me").status_code == 401
    assert copied_bearer.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"}).status_code == 401


def test_logout_only_revokes_the_presented_session() -> None:
    container = _container()
    app = create_app(container)
    first = TestClient(app)
    second = TestClient(app)
    _, first_token = _register(first, "independent-sessions@example.com")
    login = second.post(
        "/api/auth/login",
        json={"email": "independent-sessions@example.com", "password": VALID_PASSWORD},
    )
    assert login.status_code == 200
    second_token = second.cookies.get(COOKIE_NAME)
    assert second_token
    assert first_token != second_token

    assert first.post("/api/auth/logout").status_code == 200
    assert first.get("/api/auth/me").status_code == 401
    assert second.get("/api/auth/me").status_code == 200


def test_only_token_hash_is_persisted() -> None:
    container = _container()
    client = TestClient(create_app(container))
    user, token = _register(client, "hash-only@example.com")

    row = container.repository._connection.execute(
        "SELECT token_hash FROM auth_sessions WHERE user_id = ?",
        (user["id"],),
    ).fetchone()
    assert row is not None
    assert row["token_hash"] == _digest(token)
    assert row["token_hash"] != token


def test_expired_session_is_rejected_for_cookie_and_bearer() -> None:
    container = _container()
    app = create_app(container)
    client = TestClient(app)
    bearer = TestClient(app)
    _, token = _register(client, "expired-session@example.com")
    updated = container.repository._connection.execute(
        "UPDATE auth_sessions SET expires_at = ? WHERE token_hash = ?",
        (datetime.now(timezone.utc) - timedelta(seconds=1), _digest(token)),
    )
    assert updated.rowcount == 1

    assert client.get("/api/auth/me").status_code == 401
    assert bearer.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"}).status_code == 401


def test_existing_session_reads_current_plan() -> None:
    container = _container()
    client = TestClient(create_app(container))
    user, _ = _register(client, "current-plan@example.com")
    container.repository._connection.execute(
        "UPDATE users SET plan = ? WHERE id = ?",
        ("pro", user["id"]),
    )

    response = client.get("/api/auth/me")
    assert response.status_code == 200
    assert response.json()["user"]["plan"] == "pro"


def test_correctly_signed_legacy_jwt_is_rejected() -> None:
    container = _container()
    app = create_app(container)
    client = TestClient(app)
    user, _ = _register(client, "legacy-jwt@example.com")
    legacy_token = _legacy_jwt(user["id"])
    bearer = TestClient(app)

    response = bearer.get("/api/auth/me", headers={"Authorization": f"Bearer {legacy_token}"})
    assert response.status_code == 401


def test_cookie_max_age_uses_configured_session_ttl() -> None:
    container = _container(ttl_seconds=123)
    client = TestClient(create_app(container))

    response = client.post(
        "/api/auth/register",
        json={"email": "cookie-ttl@example.com", "password": VALID_PASSWORD},
    )
    assert response.status_code == 201
    assert "Max-Age=123" in response.headers["set-cookie"]

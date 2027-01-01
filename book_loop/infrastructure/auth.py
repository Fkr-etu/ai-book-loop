from __future__ import annotations

from collections.abc import Callable
from datetime import datetime, timedelta, timezone
import hashlib
import re
import secrets
from uuid import uuid4

import argon2

from book_loop.application.ports.auth import AuthRepository, AuthSession, AuthToken
from book_loop.domain.models import User, UserPublic

_ph = argon2.PasswordHasher()
COOKIE_NAME = "session_token"
PASSWORD_MIN_LENGTH = 12
PASSWORD_POLICY_MESSAGE = (
    "Le mot de passe doit contenir au moins 12 caractères, "
    "une majuscule, une minuscule, un chiffre et un caractère spécial."
)
DUMMY_PASSWORD_HASH = _ph.hash("dummy-password-for-timing-only")


def validate_password(password: str) -> str:
    if len(password) < PASSWORD_MIN_LENGTH:
        raise ValueError(PASSWORD_POLICY_MESSAGE)
    if not re.search(r"[A-Z]", password):
        raise ValueError(PASSWORD_POLICY_MESSAGE)
    if not re.search(r"[a-z]", password):
        raise ValueError(PASSWORD_POLICY_MESSAGE)
    if not re.search(r"\d", password):
        raise ValueError(PASSWORD_POLICY_MESSAGE)
    if not re.search(r"[^A-Za-z0-9]", password):
        raise ValueError(PASSWORD_POLICY_MESSAGE)
    return password


def hash_password(password: str) -> str:
    return _ph.hash(password)


def verify_password(password: str, hashed_password: str) -> bool:
    try:
        return _ph.verify(hashed_password, password)
    except (argon2.exceptions.VerifyMismatchError, argon2.exceptions.InvalidHashError):
        return False


class Argon2PasswordHasher:
    def validate(self, password: str) -> str:
        return validate_password(password)

    def hash(self, password: str) -> str:
        return hash_password(password)

    def verify(self, password: str, password_hash: str) -> bool:
        return verify_password(password, password_hash)


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _token_hash(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


class OpaqueTokenService:
    def __init__(self, repository: AuthRepository, *, ttl_seconds: int, clock: Callable[[], datetime] = _utc_now) -> None:
        if ttl_seconds <= 0:
            raise ValueError("Session TTL must be positive")
        self.repository = repository
        self.ttl_seconds = ttl_seconds
        self.clock = clock

    def issue(self, user: User | UserPublic) -> AuthToken:
        now = self.clock()
        token = secrets.token_urlsafe(32)
        self.repository.create_auth_session(
            AuthSession(
                id=f"sess-{uuid4().hex}",
                user_id=user.id,
                token_hash=_token_hash(token),
                created_at=now,
                expires_at=now + timedelta(seconds=self.ttl_seconds),
            )
        )
        return AuthToken(token)

    def decode(self, token: str) -> dict | None:
        if not token:
            return None
        session = self.repository.get_auth_session_by_token_hash(_token_hash(token))
        if session is None or session.revoked_at is not None or session.expires_at <= self.clock():
            return None
        return {"sub": session.user_id}

    def revoke(self, token: str) -> None:
        if token:
            self.repository.revoke_auth_session(_token_hash(token), revoked_at=self.clock())

    def revoke_all_for_user(self, user_id: str) -> None:
        self.repository.revoke_all_auth_sessions(user_id, revoked_at=self.clock())

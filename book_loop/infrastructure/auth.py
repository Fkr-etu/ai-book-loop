from __future__ import annotations

from collections.abc import Callable
from datetime import datetime, timedelta, timezone
import hashlib
import secrets
import unicodedata
from uuid import uuid4

import argon2
from argon2.low_level import Type

from book_loop.application.ports.auth import AuthRepository, AuthSession, AuthToken, PasswordVerification
from book_loop.domain.models import User, UserPublic
from book_loop.infrastructure.compromised_passwords import is_compromised_password

ARGON2_TIME_COST = 3
ARGON2_MEMORY_COST = 65536
ARGON2_PARALLELISM = 4
ARGON2_HASH_LEN = 32
ARGON2_SALT_LEN = 16

_ph = argon2.PasswordHasher(
    time_cost=ARGON2_TIME_COST,
    memory_cost=ARGON2_MEMORY_COST,
    parallelism=ARGON2_PARALLELISM,
    hash_len=ARGON2_HASH_LEN,
    salt_len=ARGON2_SALT_LEN,
    type=Type.ID,
)
COOKIE_NAME = "session_token"
PASSWORD_MIN_LENGTH = 15
PASSWORD_MAX_LENGTH = 128
PASSWORD_POLICY_MESSAGE = "Le mot de passe doit contenir entre 15 et 128 caractères."
COMPROMISED_PASSWORD_MESSAGE = "Ce mot de passe est trop courant, répétitif ou compromis. Choisissez une phrase secrète unique."
DUMMY_PASSWORD_HASH = _ph.hash("dummy-password-for-timing-only")


def _normalize_password(password: str) -> str:
    return unicodedata.normalize("NFC", password)


def validate_password(password: str) -> str:
    normalized = _normalize_password(password)
    if len(normalized) < PASSWORD_MIN_LENGTH or len(normalized) > PASSWORD_MAX_LENGTH:
        raise ValueError(PASSWORD_POLICY_MESSAGE)
    if is_compromised_password(normalized):
        raise ValueError(COMPROMISED_PASSWORD_MESSAGE)
    return normalized


def hash_password(password: str) -> str:
    return _ph.hash(_normalize_password(password))


def verify_password_for_login(password: str, hashed_password: str) -> PasswordVerification:
    normalized = _normalize_password(password)
    candidates = dict.fromkeys((password, normalized, unicodedata.normalize("NFD", password)))
    for candidate in candidates:
        try:
            _ph.verify(hashed_password, candidate)
        except (argon2.exceptions.VerifyMismatchError, argon2.exceptions.InvalidHashError):
            continue
        return PasswordVerification(
            valid=True,
            needs_rehash=candidate != normalized or _ph.check_needs_rehash(hashed_password),
        )
    return PasswordVerification(valid=False)


def verify_password(password: str, hashed_password: str) -> bool:
    return verify_password_for_login(password, hashed_password).valid


class Argon2PasswordHasher:
    def validate(self, password: str) -> str:
        return validate_password(password)

    def hash(self, password: str) -> str:
        return hash_password(password)

    def verify(self, password: str, password_hash: str) -> bool:
        return verify_password(password, password_hash)

    def verify_for_login(self, password: str, password_hash: str) -> PasswordVerification:
        return verify_password_for_login(password, password_hash)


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

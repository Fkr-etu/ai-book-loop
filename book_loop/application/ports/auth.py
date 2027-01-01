from __future__ import annotations

from contextlib import AbstractContextManager
from dataclasses import dataclass
from datetime import datetime
import hashlib
from typing import Protocol

from book_loop.domain.models import User, UserPublic


@dataclass(frozen=True)
class AuthToken:
    value: str


@dataclass(frozen=True)
class AuthSession:
    id: str
    user_id: str
    token_hash: str
    created_at: datetime
    expires_at: datetime
    revoked_at: datetime | None = None


@dataclass(frozen=True)
class PasswordVerification:
    valid: bool
    needs_rehash: bool = False


@dataclass(frozen=True)
class RateLimitReservation:
    allowed: bool
    event_id: int | None = None
    retry_after_seconds: int | None = None


class AuthRepository(Protocol):
    def get_user_by_email(self, email: str) -> User | None: ...
    def get_user_by_id(self, user_id: str) -> User | None: ...
    def create_user(self, user: User) -> User: ...
    def transaction(self) -> AbstractContextManager[None]: ...
    def update_password(self, user_id: str, password_hash: str) -> None: ...
    def create_auth_session(self, session: AuthSession) -> None: ...
    def get_auth_session_by_token_hash(self, token_hash: str) -> AuthSession | None: ...
    def revoke_auth_session(self, token_hash: str, *, revoked_at: datetime) -> None: ...
    def revoke_all_auth_sessions(self, user_id: str, *, revoked_at: datetime) -> None: ...


class PasswordHasher(Protocol):
    def validate(self, password: str) -> str: ...
    def hash(self, password: str) -> str: ...
    def verify(self, password: str, password_hash: str) -> bool: ...
    def verify_for_login(self, password: str, password_hash: str) -> PasswordVerification: ...


class TokenService(Protocol):
    def issue(self, user: User | UserPublic) -> AuthToken: ...
    def decode(self, token: str) -> dict | None: ...
    def revoke(self, token: str) -> None: ...
    def revoke_all_for_user(self, user_id: str) -> None: ...


class AuthRateLimiter(Protocol):
    def consume(self, key: str, *, limit: int, window_seconds: int) -> RateLimitReservation: ...
    def release(self, event_id: int | None) -> None: ...
    def reset(self, key: str) -> None: ...


def normalize_email(email: str) -> str:
    return email.strip().casefold()


def email_key(email: str) -> str:
    digest = hashlib.sha256(normalize_email(email).encode("utf-8")).hexdigest()
    return f"email:{digest}"


def ip_key(ip: str) -> str:
    digest = hashlib.sha256(ip.encode("utf-8")).hexdigest()
    return f"ip:{digest}"


def to_public_user(user: User) -> UserPublic:
    return UserPublic(id=user.id, email=user.email, name=user.name, plan=user.plan)

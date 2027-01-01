from __future__ import annotations

from book_loop.application.ports.auth import TokenService


class LogoutUser:
    def __init__(self, token_service: TokenService) -> None:
        self.token_service = token_service

    def execute(self, *, token: str | None) -> None:
        if token:
            self.token_service.revoke(token)

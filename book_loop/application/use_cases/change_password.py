from __future__ import annotations

from book_loop.application.ports.auth import AuthRepository, PasswordHasher, TokenService


class ChangePassword:
    def __init__(self, repository: AuthRepository, password_hasher: PasswordHasher, token_service: TokenService) -> None:
        self.repository = repository
        self.password_hasher = password_hasher
        self.token_service = token_service

    def execute(self, *, user_id: str, current_password: str, new_password: str) -> None:
        user = self.repository.get_user_by_id(user_id)
        if user is None or not self.password_hasher.verify(current_password, user.password_hash):
            raise PermissionError("Invalid current password")
        validated = self.password_hasher.validate(new_password)
        password_hash = self.password_hasher.hash(validated)
        with self.repository.transaction():
            self.repository.update_password(user_id, password_hash)
            self.token_service.revoke_all_for_user(user_id)

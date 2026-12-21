from dataclasses import dataclass

from app.core.config import Settings
from app.core.db import plain_session
from app.core.errors import AppError, unauthenticated
from app.core.security import DUMMY_HASH, create_token, decode_token, verify_password
from app.domain.models import CurrentUser
from app.repositories.users import UserRepository


@dataclass
class LoginResult:
    token: str
    user: CurrentUser


class AuthService:
    def __init__(self, settings: Settings) -> None:
        self._settings = settings

    def login(self, identifier: str, password: str) -> LoginResult:
        with plain_session() as s:
            repo = UserRepository(s)
            record = repo.find_by_identifier(identifier)
            ok = verify_password(password, record.password_hash if record else DUMMY_HASH)
            if not record or not record.is_active or not ok:
                raise AppError("UNAUTHENTICATED", "Invalid credentials", 401)
            user = repo.get_current(record.id)
        if user is None:
            raise AppError("UNAUTHENTICATED", "Invalid credentials", 401)
        token = create_token(user.id, self._settings.jwt_secret, self._settings.jwt_expire_minutes)
        return LoginResult(token, user)

    def user_from_token(self, token: str | None) -> CurrentUser:
        """The user (and brand_id) is always reloaded from the DB. The token only carries the user id."""
        if not token:
            raise unauthenticated()
        user_id = decode_token(token, self._settings.jwt_secret)
        if user_id is None:
            raise unauthenticated()
        with plain_session() as s:
            user = UserRepository(s).get_current(user_id)
        if user is None:
            raise unauthenticated()
        return user

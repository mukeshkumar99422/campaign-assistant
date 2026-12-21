"""users and brands have no RLS. They are used for login and for brand lookups only."""
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.domain.models import CurrentUser, UserRecord


class UserRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def find_by_identifier(self, identifier: str) -> UserRecord | None:
        row = self.session.execute(
            text(
                "SELECT id, brand_id, name, login_id, email, password_hash, is_active FROM users "
                "WHERE lower(login_id) = lower(:i) OR lower(email) = lower(:i)"
            ),
            {"i": identifier.strip()},
        ).first()
        return UserRecord(**row._mapping) if row else None

    def get_current(self, user_id: int) -> CurrentUser | None:
        row = self.session.execute(
            text(
                "SELECT u.id, u.brand_id, u.name, u.login_id, b.name AS brand_name FROM users u "
                "JOIN brands b ON b.id = u.brand_id WHERE u.id = :id AND u.is_active"
            ),
            {"id": user_id},
        ).first()
        return CurrentUser(**row._mapping) if row else None


class BrandRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def list_ids(self) -> list[int]:
        return [r[0] for r in self.session.execute(text("SELECT id FROM brands ORDER BY id"))]

from sqlalchemy.orm import Session


class BrandScopedRepository:
    """Every repository takes brand_id and filters on it (app-level layer on top of RLS)."""

    def __init__(self, session: Session, brand_id: int) -> None:
        self.session = session
        self.brand_id = brand_id


def like_pattern(value: str) -> str:
    """Escape LIKE wildcards and wrap for a case-insensitive contains match."""
    escaped = value.strip().lower().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"

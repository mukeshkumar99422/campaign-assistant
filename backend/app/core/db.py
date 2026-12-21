"""Database access. Every tenant transaction goes through session_scope(brand_id)."""
import logging
from contextlib import contextmanager
from functools import lru_cache
from typing import Iterator

from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings

log = logging.getLogger(__name__)


@lru_cache
def get_engine() -> Engine:
    return create_engine(get_settings().database_url, pool_pre_ping=True)


@lru_cache
def _factory() -> sessionmaker[Session]:
    return sessionmaker(bind=get_engine(), expire_on_commit=False)


@contextmanager
def session_scope(brand_id: int) -> Iterator[Session]:
    """One transaction with app.brand_id set (transaction-local), so RLS applies."""
    session = _factory()()
    try:
        session.execute(text("SELECT set_config('app.brand_id', :b, true)"), {"b": str(int(brand_id))})
        yield session
        session.commit()
    except BaseException:
        session.rollback()
        raise
    finally:
        session.close()


@contextmanager
def plain_session() -> Iterator[Session]:
    """A session with NO brand set. Only for the non-RLS tables brands and users."""
    session = _factory()()
    try:
        yield session
        session.commit()
    except BaseException:
        session.rollback()
        raise
    finally:
        session.close()


def assert_safe_role(engine: Engine | None = None) -> None:
    """Fail loudly if the connection role is a superuser or has BYPASSRLS."""
    eng = engine or get_engine()
    with eng.connect() as conn:
        row = conn.execute(
            text("SELECT rolsuper, rolbypassrls FROM pg_roles WHERE rolname = current_user")
        ).one()
    if row.rolsuper or row.rolbypassrls:
        raise RuntimeError(
            "Database role is a superuser or has BYPASSRLS: Row Level Security would be bypassed. Use a normal role."
        )

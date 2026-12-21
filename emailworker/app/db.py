"""The worker's own small database layer (deliberately not shared with the backend)."""
from contextlib import contextmanager
from functools import lru_cache
from typing import Iterator

from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from app.config import get_settings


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


def assert_safe_role() -> None:
    with get_engine().connect() as conn:
        row = conn.execute(text("SELECT rolsuper, rolbypassrls FROM pg_roles WHERE rolname = current_user")).one()
    if row.rolsuper or row.rolbypassrls:
        raise RuntimeError("Database role is a superuser or has BYPASSRLS: Row Level Security would be bypassed. Use a normal role.")

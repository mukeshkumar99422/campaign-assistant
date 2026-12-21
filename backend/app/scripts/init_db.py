"""Run db/init.sql (idempotent). Usage: uv run python -m app.scripts.init_db"""
from pathlib import Path

from app.core.db import assert_safe_role, get_engine

SQL_FILE = Path(__file__).resolve().parents[2] / "db" / "init.sql"


def main() -> None:
    engine = get_engine()
    assert_safe_role(engine)
    raw = engine.raw_connection()
    try:
        with raw.cursor() as cur:
            cur.execute(SQL_FILE.read_text(encoding="utf-8"))
        raw.commit()
    finally:
        raw.close()
    print(f"Applied {SQL_FILE.name}")


if __name__ == "__main__":
    main()

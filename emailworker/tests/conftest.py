"""Worker tests need a dedicated test database that already has the schema and seed (the backend tests or
`uv run python -m app.scripts.init_db` + `seed` in backend/ create it). Set TEST_DATABASE_URL."""
import os

import pytest

_url = os.environ.get("TEST_DATABASE_URL")
if not _url:
    pytest.exit("Set TEST_DATABASE_URL to the dedicated test database before running the tests (see README).", returncode=2)
os.environ["DATABASE_URL"] = _url
os.environ["QSTASH_CURRENT_SIGNING_KEY"] = "test-current-signing-key-0123456789abcdef"
os.environ["QSTASH_NEXT_SIGNING_KEY"] = "test-next-signing-key-0123456789abcdef"
os.environ["WORKER_PUBLIC_URL"] = "https://worker.example.test"

"""Tests run against a dedicated database: set TEST_DATABASE_URL (empty database, normal role). Never your dev data."""
import os

import pytest

_url = os.environ.get("TEST_DATABASE_URL")
if not _url:
    pytest.exit("Set TEST_DATABASE_URL to a dedicated, empty test database before running the tests (see README).", returncode=2)
os.environ["DATABASE_URL"] = _url
os.environ.setdefault("JWT_SECRET", "test-secret-test-secret-test-secret-123456")
os.environ["RECONCILER_ENABLED"] = "false"

from fastapi.testclient import TestClient  # noqa: E402
from langchain_core.messages import AIMessage  # noqa: E402

from app.agent.graph import build_agent  # noqa: E402
from app.agent.tools.executor import ToolExecutor  # noqa: E402
from app.api import deps  # noqa: E402
from app.core.config import get_settings  # noqa: E402
from app.main import app  # noqa: E402
from app.scripts import init_db, seed  # noqa: E402
from app.services.audit_service import AuditService  # noqa: E402
from app.services.chat_service import ChatService  # noqa: E402
from tests.fakes import FakeLlm, FakeQueue, FixedClock  # noqa: E402

PASSWORD = "ChangeMe123!"


@pytest.fixture(scope="session", autouse=True)
def _database():
    init_db.main()
    import sys
    sys.argv = ["seed"]
    seed.main()


class Harness:
    def __init__(self) -> None:
        self.queue = FakeQueue()
        self.llm: FakeLlm | None = None
        self.client = TestClient(app)

    def script(self, messages: list[AIMessage]) -> FakeLlm:
        """Install a scripted fake model for the next chat calls."""
        s, clock, audit = get_settings(), FixedClock(), AuditService()
        self.llm = FakeLlm(messages)
        agent = build_agent(self.llm, ToolExecutor(s, clock, clock.tz, audit))
        app.dependency_overrides[deps.get_chat_service] = lambda: ChatService(agent, s, clock, audit, s.app_timezone)
        return self.llm

    def login(self, who: str = "admin_a") -> None:
        self.client.cookies.clear()
        r = self.client.post("/auth/login", json={"identifier": who, "password": PASSWORD})
        assert r.status_code == 200, r.text


@pytest.fixture()
def h():
    harness = Harness()
    app.dependency_overrides[deps.get_queue] = lambda: harness.queue
    with harness.client:
        yield harness
    app.dependency_overrides.clear()

"""One tool_calls row per call, written in its own transaction so blocked and failed calls are kept too."""
import logging
import re
from uuid import UUID

from app.core.db import session_scope
from app.core.text import EMAIL_RE
from app.repositories.tool_calls import ToolCallRepository

log = logging.getLogger(__name__)


def sanitize_arguments(value: object, limit: int = 200) -> object:
    """Truncate long strings to `limit` characters and never store email addresses."""
    if isinstance(value, str):
        value = EMAIL_RE.sub("[hidden]", value)
        return value if len(value) <= limit else value[:limit] + "…"
    if isinstance(value, dict):
        return {str(k): sanitize_arguments(v, limit) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [sanitize_arguments(v, limit) for v in value[:50]]
    return value


class AuditService:
    def record(
        self, *, brand_id: int, user_id: int, trace_id: UUID, tool_name: str, source: str, arguments: dict,
        status: str, conversation_id: UUID | None = None, error_code: str | None = None,
        result_summary: dict | None = None, duration_ms: int | None = None,
    ) -> None:
        try:
            with session_scope(brand_id) as s:
                ToolCallRepository(s, brand_id).add(
                    user_id=user_id, conversation_id=conversation_id, trace_id=trace_id, tool_name=tool_name,
                    source=source, arguments=sanitize_arguments(arguments),  # type: ignore[arg-type]
                    status=status, error_code=error_code,
                    result_summary=sanitize_arguments(result_summary) if result_summary is not None else None,  # type: ignore[arg-type]
                    duration_ms=duration_ms,
                )
        except Exception:
            log.exception("AUDIT WRITE FAILED for %s", tool_name)

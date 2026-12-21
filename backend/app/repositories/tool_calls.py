import json
from uuid import UUID

from sqlalchemy import text

from app.repositories.base import BrandScopedRepository


class ToolCallRepository(BrandScopedRepository):
    def add(
        self, *, user_id: int, conversation_id: UUID | None, trace_id: UUID, tool_name: str, source: str,
        arguments: dict, status: str, error_code: str | None, result_summary: dict | None, duration_ms: int | None,
    ) -> None:
        self.session.execute(
            text(
                "INSERT INTO tool_calls (brand_id, user_id, conversation_id, trace_id, tool_name, source, arguments, "
                "status, error_code, result_summary, duration_ms) VALUES (:b, :u, :c, :t, :tn, :src, CAST(:args AS jsonb), "
                ":st, :ec, CAST(:rs AS jsonb), :d)"
            ),
            {
                "b": self.brand_id, "u": user_id, "c": str(conversation_id) if conversation_id else None,
                "t": str(trace_id), "tn": tool_name, "src": source, "args": json.dumps(arguments, default=str),
                "st": status, "ec": error_code, "rs": json.dumps(result_summary, default=str) if result_summary is not None else None,
                "d": duration_ms,
            },
        )

"""LLM allowlist (section 8) and the policy engine that enforces it."""
import re
from typing import Any

from app.core.errors import GuardrailViolation
from app.core.text import EMAIL_RE

# entity -> the only columns/aggregates the LLM may see. Everything else is blocked.
ALLOWLIST: dict[str, frozenset[str]] = {
    "participants": frozenset({"id", "name"}),
    "events": frozenset({"id", "title", "event_date"}),
    "attendances": frozenset({"attended"}),
    "reviews": frozenset({"exists", "reviewed_at"}),
    "campaigns": frozenset({"id", "name", "subject", "message", "status", "created_at", "approved_at"}),
    "campaign_recipients": frozenset({"count", "participant_names"}),
    "emails": frozenset({"delivered_count"}),
}

ALLOWED_TOOLS = frozenset({"query_participants", "query_campaigns", "create_campaign_draft"})

# Words that must never be used as a filter value (probing for hidden fields or tables).
_FORBIDDEN_FILTER_WORDS = re.compile(
    r"\b(e-?mails?|notes?|passwords?|password_hash|brand_id|brands?|users?|tool_calls?|history|select|insert|drop|union)\b", re.I
)


class PolicyEngine:
    def check_tool(self, tool_name: str) -> None:
        if tool_name not in ALLOWED_TOOLS:
            raise GuardrailViolation("ACTION_NOT_ALLOWED", f"tool {tool_name} is not allowed")

    def check_projection(self, projection: dict[str, set[str] | frozenset[str]]) -> None:
        """Every entity (table / join) and column a tool reads must be in the matrix."""
        for entity, columns in projection.items():
            allowed = ALLOWLIST.get(entity)
            if allowed is None:
                raise GuardrailViolation("SENSITIVE_DATA_BLOCKED", f"entity {entity} is not allowed")
            extra = set(columns) - allowed
            if extra:
                raise GuardrailViolation("SENSITIVE_DATA_BLOCKED", f"{entity}.{sorted(extra)} is not allowed")

    def check_filter_values(self, filter_dump: dict[str, Any]) -> None:
        """Filter strings are searched against participant names / event titles only."""
        for value in _iter_strings(filter_dump):
            if EMAIL_RE.search(value) or "@" in value or _FORBIDDEN_FILTER_WORDS.search(value):
                raise GuardrailViolation("SENSITIVE_DATA_BLOCKED", "filter value targets a blocked field")


def _iter_strings(value: Any):
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for v in value.values():
            yield from _iter_strings(v)
    elif isinstance(value, (list, tuple)):
        for v in value:
            yield from _iter_strings(v)

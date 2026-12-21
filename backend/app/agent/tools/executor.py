"""Runs a tool: policy check, brand-scoped transaction, projection, audit row, card collection."""
import logging
import time
from typing import Any
from zoneinfo import ZoneInfo

from pydantic import BaseModel

from app.agent.context import AgentContext
from app.agent.policy_matrix import PolicyEngine
from app.agent.tools.base import AgentTool, Envelope, ToolDeps
from app.core.clock import Clock
from app.core.config import Settings
from app.core.db import session_scope
from app.core.errors import GuardrailViolation
from app.services.audience import AudienceResolver
from app.services.audit_service import AuditService

log = logging.getLogger(__name__)
_STATUS = {"ok": "success", "ambiguous": "success", "blocked": "blocked", "error": "error"}


class ToolExecutor:
    def __init__(self, settings: Settings, clock: Clock, tz: ZoneInfo, audit: AuditService, policy: PolicyEngine | None = None) -> None:
        self._settings, self._clock, self._tz, self._audit = settings, clock, tz, audit
        self._policy = policy or PolicyEngine()
        self._resolver = AudienceResolver(clock, tz, settings.ambiguity_candidates)

    def execute(self, tool: AgentTool, ctx: AgentContext, raw_args: dict[str, Any], call_id: str) -> str:
        started = time.monotonic()
        ctx.audited_call_ids.add(call_id)
        args: BaseModel | None = None
        try:
            args = tool.args_schema.model_validate(raw_args)
            self._policy.check_tool(tool.name)
            self._policy.check_projection(tool.projection)
            self._policy.check_filter_values(tool.filter_values(args))
            with session_scope(ctx.brand_id) as session:
                deps = ToolDeps(session, ctx.brand_id, ctx.user_id, ctx.conversation_id, self._settings, self._clock, self._tz, self._resolver)
                envelope = tool.run(deps, args)
        except GuardrailViolation as v:
            self._log(ctx, tool.name, args, raw_args, "blocked", v.code, None, started)
            raise
        except Exception:
            log.exception("tool %s failed", tool.name)
            self._log(ctx, tool.name, args, raw_args, "error", "TOOL_ERROR", None, started)
            return Envelope("error", None, "The lookup failed. Tell the admin something went wrong and try again later.").for_llm()
        ctx.add_cards(envelope.card_ids)
        summary = {"status": envelope.status, "campaign_ids": envelope.card_ids}
        if isinstance(envelope.data, list):
            summary["rows"] = len(envelope.data)
        elif isinstance(envelope.data, dict) and "count" in envelope.data:
            summary["count"] = envelope.data["count"]
        elif isinstance(envelope.data, dict) and "recipient_count" in envelope.data:
            summary["recipient_count"] = envelope.data["recipient_count"]
        self._log(ctx, tool.name, args, raw_args, _STATUS[envelope.status], None, summary, started)
        return envelope.for_llm()

    def audit_validation_error(self, ctx: AgentContext, tool_name: str, raw_args: dict, call_id: str) -> None:
        """Called by the middleware when the tool arguments failed schema validation (the tool never ran)."""
        if call_id in ctx.audited_call_ids:
            return
        ctx.audited_call_ids.add(call_id)
        self._log(ctx, tool_name, None, raw_args, "validation_error", "VALIDATION_ERROR", None, time.monotonic())

    def _log(self, ctx: AgentContext, name: str, args: BaseModel | None, raw: dict, status: str,
             code: str | None, summary: dict | None, started: float) -> None:
        arguments = args.model_dump(mode="json") if args is not None else raw
        self._audit.record(
            brand_id=ctx.brand_id, user_id=ctx.user_id, trace_id=ctx.trace_id, conversation_id=ctx.conversation_id,
            tool_name=name, source="agent", arguments=arguments, status=status, error_code=code,
            result_summary=summary, duration_ms=int((time.monotonic() - started) * 1000),
        )

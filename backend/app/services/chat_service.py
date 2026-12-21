"""POST /chat: input guardrail, history window, agent run, output scrub, cards, audit (sections 6 and 8)."""
import asyncio
import logging
import time
from dataclasses import dataclass, field
from uuid import UUID, uuid4

from langchain_core.messages import AIMessage, BaseMessage
from langgraph.errors import GraphRecursionError

from app.agent.context import AgentContext
from app.agent.guardrails.input_guard import InputGuard
from app.agent.prompts import build_system_prompt
from app.core.clock import Clock
from app.core.config import Settings
from app.core.db import session_scope
from app.core.errors import CHAT_TEXT, GuardrailViolation, not_found
from app.core.text import scrub_output
from app.domain.models import CurrentUser
from app.repositories.history import HistoryRepository
from app.services.audit_service import AuditService

log = logging.getLogger(__name__)


@dataclass
class ChatResult:
    conversation_id: UUID
    reply: str
    cards: list[dict] = field(default_factory=list)
    error: dict | None = None

    def to_dict(self) -> dict:
        return {"conversation_id": str(self.conversation_id), "reply": self.reply, "cards": self.cards, "error": self.error}


def _text_of(message: BaseMessage) -> str:
    content = message.content
    if isinstance(content, str):
        return content
    parts = []
    for block in content:
        if isinstance(block, str):
            parts.append(block)
        elif isinstance(block, dict) and block.get("type") == "text":
            parts.append(block.get("text", ""))
    return "".join(parts)


def normalize_history(messages: list[dict[str, str]]) -> list[dict[str, str]]:
    """The model needs a user-first, alternating list: drop leading assistant turns and merge same-role neighbours."""
    out: list[dict[str, str]] = []
    for m in messages:
        if not out and m["role"] != "user":
            continue
        if out and out[-1]["role"] == m["role"]:
            out[-1] = {"role": m["role"], "content": out[-1]["content"] + "\n" + m["content"]}
        else:
            out.append({"role": m["role"], "content": m["content"]})
    return out


class ChatService:
    def __init__(self, agent, settings: Settings, clock: Clock, audit: AuditService, tz_name: str, guard: InputGuard | None = None) -> None:
        self._agent, self._s, self._clock, self._audit = agent, settings, clock, audit
        self._tz_name = tz_name
        self._guard = guard or InputGuard()

    async def handle(self, user: CurrentUser, conversation_id: UUID | None, message: str) -> ChatResult:
        trace_id = uuid4()
        conv_id = conversation_id or uuid4()
        history = await asyncio.to_thread(self._start_turn, user, conv_id, message)

        # layer 2: deterministic input guardrail, before the model is called
        try:
            self._guard.check(message)
        except GuardrailViolation as v:
            await asyncio.to_thread(self._audit_guardrail, user, conv_id, trace_id, message, v)
            return await asyncio.to_thread(self._finish, user, conv_id, ChatResult(conv_id, v.reply, [], {"code": v.code, "message": v.reply}))

        ctx = AgentContext(brand_id=user.brand_id, user_id=user.id, conversation_id=conv_id, trace_id=trace_id)
        prompt: list[dict[str, str]] = [{"role": "system", "content": build_system_prompt(self._clock.now(), self._tz_name)}]
        prompt += normalize_history(history) + [{"role": "user", "content": message}]
        error: dict | None = None
        reply = ""
        try:
            result = await self._agent.ainvoke(
                {"messages": prompt}, context=ctx, config={"recursion_limit": 2 * self._s.agent_max_steps + 1}
            )
            final = next((m for m in reversed(result["messages"]) if isinstance(m, AIMessage) and _text_of(m).strip()), None)
            reply = _text_of(final).strip() if final else ""
        except GuardrailViolation as v:
            error = {"code": v.code, "message": v.reply}
            reply = v.reply
        except GraphRecursionError:
            error = {"code": "STEP_LIMIT", "message": CHAT_TEXT["STEP_LIMIT"]}
            reply = CHAT_TEXT["STEP_LIMIT"]
        except Exception:
            log.exception("agent run failed")
            error = {"code": "LLM_UNAVAILABLE", "message": CHAT_TEXT["LLM_UNAVAILABLE"]}
            reply = CHAT_TEXT["LLM_UNAVAILABLE"]
            await asyncio.to_thread(self._audit_failure, user, conv_id, trace_id)

        if error is None:
            reply = scrub_output(reply) or ("Here is the result." if ctx.cards else "I couldn't produce an answer, please rephrase.")
        else:
            ctx.cards.clear()  # a failed run never shows cards
        cards = [{"type": "campaign", "id": i} for i in ctx.cards]
        return await asyncio.to_thread(self._finish, user, conv_id, ChatResult(conv_id, reply, cards, error))

    # ---- helpers (synchronous DB code, run in a thread) ----------------------
    def _start_turn(self, user: CurrentUser, conv_id: UUID, message: str) -> list[dict[str, str]]:
        with session_scope(user.brand_id) as s:
            repo = HistoryRepository(s, user.brand_id)
            if repo.owner_state(conv_id, user.id) == "foreign":
                raise not_found()
            window = repo.last_messages(conv_id, self._s.history_window)
            repo.add(user.id, conv_id, "user", message)
            return window

    def _finish(self, user: CurrentUser, conv_id: UUID, result: ChatResult) -> ChatResult:
        with session_scope(user.brand_id) as s:
            HistoryRepository(s, user.brand_id).add(
                user.id, conv_id, "assistant", result.reply, {"cards": result.cards, "error": result.error}
            )
        return result

    def _audit_guardrail(self, user: CurrentUser, conv_id: UUID, trace_id: UUID, message: str, v: GuardrailViolation) -> None:
        self._audit.record(
            brand_id=user.brand_id, user_id=user.id, trace_id=trace_id, conversation_id=conv_id, tool_name="guardrail",
            source="agent", arguments={"message": message}, status="blocked", error_code=v.code,
        )

    def _audit_failure(self, user: CurrentUser, conv_id: UUID, trace_id: UUID) -> None:
        self._audit.record(
            brand_id=user.brand_id, user_id=user.id, trace_id=trace_id, conversation_id=conv_id, tool_name="llm",
            source="system", arguments={}, status="error", error_code="LLM_UNAVAILABLE",
        )

    def transcript(self, user: CurrentUser, conv_id: UUID) -> list[dict]:
        with session_scope(user.brand_id) as s:
            repo = HistoryRepository(s, user.brand_id)
            if repo.owner_state(conv_id, user.id) != "own":
                raise not_found()
            rows = repo.transcript(conv_id)
        return [
            {"role": r["role"], "content": r["content"], "cards": r["metadata"].get("cards", []), "error": r["metadata"].get("error")}
            for r in rows
        ]

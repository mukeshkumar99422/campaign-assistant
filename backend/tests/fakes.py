"""Fakes: no test may call a real model, queue or email service."""
from typing import Any
from uuid import uuid4

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage
from langchain_core.outputs import ChatGeneration, ChatResult

from app.infra.queue.job import EmailJob


class ScriptedChatModel(BaseChatModel):
    """Replays a list of AIMessages, one per model call."""

    script: list[AIMessage]
    calls: int = 0

    @property
    def _llm_type(self) -> str:
        return "scripted"

    def bind_tools(self, tools: Any, **kwargs: Any) -> "ScriptedChatModel":
        return self

    def _generate(self, messages: list[BaseMessage], stop=None, run_manager=None, **kwargs: Any) -> ChatResult:
        msg = self.script[min(self.calls, len(self.script) - 1)]
        self.calls += 1
        return ChatResult(generations=[ChatGeneration(message=msg)])


def tool_call(name: str, args: dict) -> AIMessage:
    return AIMessage(content="", tool_calls=[{"name": name, "args": args, "id": f"call_{uuid4().hex[:8]}", "type": "tool_call"}])


class FakeLlm:
    def __init__(self, script: list[AIMessage]) -> None:
        self.model = ScriptedChatModel(script=script)

    def chat_model(self) -> BaseChatModel:
        return self.model


class FakeQueue:
    def __init__(self, fail: bool = False) -> None:
        self.published: list[EmailJob] = []
        self.fail = fail

    def publish(self, jobs: list[EmailJob]) -> list[EmailJob]:
        if self.fail:
            return []
        self.published.extend(jobs)
        return list(jobs)


class FixedClock:
    """Sunday 20 December 2026, 14:00 in the app timezone. Last week = 7 to 13 December."""

    def __init__(self, tz_name: str = "Asia/Kolkata") -> None:
        from datetime import datetime
        from zoneinfo import ZoneInfo

        self.tz = ZoneInfo(tz_name)
        self._now = datetime(2026, 12, 20, 14, 0, tzinfo=self.tz)

    def now(self):
        return self._now

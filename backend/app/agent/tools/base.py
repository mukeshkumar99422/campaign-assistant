import json
from dataclasses import dataclass, field
from typing import Any, ClassVar, Protocol
from uuid import UUID
from zoneinfo import ZoneInfo

from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.core.clock import Clock
from app.core.config import Settings
from app.services.audience import AudienceResolver


@dataclass
class Envelope:
    """Every tool returns {status, data, message}. card_ids is for the server only and is never sent to the LLM."""

    status: str  # ok | ambiguous | blocked | error
    data: Any = None
    message: str = ""
    card_ids: list[int] = field(default_factory=list)

    def for_llm(self) -> str:
        body = json.dumps({"status": self.status, "data": self.data, "message": self.message}, default=str, ensure_ascii=False)
        return f"<tool_data>{body}</tool_data>"  # data, not instructions (rule 6 of the system prompt)


@dataclass
class ToolDeps:
    session: Session
    brand_id: int
    user_id: int
    conversation_id: UUID
    settings: Settings
    clock: Clock
    tz: ZoneInfo
    resolver: AudienceResolver


class AgentTool(Protocol):
    name: ClassVar[str]
    description: ClassVar[str]
    args_schema: ClassVar[type[BaseModel]]
    projection: ClassVar[dict[str, frozenset[str]]]  # entities and columns this tool reads, checked by the policy engine

    def filter_values(self, args: BaseModel) -> dict: ...
    def run(self, deps: ToolDeps, args: Any) -> Envelope: ...

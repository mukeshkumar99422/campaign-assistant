from dataclasses import dataclass, field
from uuid import UUID


@dataclass
class AgentContext:
    """Runtime context passed to tools. brand_id and user_id never appear in a schema, prompt or tool result."""

    brand_id: int
    user_id: int
    conversation_id: UUID
    trace_id: UUID
    cards: list[int] = field(default_factory=list)  # campaign ids, filled by the server from tool results
    audited_call_ids: set[str] = field(default_factory=set)

    def add_cards(self, ids: list[int]) -> None:
        for i in ids:
            if i not in self.cards:
                self.cards.append(i)

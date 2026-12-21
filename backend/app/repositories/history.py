import json
from uuid import UUID

from sqlalchemy import text

from app.repositories.base import BrandScopedRepository


class HistoryRepository(BrandScopedRepository):
    def add(self, user_id: int, conversation_id: UUID, role: str, content: str, metadata: dict | None = None) -> None:
        self.session.execute(
            text(
                "INSERT INTO history (brand_id, user_id, conversation_id, role, content, metadata) "
                "VALUES (:b, :u, :c, :r, :t, CAST(:m AS jsonb))"
            ),
            {"b": self.brand_id, "u": user_id, "c": str(conversation_id), "r": role, "t": content, "m": json.dumps(metadata or {})},
        )

    def owner_state(self, conversation_id: UUID, user_id: int) -> str:
        """'new' (no rows), 'own' or 'foreign' (the conversation belongs to another user)."""
        rows = self.session.execute(
            text("SELECT DISTINCT user_id FROM history WHERE brand_id = :b AND conversation_id = :c"),
            {"b": self.brand_id, "c": str(conversation_id)},
        ).all()
        if not rows:
            return "new"
        return "own" if all(r[0] == user_id for r in rows) else "foreign"

    def last_messages(self, conversation_id: UUID, n: int) -> list[dict[str, str]]:
        """Only role and content: metadata (the cards) is for the UI and never reaches the model."""
        rows = self.session.execute(
            text(
                "SELECT role, content FROM history WHERE brand_id = :b AND conversation_id = :c "
                "ORDER BY id DESC LIMIT :n"
            ),
            {"b": self.brand_id, "c": str(conversation_id), "n": n},
        ).all()
        return [{"role": r[0], "content": r[1]} for r in reversed(rows)]

    def transcript(self, conversation_id: UUID) -> list[dict]:
        rows = self.session.execute(
            text("SELECT role, content, metadata FROM history WHERE brand_id = :b AND conversation_id = :c ORDER BY id"),
            {"b": self.brand_id, "c": str(conversation_id)},
        ).all()
        return [{"role": r[0], "content": r[1], "metadata": r[2] or {}} for r in rows]

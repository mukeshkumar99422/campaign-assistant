"""Filter models shared by the agent tool schemas and the repositories."""
from datetime import date
from typing import Literal

from pydantic import BaseModel, Field


class EventFilter(BaseModel):
    event_id: int | None = None
    title_contains: str | None = Field(default=None, max_length=100)
    date_range: Literal["last_week", "this_week", "last_7_days", "last_30_days"] | None = None
    date_from: date | None = None
    date_to: date | None = None


class ParticipantFilter(BaseModel):
    name_contains: str | None = Field(default=None, max_length=100)
    event: EventFilter | None = None
    attended: bool | None = None
    has_review: bool | None = None

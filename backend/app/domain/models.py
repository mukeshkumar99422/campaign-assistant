from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum


class CampaignStatus(StrEnum):
    DRAFT = "draft"
    APPROVED = "approved"
    REJECTED = "rejected"


# Which UI actions a campaign status allows (section 11).
ALLOWED_ACTIONS: dict[str, list[str]] = {
    "draft": ["edit", "approve", "reject"],
    "rejected": ["edit", "approve"],
    "approved": [],
}


@dataclass(frozen=True)
class CurrentUser:
    id: int
    brand_id: int
    name: str
    login_id: str
    brand_name: str


@dataclass(frozen=True)
class UserRecord:
    id: int
    brand_id: int
    name: str
    login_id: str
    email: str
    password_hash: str
    is_active: bool


@dataclass(frozen=True)
class EventRow:
    id: int
    title: str
    event_date: datetime


@dataclass(frozen=True)
class ParticipantRow:
    """Allowed columns only: never email or notes."""

    participant_id: int
    name: str
    event_id: int | None = None
    event_title: str | None = None
    attended: bool | None = None
    reviewed: bool | None = None


@dataclass(frozen=True)
class CampaignRow:
    id: int
    name: str
    subject: str
    message: str
    status: str
    version: int
    created_at: datetime
    approved_at: datetime | None

from dataclasses import dataclass

from pydantic import BaseModel


class EmailJob(BaseModel):
    """QStash message contract. Keep identical to backend/app/infra/queue/job.py. Ids only, no PII."""

    brand_id: int
    campaign_id: int
    participant_id: int


class OutgoingEmail(BaseModel):
    brand_id: int
    campaign_id: int
    participant_id: int
    from_address: str
    to_address: str
    subject: str
    message: str


@dataclass(frozen=True)
class CampaignInfo:
    id: int
    status: str
    subject: str
    message: str


@dataclass(frozen=True)
class ParticipantInfo:
    id: int
    name: str
    email: str


@dataclass(frozen=True)
class JobResult:
    status: str  # logged | duplicate | skipped
    reason: str | None = None

    @classmethod
    def logged(cls) -> "JobResult":
        return cls("logged")

    @classmethod
    def duplicate(cls) -> "JobResult":
        return cls("duplicate")

    @classmethod
    def skipped(cls, reason: str) -> "JobResult":
        return cls("skipped", reason)

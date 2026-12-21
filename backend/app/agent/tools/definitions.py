import hashlib
import json
from typing import Annotated, Any, ClassVar, Literal

from pydantic import BaseModel, Field, field_validator

from app.agent.tools.base import Envelope, ToolDeps
from app.core.text import clip
from app.domain.filters import ParticipantFilter
from app.domain.validation import ensure_only_name_placeholder, sanitize_message, sanitize_subject
from app.repositories.campaigns import CampaignRepository
from app.repositories.email_stats import EmailStatsRepository
from app.repositories.participants import ParticipantRepository


def _candidates(resolution) -> list[dict]:
    return [{"event_id": e.id, "title": clip(e.title, 100), "event_date": e.event_date.date().isoformat()} for e in resolution.candidates]


# --------------------------------------------------------------------------- query_participants
class QueryParticipantsArgs(BaseModel):
    filter: ParticipantFilter = Field(default_factory=ParticipantFilter)
    aggregate: Literal["list", "count"] = "list"
    limit: Annotated[int, Field(ge=1, le=50)] = 20


class QueryParticipantsTool:
    name: ClassVar[str] = "query_participants"
    description: ClassVar[str] = (
        "Look up participants of the organisation by name, event, attendance and review. "
        "attended and has_review need an event that resolves to exactly one event. "
        "Use date_range presets (last_week, this_week, last_7_days, last_30_days) for dates. "
        "aggregate='count' returns only a number."
    )
    args_schema: ClassVar[type[BaseModel]] = QueryParticipantsArgs
    projection: ClassVar[dict[str, frozenset[str]]] = {
        "participants": frozenset({"id", "name"}),
        "events": frozenset({"id", "title", "event_date"}),
        "attendances": frozenset({"attended"}),
        "reviews": frozenset({"exists"}),
    }

    def filter_values(self, args: QueryParticipantsArgs) -> dict:
        return args.filter.model_dump(mode="json")

    def run(self, deps: ToolDeps, args: QueryParticipantsArgs) -> Envelope:
        res = deps.resolver.resolve(deps.session, deps.brand_id, args.filter)
        if res.ambiguous:
            return Envelope("ambiguous", {"candidates": _candidates(res)}, res.message)
        repo = ParticipantRepository(deps.session, deps.brand_id)
        if args.aggregate == "count":
            return Envelope("ok", {"count": repo.count(args.filter, res.event_ids)})
        limit = min(args.limit, deps.settings.list_max_limit)
        rows = []
        for r in repo.rows(args.filter, res.event_ids, limit):
            item: dict = {"participant_id": r.participant_id, "name": clip(r.name, 100)}
            if r.event_id is not None:
                item.update(event_id=r.event_id, event_title=clip(r.event_title or "", 100), attended=r.attended, reviewed=r.reviewed)
            rows.append(item)
        return Envelope("ok", rows, f"{len(rows)} shown")


# --------------------------------------------------------------------------- query_campaigns
class QueryCampaignsArgs(BaseModel):
    status: Literal["draft", "approved", "rejected"] | None = None
    name_contains: str | None = Field(default=None, max_length=100)
    latest: bool = False
    recipients: Literal["none", "count", "names"] = "count"
    limit: Annotated[int, Field(ge=1, le=10)] = 5


class QueryCampaignsTool:
    name: ClassVar[str] = "query_campaigns"
    description: ClassVar[str] = (
        "Look up earlier campaigns (drafts, approved, rejected) with recipient and delivered counts. "
        "latest=true returns only the most recent campaign."
    )
    args_schema: ClassVar[type[BaseModel]] = QueryCampaignsArgs
    projection: ClassVar[dict[str, frozenset[str]]] = {
        "campaigns": frozenset({"id", "name", "subject", "message", "status", "created_at", "approved_at"}),
        "campaign_recipients": frozenset({"count", "participant_names"}),
        "emails": frozenset({"delivered_count"}),
    }

    def filter_values(self, args: QueryCampaignsArgs) -> dict:
        return {"name_contains": args.name_contains}

    def run(self, deps: ToolDeps, args: QueryCampaignsArgs) -> Envelope:
        repo = CampaignRepository(deps.session, deps.brand_id)
        limit = min(args.limit, deps.settings.campaign_max_limit)
        rows = repo.find(args.status, args.name_contains, args.latest, limit)
        ids = [r.id for r in rows]
        counts = repo.recipient_counts(ids) if args.recipients != "none" else {}
        delivered = EmailStatsRepository(deps.session, deps.brand_id).delivered_counts(ids) if args.recipients != "none" else {}
        out = []
        for r in rows:
            item: dict = {
                "campaign_id": r.id, "name": clip(r.name, 100), "subject": clip(r.subject, 150), "message": clip(r.message, 1000),
                "status": r.status, "created_at": r.created_at.isoformat(), "approved_at": r.approved_at.isoformat() if r.approved_at else None,
            }
            if args.recipients != "none":
                item["recipient_count"] = counts.get(r.id, 0)
                item["delivered_count"] = delivered.get(r.id, 0)
            if args.recipients == "names":
                item["recipient_names"] = [clip(n, 100) for n in repo.recipient_names(r.id, 20)]
            out.append(item)
        return Envelope("ok", out, f"{len(out)} campaign(s)", card_ids=ids)


# --------------------------------------------------------------------------- create_campaign_draft
class CreateCampaignDraftArgs(BaseModel):
    name: Annotated[str, Field(min_length=1, max_length=100)]
    subject: Annotated[str, Field(min_length=1, max_length=150, description="One line, no newlines")]
    message: Annotated[str, Field(min_length=1, max_length=5000, description="Only the {{name}} placeholder is allowed")]
    segment: ParticipantFilter

    @field_validator("name")
    @classmethod
    def _name(cls, v: str) -> str:
        v = " ".join(v.split())
        if not v:
            raise ValueError("name must not be empty")
        return v

    @field_validator("subject")
    @classmethod
    def _subject(cls, v: str) -> str:
        v = sanitize_subject(v)
        if not v:
            raise ValueError("subject must not be empty")
        return v

    @field_validator("message")
    @classmethod
    def _message(cls, v: str) -> str:
        v = sanitize_message(v)
        if not v:
            raise ValueError("message must not be empty")
        return ensure_only_name_placeholder(v)


class CreateCampaignDraftTool:
    name: ClassVar[str] = "create_campaign_draft"
    description: ClassVar[str] = (
        "Create a campaign DRAFT for the admin to review. The server resolves the recipients from the segment. "
        "The draft is not sent. Only the {{name}} placeholder is allowed in the message."
    )
    args_schema: ClassVar[type[BaseModel]] = CreateCampaignDraftArgs
    projection: ClassVar[dict[str, frozenset[str]]] = {
        "participants": frozenset({"id", "name"}),
        "events": frozenset({"id", "title", "event_date"}),
        "attendances": frozenset({"attended"}),
        "reviews": frozenset({"exists"}),
        "campaigns": frozenset({"id", "name"}),
    }

    def filter_values(self, args: CreateCampaignDraftArgs) -> dict:
        return args.segment.model_dump(mode="json")

    def run(self, deps: ToolDeps, args: CreateCampaignDraftArgs) -> Envelope:
        res = deps.resolver.resolve(deps.session, deps.brand_id, args.segment)
        if res.ambiguous:
            return Envelope("ambiguous", {"candidates": _candidates(res)}, res.message)
        cap = deps.settings.max_recipients
        ids = ParticipantRepository(deps.session, deps.brand_id).ids(args.segment, res.event_ids, cap + 1)
        if not ids:
            return Envelope("error", None, "No participants match this segment, so no draft was created. Ask the admin to adjust the audience.")
        if len(ids) > cap:
            return Envelope("error", None, f"The segment has more than {cap} recipients, which is the limit. Ask the admin to narrow it.")
        key = hashlib.sha256(
            json.dumps([deps.user_id, str(deps.conversation_id), args.subject, args.message, args.segment.model_dump(mode="json")], sort_keys=True).encode()
        ).hexdigest()
        campaign_id, created = CampaignRepository(deps.session, deps.brand_id).create_draft(
            deps.user_id, args.name, args.subject, args.message, key, ids
        )
        note = "Draft created. The admin must review and approve it in the app." if created else "This draft already exists."
        return Envelope("ok", {"campaign_id": campaign_id, "name": args.name, "recipient_count": len(ids)}, note, card_ids=[campaign_id])


ALL_TOOLS = [QueryParticipantsTool(), QueryCampaignsTool(), CreateCampaignDraftTool()]

"""Resolves a ParticipantFilter's event part to concrete event ids, or to an 'ambiguous' answer."""
from dataclasses import dataclass, field
from zoneinfo import ZoneInfo

from sqlalchemy.orm import Session

from app.core.clock import Clock
from app.domain.filters import EventFilter, ParticipantFilter
from app.domain.models import EventRow
from app.repositories.events import EventRepository


@dataclass
class Resolution:
    event_ids: list[int] | None = None  # None: no event filter at all
    candidates: list[EventRow] = field(default_factory=list)
    ambiguous: bool = False
    message: str = ""


class AudienceResolver:
    def __init__(self, clock: Clock, tz: ZoneInfo, max_candidates: int = 5) -> None:
        self._clock, self._tz, self._max = clock, tz, max_candidates

    def resolve(self, session: Session, brand_id: int, flt: ParticipantFilter) -> Resolution:
        needs_single = flt.attended is not None or flt.has_review is not None
        events = EventRepository(session, brand_id)
        if flt.event is None:
            if needs_single:
                return Resolution(
                    ambiguous=True, candidates=events.latest(self._max),
                    message="attended and has_review need one event. Ask the admin which event they mean.",
                )
            return Resolution(event_ids=None)
        found = events.find(flt.event, self._clock.now(), self._tz)
        if needs_single and len(found) != 1:
            if found:
                msg = f"{len(found)} events match. Ask the admin which one they mean."
                cands = found[: self._max]
            else:
                msg = "No event matches. Ask the admin which event they mean."
                cands = events.latest(self._max)
            return Resolution(ambiguous=True, candidates=cands, message=msg)
        return Resolution(event_ids=[e.id for e in found])


def event_filter_is_empty(flt: EventFilter | None) -> bool:
    return flt is None or not any(v is not None for v in flt.model_dump().values())

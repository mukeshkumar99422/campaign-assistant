from datetime import datetime
from zoneinfo import ZoneInfo

from sqlalchemy import text

from app.core.clock import resolve_dates, resolve_preset
from app.domain.filters import EventFilter
from app.domain.models import EventRow
from app.repositories.base import BrandScopedRepository, like_pattern


class EventRepository(BrandScopedRepository):
    def find(self, flt: EventFilter, now: datetime, tz: ZoneInfo, cap: int = 200) -> list[EventRow]:
        where, params = ["brand_id = :b"], {"b": self.brand_id, "cap": cap}
        if flt.event_id is not None:
            where.append("id = :eid")
            params["eid"] = flt.event_id
        if flt.title_contains:
            where.append("lower(title) LIKE :t ESCAPE '\\'")
            params["t"] = like_pattern(flt.title_contains)
        start = end = None
        if flt.date_range:
            start, end = resolve_preset(flt.date_range, now)
        else:
            start, end = resolve_dates(flt.date_from, flt.date_to, tz)
        if start is not None:
            where.append("event_date >= :start")
            params["start"] = start
        if end is not None:
            where.append("event_date <= :end")
            params["end"] = end
        rows = self.session.execute(
            text(f"SELECT id, title, event_date FROM events WHERE {' AND '.join(where)} ORDER BY event_date DESC, id LIMIT :cap"),
            params,
        )
        return [EventRow(**r._mapping) for r in rows]

    def latest(self, n: int) -> list[EventRow]:
        rows = self.session.execute(
            text("SELECT id, title, event_date FROM events WHERE brand_id = :b ORDER BY event_date DESC, id LIMIT :n"),
            {"b": self.brand_id, "n": n},
        )
        return [EventRow(**r._mapping) for r in rows]

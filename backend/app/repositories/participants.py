"""Participant queries. They select id and name only, never email or notes."""
from sqlalchemy import text

from app.domain.filters import ParticipantFilter
from app.domain.models import ParticipantRow
from app.repositories.base import BrandScopedRepository, like_pattern


class ParticipantRepository(BrandScopedRepository):
    def _where(self, flt: ParticipantFilter, event_ids: list[int] | None) -> tuple[str, str, dict]:
        """Returns (from_clause, where_clause, params). event_ids None means no event filter."""
        params: dict = {"b": self.brand_id}
        conds = ["p.brand_id = :b"]
        if flt.name_contains:
            conds.append("lower(p.name) LIKE :n ESCAPE '\\'")
            params["n"] = like_pattern(flt.name_contains)
        if event_ids is None:
            return "participants p", " AND ".join(conds), params
        frm = (
            "participants p CROSS JOIN events e "
            "LEFT JOIN attendances a ON a.brand_id = p.brand_id AND a.participant_id = p.id AND a.event_id = e.id "
            "LEFT JOIN reviews r ON r.brand_id = p.brand_id AND r.participant_id = p.id AND r.event_id = e.id"
        )
        conds += ["e.brand_id = :b", "e.id = ANY(:event_ids)"]
        params["event_ids"] = list(event_ids)
        if flt.attended is not None:
            conds.append("a.attended = :attended")
            params["attended"] = flt.attended
        elif flt.has_review is None:
            conds.append("a.participant_id IS NOT NULL")
        if flt.has_review is not None:
            conds.append("(r.participant_id IS NOT NULL) = :has_review")
            params["has_review"] = flt.has_review
        return frm, " AND ".join(conds), params

    def rows(self, flt: ParticipantFilter, event_ids: list[int] | None, limit: int) -> list[ParticipantRow]:
        frm, where, params = self._where(flt, event_ids)
        params["limit"] = limit
        if event_ids is None:
            sql = f"SELECT p.id AS participant_id, p.name FROM {frm} WHERE {where} ORDER BY lower(p.name), p.id LIMIT :limit"
        else:
            sql = (
                "SELECT p.id AS participant_id, p.name, e.id AS event_id, e.title AS event_title, "
                "a.attended, (r.participant_id IS NOT NULL) AS reviewed "
                f"FROM {frm} WHERE {where} ORDER BY lower(p.name), p.id, e.event_date LIMIT :limit"
            )
        return [ParticipantRow(**r._mapping) for r in self.session.execute(text(sql), params)]

    def count(self, flt: ParticipantFilter, event_ids: list[int] | None) -> int:
        frm, where, params = self._where(flt, event_ids)
        return int(self.session.execute(text(f"SELECT count(DISTINCT p.id) FROM {frm} WHERE {where}"), params).scalar_one())

    def ids(self, flt: ParticipantFilter, event_ids: list[int] | None, cap: int) -> list[int]:
        frm, where, params = self._where(flt, event_ids)
        params["cap"] = cap
        rows = self.session.execute(
            text(f"SELECT DISTINCT p.id FROM {frm} WHERE {where} ORDER BY p.id LIMIT :cap"), params
        )
        return [r[0] for r in rows]

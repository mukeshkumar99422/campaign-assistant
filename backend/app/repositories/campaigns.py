from sqlalchemy import text

from app.domain.models import CampaignRow
from app.repositories.base import BrandScopedRepository, like_pattern

_COLS = "id, name, subject, message, status, version, created_at, approved_at"


class CampaignRepository(BrandScopedRepository):
    # ---- reads -------------------------------------------------------------
    def get(self, campaign_id: int) -> CampaignRow | None:
        row = self.session.execute(
            text(f"SELECT {_COLS} FROM campaigns WHERE id = :id AND brand_id = :b"),
            {"id": campaign_id, "b": self.brand_id},
        ).first()
        return CampaignRow(**row._mapping) if row else None

    def find(self, status: str | None, name_contains: str | None, latest: bool, limit: int) -> list[CampaignRow]:
        where, params = ["brand_id = :b"], {"b": self.brand_id, "limit": 1 if latest else limit}
        if status:
            where.append("status = :s")
            params["s"] = status
        if name_contains:
            where.append("lower(name) LIKE :n ESCAPE '\\'")
            params["n"] = like_pattern(name_contains)
        rows = self.session.execute(
            text(f"SELECT {_COLS} FROM campaigns WHERE {' AND '.join(where)} ORDER BY created_at DESC, id DESC LIMIT :limit"),
            params,
        )
        return [CampaignRow(**r._mapping) for r in rows]

    def recipient_counts(self, campaign_ids: list[int]) -> dict[int, int]:
        if not campaign_ids:
            return {}
        rows = self.session.execute(
            text("SELECT campaign_id, count(*) FROM campaign_recipients WHERE brand_id = :b AND campaign_id = ANY(:ids) GROUP BY campaign_id"),
            {"b": self.brand_id, "ids": campaign_ids},
        )
        return {r[0]: r[1] for r in rows}

    def recipient_names(self, campaign_id: int, limit: int) -> list[str]:
        rows = self.session.execute(
            text(
                "SELECT p.name FROM campaign_recipients cr JOIN participants p "
                "ON p.brand_id = cr.brand_id AND p.id = cr.participant_id "
                "WHERE cr.brand_id = :b AND cr.campaign_id = :c ORDER BY lower(p.name), p.id LIMIT :limit"
            ),
            {"b": self.brand_id, "c": campaign_id, "limit": limit},
        )
        return [r[0] for r in rows]

    def recipient_ids(self, campaign_id: int) -> list[int]:
        rows = self.session.execute(
            text("SELECT participant_id FROM campaign_recipients WHERE brand_id = :b AND campaign_id = :c ORDER BY participant_id"),
            {"b": self.brand_id, "c": campaign_id},
        )
        return [r[0] for r in rows]

    # ---- writes ------------------------------------------------------------
    def create_draft(
        self, user_id: int, name: str, subject: str, message: str, idempotency_key: str, participant_ids: list[int]
    ) -> tuple[int, bool]:
        """Insert campaign + recipients. Returns (campaign_id, created). A repeated key returns the existing draft."""
        row = self.session.execute(
            text(
                "INSERT INTO campaigns (brand_id, name, subject, message, created_by, idempotency_key) "
                "VALUES (:b, :n, :s, :m, :u, :k) ON CONFLICT (idempotency_key) DO NOTHING RETURNING id"
            ),
            {"b": self.brand_id, "n": name, "s": subject, "m": message, "u": user_id, "k": idempotency_key},
        ).first()
        if row is None:
            existing = self.session.execute(
                text("SELECT id FROM campaigns WHERE idempotency_key = :k AND brand_id = :b"),
                {"k": idempotency_key, "b": self.brand_id},
            ).first()
            if existing is None:  # key belongs to another brand: cannot happen (key includes user id) but fail closed
                raise RuntimeError("idempotency key conflict")
            return existing[0], False
        campaign_id = row[0]
        self.session.execute(
            text(
                "INSERT INTO campaign_recipients (brand_id, campaign_id, participant_id) "
                "SELECT :b, :c, unnest(CAST(:pids AS bigint[]))"
            ),
            {"b": self.brand_id, "c": campaign_id, "pids": participant_ids},
        )
        return campaign_id, True

    def approve(self, campaign_id: int, user_id: int, expected_version: int) -> bool:
        return self._one(
            "UPDATE campaigns SET status='approved', approved_by=:u, approved_at=now(), version=version+1 "
            "WHERE id=:id AND brand_id=:b AND status IN ('draft','rejected') AND version=:v",
            campaign_id, expected_version, u=user_id,
        )

    def reject(self, campaign_id: int, user_id: int, expected_version: int) -> bool:
        return self._one(
            "UPDATE campaigns SET status='rejected', rejected_by=:u, rejected_at=now(), version=version+1 "
            "WHERE id=:id AND brand_id=:b AND status='draft' AND version=:v",
            campaign_id, expected_version, u=user_id,
        )

    def edit(self, campaign_id: int, expected_version: int, name: str | None, subject: str | None, message: str | None) -> bool:
        return self._one(
            "UPDATE campaigns SET name=COALESCE(:n, name), subject=COALESCE(:s, subject), message=COALESCE(:m, message), "
            "version=version+1 WHERE id=:id AND brand_id=:b AND status IN ('draft','rejected') AND version=:v",
            campaign_id, expected_version, n=name, s=subject, m=message,
        )

    def _one(self, sql: str, campaign_id: int, version: int, **extra: object) -> bool:
        result = self.session.execute(text(sql), {"id": campaign_id, "b": self.brand_id, "v": version, **extra})
        return result.rowcount == 1

    def mark_queued(self, campaign_id: int, participant_ids: list[int]) -> None:
        if not participant_ids:
            return
        self.session.execute(
            text(
                "UPDATE campaign_recipients SET queued_at = now() WHERE brand_id = :b AND campaign_id = :c "
                "AND participant_id = ANY(:pids) AND queued_at IS NULL"
            ),
            {"b": self.brand_id, "c": campaign_id, "pids": participant_ids},
        )

    def unqueued_recipients(self, older_than_seconds: int, limit: int) -> list[tuple[int, int, bool]]:
        """(campaign_id, participant_id, email_exists) for approved campaigns whose recipients were never queued."""
        rows = self.session.execute(
            text(
                "SELECT cr.campaign_id, cr.participant_id, "
                "EXISTS (SELECT 1 FROM emails e WHERE e.campaign_id = cr.campaign_id AND e.participant_id = cr.participant_id) "
                "FROM campaign_recipients cr JOIN campaigns c ON c.brand_id = cr.brand_id AND c.id = cr.campaign_id "
                "WHERE cr.brand_id = :b AND cr.queued_at IS NULL AND c.status = 'approved' "
                "AND c.approved_at < now() - make_interval(secs => :age) "
                "ORDER BY cr.campaign_id, cr.participant_id LIMIT :limit"
            ),
            {"b": self.brand_id, "age": older_than_seconds, "limit": limit},
        )
        return [(r[0], r[1], r[2]) for r in rows]

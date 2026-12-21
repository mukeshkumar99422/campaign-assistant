from sqlalchemy import text

from app.repositories.base import BrandScopedRepository


class EmailStatsRepository(BrandScopedRepository):
    """Aggregates only: the application never hands email rows to the LLM or the UI."""

    def delivered_counts(self, campaign_ids: list[int]) -> dict[int, int]:
        if not campaign_ids:
            return {}
        rows = self.session.execute(
            text("SELECT campaign_id, count(*) FROM emails WHERE brand_id = :b AND campaign_id = ANY(:ids) GROUP BY campaign_id"),
            {"b": self.brand_id, "ids": campaign_ids},
        )
        return {r[0]: r[1] for r in rows}

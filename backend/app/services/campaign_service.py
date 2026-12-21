"""Campaign state machine (section 5) and the approve procedure (section 19.6)."""
import logging
import time
from contextlib import contextmanager
from typing import Iterator
from uuid import UUID, uuid4

from sqlalchemy.orm import Session

from app.core.db import session_scope
from app.core.errors import AppError, conflict, not_found
from app.domain.models import ALLOWED_ACTIONS, CampaignRow, CurrentUser
from app.infra.queue.job import EmailJob
from app.infra.queue.qstash_queue import EmailQueue
from app.repositories.campaigns import CampaignRepository
from app.repositories.email_stats import EmailStatsRepository
from app.services.audit_service import AuditService

log = logging.getLogger(__name__)
PREVIEW_SIZE = 10


def build_card(session: Session, brand_id: int, row: CampaignRow) -> dict:
    repo = CampaignRepository(session, brand_id)
    return {
        "id": row.id,
        "name": row.name,
        "subject": row.subject,
        "message": row.message,
        "status": row.status,
        "version": row.version,
        "recipient_count": repo.recipient_counts([row.id]).get(row.id, 0),
        "recipient_preview": repo.recipient_names(row.id, PREVIEW_SIZE),
        "delivered_count": EmailStatsRepository(session, brand_id).delivered_counts([row.id]).get(row.id, 0),
        "created_at": row.created_at.isoformat(),
        "approved_at": row.approved_at.isoformat() if row.approved_at else None,
        "allowed_actions": ALLOWED_ACTIONS[row.status],
    }


class CampaignService:
    def __init__(self, queue: EmailQueue, audit: AuditService) -> None:
        self._queue = queue
        self._audit = audit

    # ---- reads ---------------------------------------------------------------
    def get_card(self, user: CurrentUser, campaign_id: int) -> dict:
        with session_scope(user.brand_id) as s:
            row = CampaignRepository(s, user.brand_id).get(campaign_id)
            if row is None:
                raise not_found()
            return build_card(s, user.brand_id, row)

    # ---- writes (each is one atomic conditional UPDATE) ---------------------
    def edit(self, user: CurrentUser, campaign_id: int, expected_version: int, name: str | None, subject: str | None, message: str | None) -> dict:
        args = {"campaign_id": campaign_id, "expected_version": expected_version, "name": name, "subject": subject, "message": message}
        with self._audited(user, "campaign.edit", args):
            with session_scope(user.brand_id) as s:
                repo = CampaignRepository(s, user.brand_id)
                if not repo.edit(campaign_id, expected_version, name, subject, message):
                    raise self._failure(repo, campaign_id)
                return build_card(s, user.brand_id, repo.get(campaign_id))  # type: ignore[arg-type]

    def reject(self, user: CurrentUser, campaign_id: int, expected_version: int) -> dict:
        args = {"campaign_id": campaign_id, "expected_version": expected_version}
        with self._audited(user, "campaign.reject", args):
            with session_scope(user.brand_id) as s:
                repo = CampaignRepository(s, user.brand_id)
                if not repo.reject(campaign_id, user.id, expected_version):
                    raise self._failure(repo, campaign_id)
                return build_card(s, user.brand_id, repo.get(campaign_id))  # type: ignore[arg-type]

    def approve(self, user: CurrentUser, campaign_id: int, expected_version: int) -> dict:
        args = {"campaign_id": campaign_id, "expected_version": expected_version}
        with self._audited(user, "campaign.approve", args) as result:
            # (1) atomic update and commit
            with session_scope(user.brand_id) as s:
                repo = CampaignRepository(s, user.brand_id)
                if not repo.approve(campaign_id, user.id, expected_version):
                    raise self._failure(repo, campaign_id)
                participant_ids = repo.recipient_ids(campaign_id)
            # (2) publish after the commit, never inside the transaction
            jobs = [EmailJob(brand_id=user.brand_id, campaign_id=campaign_id, participant_id=p) for p in participant_ids]
            accepted = self._queue.publish(jobs)
            # (3) mark queued for accepted jobs only
            with session_scope(user.brand_id) as s:
                CampaignRepository(s, user.brand_id).mark_queued(campaign_id, [j.participant_id for j in accepted])
            # (4) return the updated campaign
            with session_scope(user.brand_id) as s:
                card = build_card(s, user.brand_id, CampaignRepository(s, user.brand_id).get(campaign_id))  # type: ignore[arg-type]
            card["queued_count"] = len(accepted)
            result.update({"recipients": len(jobs), "queued_count": len(accepted)})
            if len(accepted) < len(jobs):
                log.warning("campaign %s: %d of %d jobs queued, the reconciler retries the rest", campaign_id, len(accepted), len(jobs))
            return card

    # ---- helpers -------------------------------------------------------------
    @staticmethod
    def _failure(repo: CampaignRepository, campaign_id: int) -> AppError:
        """0 rows updated: 404 if the campaign does not exist for this brand, otherwise 409."""
        return not_found() if repo.get(campaign_id) is None else conflict()

    @contextmanager
    def _audited(self, user: CurrentUser, tool_name: str, arguments: dict) -> Iterator[dict]:
        trace_id: UUID = uuid4()
        started = time.monotonic()
        summary: dict = {}
        try:
            yield summary
        except AppError as exc:
            self._record(user, trace_id, tool_name, arguments, "error", exc.code, None, started)
            raise
        except Exception:
            self._record(user, trace_id, tool_name, arguments, "error", "INTERNAL", None, started)
            raise
        self._record(user, trace_id, tool_name, arguments, "success", None, summary, started)

    def _record(self, user: CurrentUser, trace_id: UUID, tool_name: str, arguments: dict, status: str,
                error_code: str | None, summary: dict | None, started: float) -> None:
        self._audit.record(
            brand_id=user.brand_id, user_id=user.id, trace_id=trace_id, tool_name=tool_name, source="ui",
            arguments=arguments, status=status, error_code=error_code, result_summary=summary,
            duration_ms=int((time.monotonic() - started) * 1000),
        )

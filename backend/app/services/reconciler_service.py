"""Repairs the case where the API died between commit and publish (section 19.7)."""
import asyncio
import logging

from app.core.config import get_settings
from app.core.db import plain_session, session_scope
from app.infra.queue.job import EmailJob
from app.infra.queue.qstash_queue import EmailQueue
from app.repositories.campaigns import CampaignRepository
from app.repositories.users import BrandRepository

log = logging.getLogger(__name__)
BATCH = 100
MAX_BATCHES_PER_BRAND = 20
MIN_AGE_SECONDS = 120


class ReconcilerService:
    def __init__(self, queue: EmailQueue, min_age_seconds: int = MIN_AGE_SECONDS) -> None:
        self._queue = queue
        self._min_age = min_age_seconds

    def run_once(self) -> int:
        with plain_session() as s:
            brand_ids = BrandRepository(s).list_ids()
        republished = 0
        for brand_id in brand_ids:
            republished += self._reconcile_brand(brand_id)
        if republished:
            log.info("reconciler republished %d email jobs", republished)
        return republished

    def _reconcile_brand(self, brand_id: int) -> int:
        republished = 0
        for _ in range(MAX_BATCHES_PER_BRAND):
            with session_scope(brand_id) as s:
                pending = CampaignRepository(s, brand_id).unqueued_recipients(self._min_age, BATCH)
            if not pending:
                break
            already = [(c, p) for c, p, exists in pending if exists]
            to_publish = [EmailJob(brand_id=brand_id, campaign_id=c, participant_id=p) for c, p, exists in pending if not exists]
            accepted = self._queue.publish(to_publish) if to_publish else []
            done: dict[int, list[int]] = {}
            for c, p in already:
                done.setdefault(c, []).append(p)  # an email row exists: only set queued_at
            for j in accepted:
                done.setdefault(j.campaign_id, []).append(j.participant_id)
            if not done:
                break  # no progress (queue down): try again next run
            with session_scope(brand_id) as s:
                repo = CampaignRepository(s, brand_id)
                for campaign_id, pids in done.items():
                    repo.mark_queued(campaign_id, pids)
            republished += len(accepted)
        return republished


async def reconciler_loop(service: ReconcilerService, interval: int) -> None:
    while True:
        try:
            await asyncio.to_thread(service.run_once)
        except Exception:
            log.exception("reconciler run failed")
        await asyncio.sleep(interval)

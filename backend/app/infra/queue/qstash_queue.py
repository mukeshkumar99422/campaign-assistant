import logging
from typing import Protocol

from qstash import QStash

from app.infra.queue.job import EmailJob

log = logging.getLogger(__name__)
BATCH_SIZE = 100


class EmailQueue(Protocol):
    def publish(self, jobs: list[EmailJob]) -> list[EmailJob]:
        """Returns the jobs that were accepted by the queue."""
        ...


def dedup_id(job: EmailJob) -> str:
    return f"email:{job.campaign_id}:{job.participant_id}"


class QStashEmailQueue:
    def __init__(self, token: str, worker_url: str, retries: int = 3, base_url: str | None = None) -> None:
        self._client = QStash(token, base_url=base_url or None)
        self._url = f"{worker_url.rstrip('/')}/internal/email/send"
        self._retries = retries

    def publish(self, jobs: list[EmailJob]) -> list[EmailJob]:
        accepted: list[EmailJob] = []
        for i in range(0, len(jobs), BATCH_SIZE):
            chunk = jobs[i : i + BATCH_SIZE]
            messages = [
                {"url": self._url, "body": j.model_dump(), "retries": self._retries, "deduplication_id": dedup_id(j)}
                for j in chunk
            ]
            try:
                self._client.message.batch_json(messages)  # type: ignore[arg-type]
                accepted.extend(chunk)
            except Exception:
                log.exception("QStash batch publish failed (%d jobs); the reconciler will retry them", len(chunk))
        return accepted


class UnconfiguredEmailQueue:
    """Used when QSTASH_TOKEN or WORKER_PUBLIC_URL is missing. Nothing is queued, the reconciler picks it up later."""

    def publish(self, jobs: list[EmailJob]) -> list[EmailJob]:
        log.warning("QStash is not configured: %d email jobs were NOT queued", len(jobs))
        return []

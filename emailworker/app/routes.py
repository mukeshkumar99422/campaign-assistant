import logging
from functools import lru_cache

from fastapi import APIRouter, Depends, Request
from pydantic import ValidationError

from app.config import get_settings
from app.db import session_scope
from app.email.sender import DbLogEmailSender
from app.models import EmailJob
from app.security import verified_body
from app.services.email_log_service import EmailLogService

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/internal")


@lru_cache
def get_email_log_service() -> EmailLogService:
    return EmailLogService(session_scope, DbLogEmailSender(), get_settings())


@router.post("/email/send")
def send_email(  # a plain def: FastAPI runs it in a thread, so blocking DB calls are fine
    request: Request,
    body: bytes = Depends(verified_body),
    service: EmailLogService = Depends(get_email_log_service),
):
    message_id = request.headers.get("Upstash-Message-Id", "")
    if not message_id:
        logger.error("missing Upstash-Message-Id header")
        return {"status": "skipped", "reason": "missing_message_id"}
    try:
        job = EmailJob.model_validate_json(body)
    except ValidationError:
        logger.error("bad email job payload")
        return {"status": "skipped", "reason": "bad_payload"}
    result = service.handle(job, message_id)  # raises on transient errors, so FastAPI returns 500 and QStash retries
    if result.status == "skipped":
        logger.warning("skipped campaign=%s participant=%s reason=%s", job.campaign_id, job.participant_id, result.reason)
        return {"status": "skipped", "reason": result.reason}
    return {"status": result.status}


@router.post("/email/failed")
async def email_failed(body: bytes = Depends(verified_body)):
    """Optional QStash failure callback: only logs the campaign and participant ids (version 1 writes no rows)."""
    try:
        import base64, json
        payload = json.loads(body)
        job = json.loads(base64.b64decode(payload.get("sourceBody", "")))
        logger.error("email permanently failed campaign=%s participant=%s", job.get("campaign_id"), job.get("participant_id"))
    except Exception:
        logger.error("email failure callback received (unreadable body)")
    return {"status": "logged"}

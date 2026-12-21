import logging
from contextlib import AbstractContextManager
from typing import Callable

from sqlalchemy.orm import Session

from app.config import WorkerSettings
from app.email.sender import EmailSender
from app.models import EmailJob, JobResult, OutgoingEmail
from app.rendering import render
from app.repositories import CampaignReader, ParticipantReader, RecipientReader

log = logging.getLogger(__name__)


class EmailLogService:
    def __init__(
        self, session_scope: Callable[[int], AbstractContextManager[Session]], sender: EmailSender, settings: WorkerSettings,
        campaigns: CampaignReader | None = None, recipients: RecipientReader | None = None, participants: ParticipantReader | None = None,
    ) -> None:
        self._session_scope, self._sender, self._settings = session_scope, sender, settings
        self._campaigns = campaigns or CampaignReader()
        self._recipients = recipients or RecipientReader()
        self._participants = participants or ParticipantReader()

    def handle(self, job: EmailJob, message_id: str) -> JobResult:
        with self._session_scope(job.brand_id) as session:  # sets app.brand_id, so RLS applies
            campaign = self._campaigns.get(session, job.campaign_id)
            if campaign is None or campaign.status != "approved":
                return JobResult.skipped("campaign_not_approved")
            if not self._recipients.exists(session, job.campaign_id, job.participant_id):
                return JobResult.skipped("not_a_recipient")
            participant = self._participants.get_for_email(session, job.participant_id)
            if participant is None:
                return JobResult.skipped("participant_not_found")
            email = OutgoingEmail(
                brand_id=job.brand_id, campaign_id=job.campaign_id, participant_id=job.participant_id,
                from_address=self._settings.email_from, to_address=participant.email,
                subject=render(campaign.subject, participant.name, single_line=True),
                message=render(campaign.message, participant.name),
            )
            logged = self._sender.send(session, email, message_id)
            return JobResult.logged() if logged else JobResult.duplicate()

from typing import Protocol

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.models import OutgoingEmail


class EmailSender(Protocol):
    def send(self, session: Session, email: OutgoingEmail, message_id: str) -> bool:
        """True if the email was recorded, False if it was a duplicate."""
        ...


INSERT_EMAIL = text(
    """
    INSERT INTO emails (brand_id, campaign_id, participant_id, from_address,
                        to_address, subject, message, upstash_message_id)
    VALUES (:brand_id, :campaign_id, :participant_id, :from_address,
            :to_address, :subject, :message, :message_id)
    ON CONFLICT DO NOTHING
    RETURNING id
    """
)


class DbLogEmailSender:
    """For now an email is only logged in the emails table. A real sender (e.g. SES) can replace this class."""

    def send(self, session: Session, email: OutgoingEmail, message_id: str) -> bool:
        row = session.execute(INSERT_EMAIL, {**email.model_dump(), "message_id": message_id}).first()
        return row is not None  # None means a unique constraint already had this email

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.models import CampaignInfo, ParticipantInfo


class CampaignReader:
    def get(self, session: Session, campaign_id: int) -> CampaignInfo | None:
        row = session.execute(
            text("SELECT id, status, subject, message FROM campaigns WHERE id = :id"), {"id": campaign_id}
        ).first()  # RLS hides campaigns of other brands
        return CampaignInfo(**row._mapping) if row else None


class RecipientReader:
    def exists(self, session: Session, campaign_id: int, participant_id: int) -> bool:
        return session.execute(
            text("SELECT 1 FROM campaign_recipients WHERE campaign_id = :c AND participant_id = :p"),
            {"c": campaign_id, "p": participant_id},
        ).first() is not None


class ParticipantReader:
    def get_for_email(self, session: Session, participant_id: int) -> ParticipantInfo | None:
        """The worker is the only service that reads participants.email."""
        row = session.execute(text("SELECT id, name, email FROM participants WHERE id = :id"), {"id": participant_id}).first()
        return ParticipantInfo(**row._mapping) if row else None

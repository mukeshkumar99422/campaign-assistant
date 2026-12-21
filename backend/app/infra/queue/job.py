from pydantic import BaseModel


class EmailJob(BaseModel):
    """QStash message contract. Keep identical to emailworker/app/models.py. Ids only, no PII."""

    brand_id: int
    campaign_id: int
    participant_id: int

from uuid import UUID

from pydantic import BaseModel, Field, field_validator, model_validator

from app.core.text import strip_control
from app.domain.validation import ensure_only_name_placeholder, sanitize_message, sanitize_subject


class LoginBody(BaseModel):
    identifier: str = Field(min_length=1, max_length=200)
    password: str = Field(min_length=1, max_length=200)


class ChatBody(BaseModel):
    conversation_id: UUID | None = None
    message: str = Field(min_length=1)  # the configurable max length is checked in the route


class VersionBody(BaseModel):
    expected_version: int = Field(ge=1)


class CampaignPatchBody(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=100)
    subject: str | None = Field(default=None, min_length=1, max_length=150)
    message: str | None = Field(default=None, min_length=1, max_length=5000)
    expected_version: int = Field(ge=1)

    @field_validator("name")
    @classmethod
    def _name(cls, v: str | None) -> str | None:
        if v is None:
            return v
        v = " ".join(strip_control(v).split())
        if not v:
            raise ValueError("name must not be empty")
        return v

    @field_validator("subject")
    @classmethod
    def _subject(cls, v: str | None) -> str | None:
        if v is None:
            return v
        v = sanitize_subject(v)
        if not v:
            raise ValueError("subject must not be empty")
        return v

    @field_validator("message")
    @classmethod
    def _message(cls, v: str | None) -> str | None:
        if v is None:
            return v
        v = sanitize_message(v)
        if not v:
            raise ValueError("message must not be empty")
        return ensure_only_name_placeholder(v)

    @model_validator(mode="after")
    def _at_least_one(self) -> "CampaignPatchBody":
        if self.name is None and self.subject is None and self.message is None:
            raise ValueError("provide at least one of name, subject, message")
        return self

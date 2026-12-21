from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class WorkerSettings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str
    qstash_current_signing_key: str
    qstash_next_signing_key: str
    worker_public_url: str  # no trailing slash, identical to the backend value
    email_from: str = "mukeshkumar@gmail.com"


@lru_cache
def get_settings() -> WorkerSettings:
    return WorkerSettings()  # type: ignore[call-arg]

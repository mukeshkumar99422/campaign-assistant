from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str
    app_timezone: str = "Asia/Kolkata"

    jwt_secret: str
    jwt_expire_minutes: int = 480
    cookie_secure: bool = False
    cors_origins: str = "http://localhost:5173"

    aws_region: str = "us-east-1"
    bedrock_model_id: str = "us.amazon.nova-2-lite-v1:0"
    aws_access_key_id: str = ""
    aws_secret_access_key: str = ""

    qstash_token: str = ""
    qstash_url: str = ""  # optional regional QStash base URL
    worker_public_url: str = ""  # no trailing slash

    max_recipients: int = 500
    history_window: int = 10
    agent_max_steps: int = 6
    chat_message_max_length: int = 1000
    list_default_limit: int = 20
    list_max_limit: int = 50
    campaign_default_limit: int = 5
    campaign_max_limit: int = 10
    ambiguity_candidates: int = 5
    reconcile_interval_seconds: int = 300
    reconciler_enabled: bool = True

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()  # type: ignore[call-arg]

from typing import Protocol

from langchain_aws import ChatBedrockConverse
from langchain_core.language_models import BaseChatModel

from app.core.config import Settings


class LlmProvider(Protocol):
    def chat_model(self) -> BaseChatModel: ...


class BedrockLlmProvider:
    """Amazon Nova 2 Lite through the Bedrock Converse API. Low temperature, reasoning off (the default)."""

    def __init__(self, settings: Settings) -> None:
        self._s = settings
        self._model: BaseChatModel | None = None

    def chat_model(self) -> BaseChatModel:
        if self._model is None:
            kwargs: dict = {"model": self._s.bedrock_model_id, "region_name": self._s.aws_region, "temperature": 0, "max_tokens": 1500}
            if self._s.aws_access_key_id and self._s.aws_secret_access_key:
                kwargs["aws_access_key_id"] = self._s.aws_access_key_id
                kwargs["aws_secret_access_key"] = self._s.aws_secret_access_key
            self._model = ChatBedrockConverse(**kwargs)
        return self._model

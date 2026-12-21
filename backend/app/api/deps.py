"""Wiring. Services depend on small protocols (EmailQueue, LlmProvider) so tests can override them with fakes."""
from dataclasses import dataclass
from functools import lru_cache

from fastapi import Cookie, Depends

from app.agent.graph import build_agent
from app.agent.llm import BedrockLlmProvider, LlmProvider
from app.agent.tools.executor import ToolExecutor
from app.core.clock import SystemClock
from app.core.config import Settings, get_settings
from app.domain.models import CurrentUser
from app.infra.queue.qstash_queue import EmailQueue, QStashEmailQueue, UnconfiguredEmailQueue
from app.services.audit_service import AuditService
from app.services.auth_service import AuthService
from app.services.campaign_service import CampaignService
from app.services.chat_service import ChatService


@lru_cache
def get_clock() -> SystemClock:
    return SystemClock(get_settings().app_timezone)


@lru_cache
def get_audit() -> AuditService:
    return AuditService()


@lru_cache
def get_queue() -> EmailQueue:
    s = get_settings()
    if s.qstash_token and s.worker_public_url:
        return QStashEmailQueue(s.qstash_token, s.worker_public_url, base_url=s.qstash_url or None)
    return UnconfiguredEmailQueue()


@lru_cache
def get_llm() -> LlmProvider:
    return BedrockLlmProvider(get_settings())


def get_auth_service(settings: Settings = Depends(get_settings)) -> AuthService:
    return AuthService(settings)


def get_campaign_service(queue: EmailQueue = Depends(get_queue), audit: AuditService = Depends(get_audit)) -> CampaignService:
    return CampaignService(queue, audit)




@lru_cache
def _chat_service_singleton() -> ChatService:
    s, clock, audit = get_settings(), get_clock(), get_audit()
    executor = ToolExecutor(s, clock, clock.tz, audit)
    agent = build_agent(get_llm(), executor)
    return ChatService(agent, s, clock, audit, s.app_timezone)


def get_chat_service() -> ChatService:
    return _chat_service_singleton()


def get_current_user(access_token: str | None = Cookie(default=None), auth: AuthService = Depends(get_auth_service)) -> CurrentUser:
    """Layer 1: JWT cookie, user reloaded from the DB, brand_id from the user row only."""
    return auth.user_from_token(access_token)

import asyncio
from uuid import UUID

from fastapi import APIRouter, Depends, Response

from app.api.deps import get_auth_service, get_campaign_service, get_chat_service, get_current_user
from app.api.schemas.models import CampaignPatchBody, ChatBody, LoginBody, VersionBody
from app.core.config import Settings, get_settings
from app.core.errors import validation_error
from app.domain.models import CurrentUser
from app.services.auth_service import AuthService
from app.services.campaign_service import CampaignService
from app.services.chat_service import ChatService

auth_router = APIRouter(prefix="/auth", tags=["auth"])
chat_router = APIRouter(prefix="/chat", tags=["chat"])
campaign_router = APIRouter(prefix="/campaigns", tags=["campaigns"])


def _user_json(u: CurrentUser) -> dict:
    return {"id": u.id, "name": u.name, "login_id": u.login_id, "brand_name": u.brand_name}


@auth_router.post("/login")
def login(body: LoginBody, response: Response, auth: AuthService = Depends(get_auth_service), settings: Settings = Depends(get_settings)):
    result = auth.login(body.identifier, body.password)
    response.set_cookie(
        "access_token", result.token, httponly=True, samesite="lax", secure=settings.cookie_secure,
        max_age=settings.jwt_expire_minutes * 60, path="/",
    )
    return {"user": _user_json(result.user)}


@auth_router.post("/logout")
def logout(response: Response, settings: Settings = Depends(get_settings)):
    response.delete_cookie("access_token", path="/", httponly=True, samesite="lax", secure=settings.cookie_secure)
    return {"ok": True}


@auth_router.get("/me")
def me(user: CurrentUser = Depends(get_current_user)):
    return {"user": _user_json(user)}


@chat_router.post("")
async def chat(
    body: ChatBody, user: CurrentUser = Depends(get_current_user), service: ChatService = Depends(get_chat_service),
    settings: Settings = Depends(get_settings),
):
    message = body.message.strip()
    if not message:
        raise validation_error("message must not be empty")
    if len(message) > settings.chat_message_max_length:
        raise validation_error(f"message is too long (max {settings.chat_message_max_length} characters)")
    result = await service.handle(user, body.conversation_id, message)
    return result.to_dict()  # chat-level violations are HTTP 200 with the error object set


@chat_router.get("/conversations/{conversation_id}/messages")
async def transcript(conversation_id: UUID, user: CurrentUser = Depends(get_current_user), service: ChatService = Depends(get_chat_service)):
    return {"messages": await asyncio.to_thread(service.transcript, user, conversation_id)}


@campaign_router.get("/{campaign_id}")
def get_campaign(campaign_id: int, user: CurrentUser = Depends(get_current_user), svc: CampaignService = Depends(get_campaign_service)):
    return svc.get_card(user, campaign_id)


@campaign_router.patch("/{campaign_id}")
def edit_campaign(campaign_id: int, body: CampaignPatchBody, user: CurrentUser = Depends(get_current_user), svc: CampaignService = Depends(get_campaign_service)):
    return svc.edit(user, campaign_id, body.expected_version, body.name, body.subject, body.message)


@campaign_router.post("/{campaign_id}/approve")
def approve_campaign(campaign_id: int, body: VersionBody, user: CurrentUser = Depends(get_current_user), svc: CampaignService = Depends(get_campaign_service)):
    return svc.approve(user, campaign_id, body.expected_version)


@campaign_router.post("/{campaign_id}/reject")
def reject_campaign(campaign_id: int, body: VersionBody, user: CurrentUser = Depends(get_current_user), svc: CampaignService = Depends(get_campaign_service)):
    return svc.reject(user, campaign_id, body.expected_version)

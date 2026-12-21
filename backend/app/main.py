import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.deps import get_queue
from app.api.routers import auth_router, campaign_router, chat_router
from app.core.config import get_settings
from app.core.db import assert_safe_role
from app.core.errors import install_exception_handlers
from app.services.reconciler_service import ReconcilerService, reconciler_loop

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    assert_safe_role()  # fail loudly if the DB role is a superuser or has BYPASSRLS
    task = None
    if settings.reconciler_enabled:
        task = asyncio.create_task(reconciler_loop(ReconcilerService(get_queue()), settings.reconcile_interval_seconds))
    yield
    if task:
        task.cancel()


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(title="Campaign Assistant API", lifespan=lifespan)
    app.add_middleware(
        CORSMiddleware, allow_origins=settings.cors_origin_list, allow_credentials=True,
        allow_methods=["GET", "POST", "PATCH"], allow_headers=["Content-Type"],
    )
    install_exception_handlers(app)
    app.include_router(auth_router)
    app.include_router(chat_router)
    app.include_router(campaign_router)

    @app.get("/health")
    def health() -> dict:
        return {"status": "ok"}

    return app


app = create_app()

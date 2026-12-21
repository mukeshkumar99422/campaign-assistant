import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.db import assert_safe_role
from app.routes import router

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")


@asynccontextmanager
async def lifespan(app: FastAPI):
    assert_safe_role()
    yield


app = FastAPI(title="Campaign Assistant Email Worker", lifespan=lifespan)
app.include_router(router)


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}

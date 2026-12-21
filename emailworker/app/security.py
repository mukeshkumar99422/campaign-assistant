from functools import lru_cache

from fastapi import HTTPException, Request
from qstash import Receiver

from app.config import get_settings


@lru_cache
def get_receiver() -> Receiver:
    s = get_settings()
    return Receiver(current_signing_key=s.qstash_current_signing_key, next_signing_key=s.qstash_next_signing_key)


async def verified_body(request: Request) -> bytes:
    """First step of the handler: read the raw body once, verify the QStash signature, only then parse."""
    body = await request.body()
    signature = request.headers.get("Upstash-Signature", "")
    try:
        get_receiver().verify(
            body=body.decode(),
            signature=signature,
            url=f"{get_settings().worker_public_url}{request.url.path}",  # the exact URL QStash called
        )
    except Exception:
        raise HTTPException(status_code=401, detail="invalid_signature")
    return body

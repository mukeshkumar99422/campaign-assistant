"""Worker checks from section 19.10. Needs a Postgres database with the schema and seed loaded (DATABASE_URL)."""
import base64
import hashlib
import json
import time

import jwt
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.config import get_settings
from app.db import get_engine, session_scope
from app.main import app

URL_PATH = "/internal/email/send"


def sign(body: bytes, key: str | None = None, path: str = URL_PATH) -> str:
    s = get_settings()
    now = int(time.time())
    claims = {
        "iss": "Upstash", "sub": f"{s.worker_public_url}{path}", "iat": now, "nbf": now, "exp": now + 300,
        "jti": "x", "body": base64.urlsafe_b64encode(hashlib.sha256(body).digest()).decode().rstrip("="),
    }
    return jwt.encode(claims, key or s.qstash_current_signing_key, algorithm="HS256")


@pytest.fixture()
def client():
    with TestClient(app) as c:
        yield c


@pytest.fixture()
def approved_campaign():
    """An approved campaign (brand 1) with 2 recipients, created directly. Cleaned up through a fresh DB per run."""
    with get_engine().begin() as conn:
        conn.execute(text("SELECT set_config('app.brand_id', '1', true)"))
        uid = conn.execute(text("SELECT id FROM users WHERE brand_id = 1 LIMIT 1")).scalar_one()
        cid = conn.execute(text(
            "INSERT INTO campaigns (brand_id, name, subject, message, status, created_by, approved_by, approved_at) "
            "VALUES (1, 'T', E'Hello\\n{{name}}', 'Hi {{name}}, bye', 'approved', :u, :u, now()) RETURNING id"), {"u": uid}).scalar_one()
        pids = [r[0] for r in conn.execute(text("SELECT id FROM participants WHERE brand_id = 1 ORDER BY id LIMIT 2"))]
        for p in pids:
            conn.execute(text("INSERT INTO campaign_recipients (brand_id, campaign_id, participant_id) VALUES (1, :c, :p)"), {"c": cid, "p": p})
    return cid, pids


def post(client, payload: dict | bytes, msg_id: str | None = "msg-1", signed: bool = True, key: str | None = None):
    body = payload if isinstance(payload, bytes) else json.dumps(payload).encode()
    headers = {"Content-Type": "application/json"}
    if signed:
        headers["Upstash-Signature"] = sign(body, key)
    if msg_id:
        headers["Upstash-Message-Id"] = msg_id
    return client.post(URL_PATH, content=body, headers=headers)


def email_rows(cid: int) -> list:
    with session_scope(1) as s:
        return s.execute(text("SELECT to_address, from_address, subject, message, upstash_message_id FROM emails WHERE campaign_id = :c"), {"c": cid}).all()


def test_invalid_or_missing_signature_is_401(client, approved_campaign):
    cid, pids = approved_campaign
    job = {"brand_id": 1, "campaign_id": cid, "participant_id": pids[0]}
    assert post(client, job, signed=False).status_code == 401
    assert post(client, job, key="wrong-key").status_code == 401
    assert email_rows(cid) == []


def test_valid_message_logs_one_rendered_email(client, approved_campaign):
    cid, pids = approved_campaign
    r = post(client, {"brand_id": 1, "campaign_id": cid, "participant_id": pids[0]}, msg_id="m-valid")
    assert r.status_code == 200 and r.json() == {"status": "logged"}
    rows = email_rows(cid)
    assert len(rows) == 1
    to, frm, subject, message, mid = rows[0]
    assert "{{name}}" not in subject + message and "\n" not in subject
    assert frm == get_settings().email_from and mid == "m-valid" and "@" in to


def test_redelivery_and_republish_create_no_duplicate(client, approved_campaign):
    cid, pids = approved_campaign
    job = {"brand_id": 1, "campaign_id": cid, "participant_id": pids[0]}
    assert post(client, job, msg_id="m-a").json() == {"status": "logged"}
    assert post(client, job, msg_id="m-a").json() == {"status": "duplicate"}  # same message id
    assert post(client, job, msg_id="m-b").json() == {"status": "duplicate"}  # republished later, new id
    assert len(email_rows(cid)) == 1


def test_not_approved_campaign_is_skipped(client):
    with get_engine().begin() as conn:
        conn.execute(text("SELECT set_config('app.brand_id', '1', true)"))
        uid = conn.execute(text("SELECT id FROM users WHERE brand_id = 1 LIMIT 1")).scalar_one()
        cid = conn.execute(text("INSERT INTO campaigns (brand_id, name, subject, message, created_by) VALUES (1,'D','s','m',:u) RETURNING id"), {"u": uid}).scalar_one()
        pid = conn.execute(text("SELECT id FROM participants WHERE brand_id = 1 LIMIT 1")).scalar_one()
        conn.execute(text("INSERT INTO campaign_recipients (brand_id, campaign_id, participant_id) VALUES (1,:c,:p)"), {"c": cid, "p": pid})
    r = post(client, {"brand_id": 1, "campaign_id": cid, "participant_id": pid}, msg_id="m-draft")
    assert r.status_code == 200 and r.json()["status"] == "skipped"
    assert email_rows(cid) == []


def test_wrong_brand_is_skipped_by_rls(client, approved_campaign):
    cid, pids = approved_campaign
    r = post(client, {"brand_id": 2, "campaign_id": cid, "participant_id": pids[0]}, msg_id="m-brand")
    assert r.status_code == 200 and r.json()["status"] == "skipped"
    assert email_rows(cid) == []


def test_bad_payload_and_missing_message_id_are_200_skipped(client):
    assert post(client, {"brand_id": "x"}).json() == {"status": "skipped", "reason": "bad_payload"}
    assert post(client, b"not json").json() == {"status": "skipped", "reason": "bad_payload"}
    r = post(client, {"brand_id": 1, "campaign_id": 1, "participant_id": 1}, msg_id=None)
    assert r.json() == {"status": "skipped", "reason": "missing_message_id"}


def test_database_down_is_500_so_qstash_retries(client, approved_campaign, monkeypatch):
    from app.routes import get_email_log_service

    cid, pids = approved_campaign
    service = get_email_log_service()
    def boom(_brand_id):
        raise RuntimeError("database unavailable")
    monkeypatch.setattr(service, "_session_scope", boom)
    c = TestClient(app, raise_server_exceptions=False)
    assert post(c, {"brand_id": 1, "campaign_id": cid, "participant_id": pids[0]}, msg_id="m-down").status_code == 500

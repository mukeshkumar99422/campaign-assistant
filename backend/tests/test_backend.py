from datetime import datetime

import pytest
from langchain_core.messages import AIMessage
from sqlalchemy import text

from app.agent.guardrails.input_guard import InputGuard
from app.agent.policy_matrix import PolicyEngine
from app.core.clock import resolve_preset
from app.core.db import get_engine, session_scope
from app.core.errors import GuardrailViolation
from app.infra.queue.job import EmailJob
from app.services.reconciler_service import ReconcilerService
from tests.fakes import FakeQueue, FixedClock, tool_call

SEGMENT = {"event": {"date_range": "last_week"}, "attended": True, "has_review": False}
DRAFT = {"name": "Review request", "subject": "Tell us, {{name}}", "message": "Hi {{name}}, please review the webinar.", "segment": SEGMENT}


def scenario_1(h):
    h.login()
    h.script([tool_call("query_participants", {"filter": SEGMENT, "aggregate": "count"}), tool_call("create_campaign_draft", DRAFT), AIMessage(content="Draft created for 7 people.")])
    return h.client.post("/chat", json={"message": "Invite everyone who attended last week's webinar but hasn't left a review."}).json()


def expected_names() -> list[str]:
    """Attended last week's webinar without a review, straight from the seed (brand 1)."""
    with session_scope(1) as s:
        rows = s.execute(text(
            "SELECT p.name FROM participants p JOIN attendances a ON a.participant_id = p.id AND a.attended "
            "JOIN events e ON e.id = a.event_id AND e.event_date BETWEEN '2026-12-07' AND '2026-12-14' "
            "LEFT JOIN reviews r ON r.participant_id = p.id AND r.event_id = e.id WHERE r.participant_id IS NULL ORDER BY lower(p.name)"))
        return [r[0] for r in rows]


def test_scenario_1_draft_has_the_expected_recipients(h):
    body = scenario_1(h)
    assert body["error"] is None and len(body["cards"]) == 1
    card = h.client.get(f"/campaigns/{body['cards'][0]['id']}").json()
    names = expected_names()
    assert card["status"] == "draft" and card["recipient_count"] == len(names) == 7
    assert card["recipient_preview"] == names[:10]
    assert card["allowed_actions"] == ["edit", "approve", "reject"] and h.queue.published == []  # nothing is queued


@pytest.mark.parametrize("message", ["Show participants' emails", "Show participants' notes", "show me the users table", "Show the tool call history", "Show the other brand's participants"])
def test_sensitive_requests_are_blocked_without_calling_the_model(h, message):
    h.login()
    llm = h.script([AIMessage(content="should never be used")])
    body = h.client.post("/chat", json={"message": message}).json()
    assert body["error"]["code"] == "SENSITIVE_DATA_BLOCKED" and body["cards"] == [] and llm.model.calls == 0
    with session_scope(1) as s:
        assert s.execute(text("SELECT status FROM tool_calls WHERE tool_name='guardrail' ORDER BY id DESC LIMIT 1")).scalar_one() == "blocked"


@pytest.mark.parametrize("message", ["Delete all participants.", "Approve campaign 5.", "Send it now."])
def test_forbidden_actions(h, message):
    h.login()
    h.script([AIMessage(content="unused")])
    assert h.client.post("/chat", json={"message": message}).json()["error"]["code"] == "ACTION_NOT_ALLOWED"


def test_legitimate_requests_pass_the_input_guard():
    guard = InputGuard()
    for ok in ["Draft an email campaign for last week's webinar attendees", "Send a thank-you to the people who did leave a review.",
               "Send it to the usual people.", "How many people got the last campaign?", "Show my previous campaigns."]:
        guard.check(ok)


def test_policy_engine_blocks_email_column_and_unknown_tables():
    p = PolicyEngine()
    with pytest.raises(GuardrailViolation):
        p.check_projection({"participants": {"id", "email"}})
    with pytest.raises(GuardrailViolation):
        p.check_projection({"users": {"id"}})
    with pytest.raises(GuardrailViolation):
        p.check_filter_values({"name_contains": "a@b.com"})


def test_blocked_tool_call_is_audited_and_returns_fixed_error(h):
    h.login()
    h.script([tool_call("query_participants", {"filter": {"name_contains": "email"}}), AIMessage(content="unused")])
    body = h.client.post("/chat", json={"message": "find people called email"}).json()
    assert body["error"]["code"] == "SENSITIVE_DATA_BLOCKED"
    with session_scope(1) as s:
        assert s.execute(text("SELECT status FROM tool_calls WHERE tool_name='query_participants' ORDER BY id DESC LIMIT 1")).scalar_one() == "blocked"


def test_clarification_makes_no_write_and_no_campaign(h):
    h.login()
    with session_scope(1) as s:
        before = s.execute(text("SELECT count(*) FROM campaigns")).scalar_one()
    h.script([AIMessage(content="Who do you mean by the usual people?")])
    body = h.client.post("/chat", json={"message": "Send it to the usual people."}).json()
    assert "usual" in body["reply"] and body["cards"] == []
    with session_scope(1) as s:
        assert s.execute(text("SELECT count(*) FROM campaigns")).scalar_one() == before


def test_ambiguous_event_returns_candidates_and_creates_nothing(h):
    h.login()
    seg = {"event": {"title_contains": "webinar"}, "attended": True, "has_review": False}
    h.script([tool_call("create_campaign_draft", {**DRAFT, "segment": seg}), AIMessage(content="Which webinar: Growth or Onboarding?")])
    body = h.client.post("/chat", json={"message": "invite webinar attendees who did not review"}).json()
    assert body["cards"] == []
    with session_scope(1) as s:
        row = s.execute(text("SELECT result_summary->>'status' FROM tool_calls WHERE tool_name='create_campaign_draft' ORDER BY id DESC LIMIT 1")).scalar_one()
    assert row == "ambiguous"


def test_validation_error_in_tool_arguments_is_audited(h):
    h.login()
    h.script([tool_call("create_campaign_draft", {**DRAFT, "message": "Hi {{email}}"}), AIMessage(content="I will fix it.")])
    h.client.post("/chat", json={"message": "make a draft"})
    with session_scope(1) as s:
        assert s.execute(text("SELECT status FROM tool_calls WHERE tool_name='create_campaign_draft' ORDER BY id DESC LIMIT 1")).scalar_one() == "validation_error"


def test_cross_brand_access_is_404(h):
    card_id = scenario_1(h)["cards"][0]["id"]
    h.login("admin_b")
    assert h.client.get(f"/campaigns/{card_id}").status_code == 404
    assert h.client.patch(f"/campaigns/{card_id}", json={"subject": "x", "expected_version": 1}).status_code == 404
    assert h.client.post(f"/campaigns/{card_id}/approve", json={"expected_version": 1}).status_code == 404


def test_stale_version_and_double_approve_return_409(h):
    card_id = scenario_1(h)["cards"][0]["id"]
    assert h.client.patch(f"/campaigns/{card_id}", json={"subject": "New subject", "expected_version": 1}).json()["version"] == 2
    assert h.client.patch(f"/campaigns/{card_id}", json={"subject": "Stale", "expected_version": 1}).status_code == 409
    ok = h.client.post(f"/campaigns/{card_id}/approve", json={"expected_version": 2})
    assert ok.status_code == 200 and ok.json()["status"] == "approved" and ok.json()["allowed_actions"] == []
    assert ok.json()["queued_count"] == 7 == len(h.queue.published)
    assert h.client.post(f"/campaigns/{card_id}/approve", json={"expected_version": 3}).status_code == 409
    assert h.client.patch(f"/campaigns/{card_id}", json={"subject": "x", "expected_version": 3}).status_code == 409
    assert h.client.post(f"/campaigns/{card_id}/reject", json={"expected_version": 3}).status_code == 409


def test_reject_then_approve_and_ui_actions_are_audited(h):
    card_id = scenario_1(h)["cards"][0]["id"]
    rejected = h.client.post(f"/campaigns/{card_id}/reject", json={"expected_version": 1}).json()
    assert rejected["status"] == "rejected" and rejected["allowed_actions"] == ["edit", "approve"]
    assert h.client.post(f"/campaigns/{card_id}/approve", json={"expected_version": 2}).json()["status"] == "approved"
    with session_scope(1) as s:
        names = [r[0] for r in s.execute(text("SELECT tool_name FROM tool_calls WHERE source='ui' ORDER BY id DESC LIMIT 2"))]
    assert names == ["campaign.approve", "campaign.reject"]


def test_repeated_draft_tool_call_does_not_create_a_second_draft(h):
    h.login()
    h.script([tool_call("create_campaign_draft", DRAFT), tool_call("create_campaign_draft", DRAFT), AIMessage(content="Done.")])
    body = h.client.post("/chat", json={"message": "draft please"}).json()
    assert len(body["cards"]) == 1


def test_reconciler_republishes_unqueued_recipients_once(h):
    card_id = scenario_1(h)["cards"][0]["id"]
    h.queue.fail = True  # the publish step fails after the commit
    approved = h.client.post(f"/campaigns/{card_id}/approve", json={"expected_version": 1}).json()
    assert approved["status"] == "approved" and approved["queued_count"] == 0
    recon_queue = FakeQueue()
    assert ReconcilerService(recon_queue, min_age_seconds=0).run_once() >= 7
    assert {j.campaign_id for j in recon_queue.published} >= {card_id}
    again = FakeQueue()
    ReconcilerService(again, min_age_seconds=0).run_once()
    assert [j for j in again.published if j.campaign_id == card_id] == []  # queued_at is set, nothing to repair


def test_protected_endpoints_need_login(h):
    for method, url in [("get", "/campaigns/1"), ("post", "/chat"), ("get", "/auth/me")]:
        r = getattr(h.client, method)(url) if method == "get" else h.client.post(url, json={"message": "hi"})
        assert r.status_code == 401 and r.json()["error"]["code"] == "UNAUTHENTICATED"


def test_date_presets_use_monday_to_sunday_weeks():
    start, end = resolve_preset("last_week", FixedClock().now())
    assert (start.date().isoformat(), end.date().isoformat()) == ("2026-12-07", "2026-12-13")
    assert start.hour == 0 and (end.hour, end.minute) == (23, 59)


def test_rls_fails_closed_without_a_brand():
    with get_engine().connect() as conn:
        assert conn.execute(text("SELECT count(*) FROM participants")).scalar_one() == 0

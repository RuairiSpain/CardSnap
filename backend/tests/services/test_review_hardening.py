"""Review hardening (docs/REVIEW.md): rate limits, 413, runtime guard, Stripe idempotency race, GDPR erase completeness,
tenant isolation, usage metering and competition division ids."""

from __future__ import annotations

import asyncio
import hashlib
import hmac
import json
import uuid
from types import SimpleNamespace
from typing import Any

import pytest
import sqlalchemy as sa
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.api.deps import _client_ip, _strip_port
from app.api.errors import http_error_handler
from app.api.middleware import BodyLimitMiddleware, PayloadTooLargeError
from app.core.container import build_container
from app.core.errors import AppError
from app.core.rate_limit import DEFAULT_POLICIES, Policy, RateLimiter
from app.db.models import AuditLog, Club, Correction, ScanPlayer, StripeEvent, UsageEvent, WebhookDelivery
from app.db.repositories.platform import StripeEventRepository
from app.domain.enums import UsageEventKind
from app.domain.redaction import ERASED_NAME
from app.services.base import Actor
from app.services.usage_service import UsageService
from app.services.webhook_service import signature_header
from tests.api.test_scans import PARS, setup_card_course
from tests.conftest import Api, make_settings, truth_card

UPLOAD = {"purpose": "scan", "content_type": "image/jpeg", "size_bytes": 1000}


# --- rate limiting (API.md §0.6) ------------------------------------------------------------------


def test_capture_rate_limit_is_429_with_retry_after(api: Api) -> None:
    api.create_club()
    api.container.rate_limiter = RateLimiter({**DEFAULT_POLICIES, "capture_user": Policy(capacity=2, refill_per_second=0.01)})
    origin = {"Origin": "http://localhost:5173"}
    for _ in range(2):
        assert api.client.post("/api/v1/uploads", json=UPLOAD, headers=api.h()).status_code == 201
    limited = api.client.post("/api/v1/uploads", json=UPLOAD, headers={**api.h(), **origin})
    error = limited.json()["error"]
    assert limited.status_code == 429 and error["code"] == "rate_limited"
    assert 1 <= int(limited.headers["retry-after"]) <= 100 and error["details"]["policy"] == "capture_user"
    assert error["details"]["retry_after"] == int(limited.headers["retry-after"])
    # The 429 still carries CORS headers and exposes Retry-After to the browser.
    assert limited.headers["access-control-allow-origin"] == "http://localhost:5173"
    assert "retry-after" in limited.headers["access-control-expose-headers"].lower()
    # Another user of the same club has their own bucket.
    api.add_member("second@demo.test", "staff")
    assert api.client.post("/api/v1/uploads", json=UPLOAD, headers=api.h("second@demo.test")).status_code == 201


def test_public_token_lookup_is_limited_per_client_ip(api: Api) -> None:
    first = {"X-Forwarded-For": "198.51.100.7, 203.0.113.9:4567"}
    for _ in range(10):
        res = api.client.get("/api/v1/invites/lookup", params={"token": "x" * 20}, headers=first)
        assert res.json()["error"]["code"] == "invite_invalid"
    blocked = api.client.get("/api/v1/invites/lookup", params={"token": "x" * 20}, headers=first)
    assert blocked.status_code == 429 and blocked.json()["error"]["details"]["policy"] == "token_ip"
    # Spoofing the left-most entry does not help: the right-most (front-end) address is the key.
    spoofed = {"X-Forwarded-For": "1.2.3.4, 203.0.113.9"}
    assert api.client.get("/api/v1/invites/lookup", params={"token": "x" * 20}, headers=spoofed).status_code == 429
    other = {"X-Forwarded-For": "203.0.113.10"}
    assert api.client.get("/api/v1/invites/lookup", params={"token": "x" * 20}, headers=other).status_code == 404
    api.container.rate_limiter.enabled = False
    assert api.client.get("/api/v1/invites/lookup", params={"token": "x" * 20}, headers=first).status_code == 404


def test_client_ip_parsing() -> None:
    assert _strip_port("203.0.113.9:4567") == "203.0.113.9"
    assert _strip_port("[2001:db8::1]:443") == "2001:db8::1"
    assert _strip_port("2001:db8::1") == "2001:db8::1"
    assert _strip_port("203.0.113.9") == "203.0.113.9"
    request: Any = SimpleNamespace(headers={"x-forwarded-for": "10.0.0.1, 203.0.113.9:1"}, client=None)
    assert _client_ip(request) == "203.0.113.9"
    assert _client_ip(SimpleNamespace(headers={"x-forwarded-for": " "}, client=None)) is None  # type: ignore[arg-type]
    assert _client_ip(SimpleNamespace(headers={}, client=SimpleNamespace(host="192.0.2.1"))) == "192.0.2.1"  # type: ignore[arg-type]
    assert _client_ip(SimpleNamespace(headers={}, client=None)) is None  # type: ignore[arg-type]


# --- 413 payload_too_large ------------------------------------------------------------------------


def test_body_limit_middleware_edge_cases() -> None:
    async def run(app: Any, messages: list[dict[str, Any]], scope_type: str = "http") -> list[dict[str, Any]]:
        sent: list[dict[str, Any]] = []
        queue = iter(messages)

        async def receive() -> dict[str, Any]:
            return next(queue)

        async def send(message: dict[str, Any]) -> None:
            sent.append(message)

        await BodyLimitMiddleware(app, max_bytes=3)({"type": scope_type, "headers": []}, receive, send)
        return sent

    async def started_then_reads(scope: Any, receive: Any, send: Any) -> None:
        await send({"type": "http.response.start", "status": 200, "headers": []})
        await receive()

    with pytest.raises(PayloadTooLargeError):
        asyncio.run(run(started_then_reads, [{"type": "http.request", "body": b"12345", "more_body": False}]))

    async def reads_then_answers(scope: Any, receive: Any, send: Any) -> None:
        await receive()
        await receive()
        await send({"type": "http.response.start", "status": 204, "headers": []})
        await send({"type": "http.response.body", "body": b""})

    ok = asyncio.run(run(reads_then_answers, [{"type": "http.request", "body": b"12", "more_body": True}, {"type": "http.disconnect"}]))
    assert ok[0]["status"] == 204
    too_big = asyncio.run(run(reads_then_answers, [{"type": "http.request", "body": b"1234", "more_body": False}]))
    assert too_big[0]["status"] == 413 and json.loads(too_big[1]["body"])["error"]["code"] == "payload_too_large"


def test_wrapped_payload_error_maps_to_413() -> None:
    wrapped = StarletteHTTPException(status_code=400, detail="There was an error parsing the body")
    wrapped.__cause__ = PayloadTooLargeError(5)
    response = asyncio.run(http_error_handler(None, wrapped))  # type: ignore[arg-type]
    error = json.loads(bytes(response.body))["error"]
    assert response.status_code == 413 and error["code"] == "payload_too_large" and error["details"] == {"max_bytes": 5}


# --- runtime guard ------------------------------------------------------------------------------


def test_container_refuses_dev_settings_in_azure_environments() -> None:
    with pytest.raises(RuntimeError, match="unsafe configuration for APP_ENV=prod"):
        build_container(make_settings(app_env="prod", auth_mode="entra"))


# --- Stripe idempotency -------------------------------------------------------------------------


def test_concurrent_stripe_delivery_gets_409(api: Api, monkeypatch: pytest.MonkeyPatch) -> None:
    api.create_club()
    with api.container.session() as session:
        session.add(StripeEvent(id="evt_race", type="customer.created"))
    # Simulate the race: the duplicate does not see the row yet and loses the primary-key insert.
    monkeypatch.setattr(StripeEventRepository, "get", lambda self, event_id: None)
    payload = json.dumps({"id": "evt_race", "type": "customer.created", "data": {"object": {"id": "cus_1"}}}).encode()
    billing: Any = api.container.billing
    res = api.client.post("/api/v1/billing/webhook", content=payload, headers={"Stripe-Signature": billing.sign(payload)})
    assert res.status_code == 409 and res.json()["error"]["code"] == "conflict"


def test_webhook_signature_header_is_hmac_sha256_of_timestamp_and_body() -> None:
    expected = hmac.new(b"whsec_test", b"1700000000.{}", hashlib.sha256).hexdigest()
    assert signature_header("whsec_test", 1700000000, b"{}") == f"t=1700000000,v1={expected}"


# --- GDPR erase completeness --------------------------------------------------------------------


def test_erase_scrubs_corrections_candidates_webhook_payloads_and_audit(api: Api) -> None:
    course_id, tee_id, john, ana = setup_card_course(api)
    api.upgrade("pro")
    hook = api.client.post("/api/v1/webhooks", json={"url": "https://example.com/hook", "events": ["scan.approved"]}, headers=api.h())
    assert hook.status_code == 201, hook.text
    truth = truth_card([("John Smith", PARS, "36"), ("Ana Lopez", ["5"] * 9, "45")])
    scan_id = api.scan(truth=truth, course_id=course_id, tee_id=tee_id).json()["id"]
    detail = api.client.get(f"/api/v1/scans/{scan_id}", headers=api.h()).json()
    name_cell = next(c for c in detail["cells"] if c["kind"] == "name" and c["player_position"] == 1)
    edited = api.client.patch(
        f"/api/v1/scans/{scan_id}/cells", json={"edits": [{"cell_id": name_cell["id"], "value": "John W Smith"}]}, headers=api.h()
    )
    assert edited.status_code == 200, edited.text
    for position, golfer_id in ((1, john), (2, ana)):
        linked = api.client.patch(f"/api/v1/scans/{scan_id}/players/{position}", json={"golfer_id": golfer_id}, headers=api.h())
        assert linked.status_code == 200, linked.text
    with api.container.session() as session:
        other = session.scalars(sa.select(ScanPlayer).where(ScanPlayer.scan_id == uuid.UUID(scan_id), ScanPlayer.position == 2)).one()
        other.golfer_candidates = [
            {"golfer_id": john, "display_name": "John Smith", "score": 0.6},
            {"golfer_id": ana, "display_name": "Ana López", "score": 0.95},
        ]
    approved = api.client.post(f"/api/v1/scans/{scan_id}/approve", json={}, headers=api.h())
    assert approved.status_code == 200, approved.text

    erased = api.client.post(f"/api/v1/golfers/{john}/erase", json={"confirm": "ERASE"}, headers=api.h()).json()
    assert erased["handicap_index"] is None and erased["display_name"] == ERASED_NAME

    with api.container.session() as session:
        corrections = session.scalars(sa.select(Correction).where(Correction.cell_id == uuid.UUID(name_cell["id"]))).all()
        assert corrections and all(c.new_value == c.previous_value == c.original_value == "" for c in corrections)
        assert all(c.ocr_value is None and c.vision_value is None for c in corrections)
        other = session.scalars(sa.select(ScanPlayer).where(ScanPlayer.scan_id == uuid.UUID(scan_id), ScanPlayer.position == 2)).one()
        assert [c["golfer_id"] for c in other.golfer_candidates] == [ana]
        payloads = [d.payload for d in session.scalars(sa.select(WebhookDelivery))]
        rounds = [r for p in payloads for r in p["data"].get("rounds", [])]
        assert {r["golfer_display_name"] for r in rounds if r["golfer_id"] == john} == {ERASED_NAME}
        assert {r["golfer_display_name"] for r in rounds if r["golfer_id"] == ana} == {"Ana López"}
        golfer_audit = session.scalars(
            sa.select(AuditLog).where(AuditLog.entity_type == "golfer", AuditLog.entity_id == uuid.UUID(john))
        ).all()
        assert {e.action for e in golfer_audit} >= {"golfer.created", "golfer.erased"}
        assert all(e.data in ({"redacted": True}, {}) for e in golfer_audit)
        assert "John" not in json.dumps([e.data for e in golfer_audit])


# --- tenant isolation ---------------------------------------------------------------------------


def test_cross_tenant_ids_are_404_everywhere(api: Api) -> None:
    course_id, tee_id, john, _ana = setup_card_course(api)
    api.upgrade("pro")
    hook = api.client.post("/api/v1/webhooks", json={"url": "https://example.com/hook", "events": ["ping"]}, headers=api.h()).json()
    comp = api.client.post(
        "/api/v1/competitions",
        json={"name": "Medal", "played_on": "2026-05-10", "course_id": course_id, "tee_ids": [tee_id], "format": "stroke"},
        headers=api.h(),
    )
    assert comp.status_code == 201, comp.text
    comp_id = comp.json()["id"]
    rival = Api(api.client, api.container)
    rival.create_club("rival@club.test", "Rival")
    rival.upgrade("pro")
    h = rival.h("rival@club.test")
    for method, path, body in [
        ("get", f"/api/v1/golfers/{john}", None),
        ("patch", f"/api/v1/golfers/{john}", {"active": False}),
        ("post", f"/api/v1/golfers/{john}/erase", {"confirm": "ERASE"}),
        ("get", f"/api/v1/golfers/{john}/export", None),
        ("patch", f"/api/v1/courses/{course_id}", {"name": "Stolen"}),
        ("patch", f"/api/v1/courses/{course_id}/tees/{tee_id}", {"name": "Stolen"}),
        ("get", f"/api/v1/competitions/{comp_id}", None),
        ("get", f"/api/v1/competitions/{comp_id}/leaderboard", None),
        ("delete", f"/api/v1/competitions/{comp_id}", None),
        ("patch", f"/api/v1/webhooks/{hook['endpoint']['id']}", {"active": False}),
        ("post", f"/api/v1/webhooks/{hook['endpoint']['id']}/rotate-secret", None),
    ]:
        kwargs: dict[str, Any] = {"headers": h}
        if body is not None:
            kwargs["json"] = body
        res = getattr(api.client, method)(path, **kwargs)
        assert res.status_code == 404, (method, path, res.text)
    # Ids from another club in request bodies are rejected as well.
    own_course, _own_tee = rival.course(9, email="rival@club.test")
    foreign_tee = api.client.post(
        "/api/v1/competitions",
        json={"name": "X", "played_on": "2026-05-10", "course_id": own_course, "tee_ids": [tee_id], "format": "stroke"},
        headers=h,
    )
    assert foreign_tee.status_code == 404
    foreign_course = api.client.post("/api/v1/uploads", json={**UPLOAD, "purpose": "template_reference", "course_id": course_id}, headers=h)
    assert foreign_course.status_code == 404
    # The owner still sees everything unchanged.
    assert api.client.get(f"/api/v1/golfers/{john}", headers=api.h()).json()["active"] is True
    assert api.client.get(f"/api/v1/courses/{course_id}", headers=api.h()).json()["name"] == "Championship"


# --- usage metering -----------------------------------------------------------------------------


def test_overage_classification_and_monthly_cap(api: Api) -> None:
    api.create_club()
    api.upgrade("starter")  # 250 included, cap = 3 x 250
    club_id = uuid.UUID(api.club_id)
    with api.container.session() as session:
        usage = UsageService(session, api.container, Actor.system(club_id))
        plan = usage.plan()
        period = usage.current_period(plan)
        assert period == "2026-05"
        session.add(UsageEvent(club_id=club_id, kind=UsageEventKind.SCAN, quantity=249, period=period, plan_code=plan.code))
        session.flush()
        decision, plan, _sub, used = usage.check()
        assert used == 249 and decision.allowed and not decision.is_overage
        usage.record_scan(None, decision, plan)  # type: ignore[arg-type]
        decision, plan, _sub, used = usage.check()
        assert used == 250 and decision.is_overage
        usage.record_scan(None, decision, plan)  # type: ignore[arg-type]
        summary = usage.summary()
        assert (summary.used_cards, summary.overage_cards, summary.remaining_included, summary.cap_cards) == (251, 1, 0, 750)
        session.get(Club, club_id).monthly_card_cap = 251  # type: ignore[union-attr]
        session.flush()
        with pytest.raises(AppError) as blocked:
            usage.check()
        assert blocked.value.code == "monthly_cap_reached"
        assert blocked.value.details == {
            "plan_code": "starter",
            "included_cards": 250,
            "used_cards": 251,
            "upgrade_url": f"https://app.test/c/{club_id}/billing",
        }
        history = usage.history(12)
        assert history[0]["period"] == "2026-05" and history[0]["used_cards"] == 2 and history[0]["overage_cards"] == 1


# --- competitions -------------------------------------------------------------------------------


def test_division_ids_are_reused_only_within_the_competition(api: Api) -> None:
    course_id, tee_id, _john, _ana = setup_card_course(api)
    base = {"played_on": "2026-05-10", "course_id": course_id, "tee_ids": [tee_id], "format": "stableford"}
    division = {"name": "Div 1", "min_handicap_index": -10.0, "max_handicap_index": 54.0}
    first = api.client.post("/api/v1/competitions", json={**base, "name": "A", "divisions": [division]}, headers=api.h()).json()
    own_id = first["divisions"][0]["id"]
    kept = api.client.patch(
        f"/api/v1/competitions/{first['id']}", json={"divisions": [{**division, "id": own_id, "name": "Renamed"}]}, headers=api.h()
    ).json()
    assert kept["divisions"][0]["id"] == own_id and kept["divisions"][0]["name"] == "Renamed"
    # Another competition's division id (or a duplicate) gets a fresh id instead of a primary-key clash (500).
    second = api.client.post(
        "/api/v1/competitions",
        json={**base, "name": "B", "divisions": [{**division, "id": own_id}, {**division, "id": own_id, "name": "Div 2"}]},
        headers=api.h(),
    )
    assert second.status_code == 201, second.text
    ids = [d["id"] for d in second.json()["divisions"]]
    assert own_id not in ids and len(set(ids)) == 2

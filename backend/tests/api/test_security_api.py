"""API-level security hardening (ADR-0025, docs/SECURITY.md): deny-by-default routes, headers, CORS, audit of
authorisation failures, auth-failure throttling, webhook secrets at rest, atomic usage reservation, image validation
and platform-admin sources. Requires FastAPI/SQLAlchemy (CI)."""

from __future__ import annotations

import io
import json
import uuid
from typing import Any

import pytest
import sqlalchemy as sa
from fastapi import APIRouter, FastAPI
from fastapi.routing import APIRoute
from PIL import Image

from app.api.deps import CurrentUserDep, PlatformDep
from app.api.route_security import (
    PUBLIC_ROUTES,
    assert_routes_protected,
    is_authenticated,
    normalized_path,
    route_violations,
)
from app.core.container import build_container
from app.core.errors import AppError
from app.core.secret_box import is_sealed
from app.core.webhook_signing import verify_signature
from app.db.models import AuditLog, Scan, UploadIntent, UsageEvent, UsageMonth, WebhookDelivery, WebhookEndpoint
from app.domain.enums import ScanStatus, UsageEventKind
from app.main import create_app
from app.services.base import Actor
from app.services.usage_service import UsageService
from tests.conftest import ADMIN, OWNER, Api, hdr, make_settings

GPS_IFD = 0x8825


# --- deny by default ------------------------------------------------------------------------------------


def test_every_route_requires_authentication_except_the_public_allow_list(client) -> None:  # type: ignore[no-untyped-def]
    """Generic over app.routes: new routers are covered automatically."""
    assert route_violations(client.app) == []
    public = set()
    for route in client.app.routes:
        if not isinstance(route, APIRoute):
            continue
        for method in route.methods - {"HEAD", "OPTIONS"}:
            if not is_authenticated(route):
                public.add((method, normalized_path(route.path)))
    assert public <= PUBLIC_ROUTES
    assert ("GET", "/api/v1/health") in public and ("POST", "/api/v1/billing/webhook") in public


def test_unprotected_or_mis_scoped_routes_fail_at_startup() -> None:
    app = FastAPI()
    router = APIRouter()

    @router.get("/api/v1/leaky")
    def leaky() -> dict[str, str]:
        return {}

    @router.get("/api/v1/admin/stats")
    def stats(current: CurrentUserDep) -> dict[str, str]:
        return {}

    @router.post("/api/v1/admin/ok")
    def ok(admin: PlatformDep) -> dict[str, str]:
        return {}

    app.include_router(router)
    problems = route_violations(app)
    assert problems == [
        "GET /api/v1/leaky: no authentication dependency (use CurrentUserDep/StaffDep/...)",
        "GET /api/v1/admin/stats: platform route without PlatformDep",
    ]
    with pytest.raises(RuntimeError, match="route security policy violated"):
        assert_routes_protected(app)
    assert route_violations(app, frozenset({("GET", "/api/v1/admin/stats"), ("GET", "/api/v1/leaky")})) == [
        "GET /api/v1/admin/stats: platform routes cannot be public"
    ]


# --- headers, CORS, errors -------------------------------------------------------------------------------


def test_security_headers_on_every_response(api: Api) -> None:
    api.create_club()
    for res in (
        api.client.get("/api/v1/health"),
        api.client.get("/api/v1/club", headers=api.h()),
        api.client.get("/api/v1/nope"),
        api.client.get("/api/v1/club"),
    ):
        h = res.headers
        assert h["strict-transport-security"].startswith("max-age=63072000")
        assert h["x-content-type-options"] == "nosniff" and h["x-frame-options"] == "DENY"
        assert "frame-ancestors 'none'" in h["content-security-policy"] and h["referrer-policy"] == "no-referrer"
        assert "camera=()" in h["permissions-policy"] and h["cache-control"] == "no-store"
        assert "server" not in h and h["x-request-id"]
    docs = api.client.get("/api/v1/docs")
    assert docs.headers["content-security-policy"] == "frame-ancestors 'none'" and "cache-control" not in docs.headers


def test_cors_is_an_explicit_allow_list(client) -> None:  # type: ignore[no-untyped-def]
    pre = {"Access-Control-Request-Method": "GET", "Access-Control-Request-Headers": "authorization,x-club-id"}
    ok = client.options("/api/v1/me", headers={"Origin": "http://localhost:5173", **pre})
    assert ok.headers["access-control-allow-origin"] == "http://localhost:5173"
    assert "access-control-allow-credentials" not in ok.headers
    evil = client.options("/api/v1/me", headers={"Origin": "https://evil.example", **pre})
    assert "access-control-allow-origin" not in evil.headers
    with pytest.raises(ValueError, match="never"):
        make_settings(cors_allowed_origins="*")


def test_dev_headers_are_not_offered_outside_dev_mode() -> None:
    container = build_container(make_settings(auth_mode="entra", auth_issuer="https://i", auth_audience="a", auth_jwks_url="https://j"))
    app = create_app(container=container)
    from fastapi.testclient import TestClient

    with TestClient(app) as test_client:
        res = test_client.options(
            "/api/v1/me",
            headers={"Origin": "http://localhost:5173", "Access-Control-Request-Method": "GET", "Access-Control-Request-Headers": "x-dev-user"},
        )
        assert res.status_code == 400
        assert test_client.get("/api/v1/me", headers={"X-Dev-User": "a@b.c"}).json()["error"]["code"] == "unauthenticated"
    container.engine.dispose()


def test_unhandled_errors_do_not_leak_details(client, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    from app.api.routers import health

    def boom() -> None:
        raise RuntimeError("password=hunter2 at /srv/app.py")

    monkeypatch.setattr(health, "PLANS", type("Broken", (), {"values": staticmethod(boom)})())
    from fastapi.testclient import TestClient

    with TestClient(client.app, raise_server_exceptions=False) as safe:
        res = safe.get("/api/v1/meta/plans")
    assert res.status_code == 500 and res.json()["error"] == {
        "code": "internal_error",
        "message": "Internal server error",
        "details": {},
        "request_id": res.headers["x-request-id"],
    }
    assert "hunter2" not in res.text
    assert res.headers["cache-control"] == "no-store"
    assert res.headers["x-content-type-options"] == "nosniff"


# --- authorisation failures ----------------------------------------------------------------------------------


def test_authorisation_failures_are_audited(api: Api) -> None:
    club_id = api.create_club()
    api.add_member(ADMIN, "admin")
    assert api.client.get("/api/v1/club", headers=hdr("outsider@x.test", club_id)).status_code == 403
    assert api.client.patch("/api/v1/club", json={"name": "x"}, headers=hdr("staffer@x.test", club_id)).status_code == 403
    assert api.client.get("/api/v1/admin/clubs", headers=hdr(OWNER)).status_code == 403
    with api.container.session() as session:
        entries = list(session.scalars(sa.select(AuditLog).where(AuditLog.action == "security.access_denied")))
    codes = sorted(e.data["code"] for e in entries)
    assert codes == ["club_access_denied", "club_access_denied", "platform_admin_required"]
    outsider = next(e for e in entries if e.club_id is not None)
    assert str(outsider.club_id) == club_id and outsider.data["path"] == "/api/v1/club" and outsider.user_id is None
    assert outsider.data["user_id"]  # first-time user rolled back with the request: id kept as data
    # Bounded per user: a client hammering a forbidden route cannot flood the audit log.
    for _ in range(30):
        api.client.get("/api/v1/club", headers=hdr("outsider@x.test", club_id))
    with api.container.session() as session:
        denied = session.scalars(sa.select(AuditLog).where(AuditLog.action == "security.access_denied")).all()
        assert len(denied) <= 23


def test_forbidden_role_is_audited_for_members(api: Api) -> None:
    api.create_club()
    api.add_member("staff@demo.test", "staff")
    res = api.client.patch("/api/v1/club", json={"name": "x"}, headers=api.h("staff@demo.test"))
    assert res.json()["error"] == {**res.json()["error"], "code": "forbidden_role", "message": "Requires role admin"}
    log = api.client.get("/api/v1/audit-log", headers=api.h()).json()["items"]
    denied = [e for e in log if e["action"] == "security.access_denied"]
    assert denied and denied[0]["data"]["required"] == "admin" and denied[0]["data"]["role"] == "staff"


def test_audit_log_is_append_only(api: Api) -> None:
    api.create_club()
    with api.container.session() as session:
        entry = session.scalars(sa.select(AuditLog)).first()
        assert entry is not None
        entry.action = "tampered"
        with pytest.raises(Exception, match="append-only"):
            session.flush()
        session.rollback()
        session.delete(session.scalars(sa.select(AuditLog)).first())
        with pytest.raises(Exception, match="append-only"):
            session.flush()
        session.rollback()


def test_failed_authentication_is_throttled_per_ip(client) -> None:  # type: ignore[no-untyped-def]
    ip = {"X-Forwarded-For": "203.0.113.50"}
    for _ in range(20):
        assert client.get("/api/v1/me", headers=ip).status_code == 401
    blocked = client.get("/api/v1/me", headers=ip)
    assert blocked.status_code == 429 and blocked.json()["error"]["details"]["policy"] == "auth_fail_ip"
    # Valid credentials from the same address still work (only failures consume this bucket) ...
    assert client.get("/api/v1/me", headers={**ip, "X-Dev-User": "ok@x.test"}).status_code == 200
    # ... and other addresses are unaffected.
    assert client.get("/api/v1/me", headers={"X-Forwarded-For": "203.0.113.51"}).status_code == 401


def test_platform_admin_comes_from_server_side_sources_only(api: Api) -> None:
    api.container.settings.platform_admin_subjects = "dev:boss@cardsnap.test"
    assert api.client.get("/api/v1/admin/clubs", headers=hdr("boss@cardsnap.test")).status_code == 200
    assert api.client.get("/api/v1/admin/clubs", headers=hdr("nobody@cardsnap.test")).status_code == 403


# --- webhooks -------------------------------------------------------------------------------------------------


def test_webhook_secrets_are_sealed_at_rest_and_shown_once(api: Api) -> None:
    api.create_club()
    api.upgrade("pro")
    created = api.client.post("/api/v1/webhooks", json={"url": "https://hooks.example.com/x", "events": ["scan.approved"]}, headers=api.h()).json()
    secret, endpoint_id = created["secret"], created["endpoint"]["id"]
    with api.container.session() as session:
        stored = session.get(WebhookEndpoint, uuid.UUID(endpoint_id))
        assert stored is not None and is_sealed(stored.secret) and secret not in stored.secret
    assert "secret" not in api.client.get("/api/v1/webhooks", headers=api.h()).json()["items"][0]
    api.client.post(f"/api/v1/webhooks/{endpoint_id}/test", headers=api.h())
    _url, body, headers = api.container.webhook_sender.calls[-1]  # type: ignore[attr-defined]
    now = int(api.container.clock.now().timestamp())
    assert headers["X-CardSnap-Timestamp"] == str(now)
    assert verify_signature(secret, headers["X-CardSnap-Signature"], body, now)
    # Legacy plaintext rows (before ADR-0025) keep working until rotated.
    with api.container.session() as session:
        session.get(WebhookEndpoint, uuid.UUID(endpoint_id)).secret = secret  # type: ignore[union-attr]
    api.client.post(f"/api/v1/webhooks/{endpoint_id}/test", headers=api.h())
    _, body, headers = api.container.webhook_sender.calls[-1]  # type: ignore[attr-defined]
    assert verify_signature(secret, headers["X-CardSnap-Signature"], body, now)
    # A secret sealed with a key that is no longer configured fails the delivery, it is never sent unsigned.
    with api.container.session() as session:
        session.get(WebhookEndpoint, uuid.UUID(endpoint_id)).secret = "e1.old." + "A" * 70  # type: ignore[union-attr]
    before = len(api.container.webhook_sender.calls)  # type: ignore[attr-defined]
    rejected = api.client.post(f"/api/v1/webhooks/{endpoint_id}/test", headers=api.h())
    assert rejected.status_code == 202
    delivery_id = rejected.json()["delivery_id"]
    assert len(api.container.webhook_sender.calls) == before  # type: ignore[attr-defined]
    deliveries = api.client.get(f"/api/v1/webhooks/{endpoint_id}/deliveries", headers=api.h()).json()["items"]
    assert delivery_id in {item["id"] for item in deliveries}
    with api.container.session() as session:
        # FixedClock gives all deliveries the same timestamp; UUID tie-breaking is not request order.
        delivery = session.get(WebhookDelivery, uuid.UUID(delivery_id))
        assert delivery is not None and delivery.last_error is not None
        assert delivery.last_error.startswith("signing secret unavailable")


def test_webhook_urls_cannot_target_internal_services(api: Api) -> None:
    api.create_club()
    api.upgrade("pro")
    for url in ("https://localhost/x", "http://hooks.example.com/x", "https://hooks.example.com:8080/x"):
        res = api.client.post("/api/v1/webhooks", json={"url": url, "events": ["scan.approved"]}, headers=api.h())
        assert res.json()["error"]["code"] in ("webhook_url_invalid", "validation_error"), url


# --- billing ----------------------------------------------------------------------------------------------------


def test_stripe_webhook_rejects_oversized_and_unsigned_payloads(client) -> None:  # type: ignore[no-untyped-def]
    big = client.post("/api/v1/billing/webhook", content=b"x" * (600 * 1024), headers={"Stripe-Signature": "t=1,v1=x"})
    assert big.status_code == 413
    unsigned = client.post("/api/v1/billing/webhook", content=b"{}", headers={"Stripe-Signature": "t=1,v1=bad"})
    assert unsigned.status_code == 400 and unsigned.json()["error"]["code"] == "stripe_signature_invalid"


def test_exports_are_rate_limited_and_named_safely(api: Api) -> None:
    api.create_club()
    res = api.client.get("/api/v1/exports/rounds.csv", headers=api.h())
    assert res.headers["content-disposition"] == "attachment; filename=\"rounds.csv\"; filename*=UTF-8''rounds.csv"
    codes = [api.client.get("/api/v1/exports/rounds.csv", headers=api.h()).status_code for _ in range(12)]
    assert 429 in codes


# --- usage reservation --------------------------------------------------------------------------------------------


def _usage(api: Api) -> tuple[Any, UsageService, uuid.UUID]:
    club_id = uuid.UUID(api.club_id)
    session = api.container.session_factory()
    return session, UsageService(session, api.container, Actor.system(club_id)), club_id


def test_usage_reservation_is_decided_under_the_lock(api: Api) -> None:
    """A stale optimistic decision (taken before a concurrent scan committed) can never overrun the cap."""
    api.create_club()  # trial: 10 cards
    session, usage, club_id = _usage(api)
    try:
        stale, plan, _sub, used = usage.check()
        assert stale.allowed and used == 0
        # Meanwhile, other requests used up the trial (committed usage events).
        session.add(UsageEvent(club_id=club_id, kind=UsageEventKind.SCAN, quantity=10, period="trial", plan_code=plan.code))
        session.flush()
        with pytest.raises(AppError) as refused:
            usage.record_scan(uuid.uuid4(), stale, plan)
        assert refused.value.code == "trial_limit_reached"
    finally:
        session.rollback()
        session.close()
    with api.container.session() as check:
        assert all(m.used_cards == 0 for m in check.scalars(sa.select(UsageMonth)))


def test_usage_reservation_uses_relative_updates(api: Api) -> None:
    api.create_club()
    api.upgrade("starter")
    upload = api.upload()
    session, usage, club_id = _usage(api)
    try:
        intent = session.get(UploadIntent, uuid.UUID(upload["upload_id"]))
        assert intent is not None
        scan = Scan(
            club_id=club_id,
            upload_id=intent.id,
            status=ScanStatus.UPLOADED,
            blob_path=intent.blob_path,
            content_type=intent.content_type,
            uploaded_by_user_id=intent.created_by_user_id,
        )
        session.add(scan)
        session.flush()
        stale, plan, _sub, _used = usage.check()
        assert not stale.is_overage
        period = usage.current_period(plan)
        session.add(UsageEvent(club_id=club_id, kind=UsageEventKind.SCAN, quantity=250, period=period, plan_code=plan.code))
        session.flush()
        event = usage.record_scan(scan.id, stale, plan)
        assert event.is_overage is True  # binding decision taken under the lock, not the stale one
        month = session.scalars(sa.select(UsageMonth).where(UsageMonth.period == period)).one()
        assert (month.used_cards, month.overage_cards) == (1, 1)
    finally:
        session.rollback()
        session.close()


# --- uploads ---------------------------------------------------------------------------------------------------------


def _photo_with_gps() -> bytes:
    exif = Image.Exif()
    exif[GPS_IFD] = {1: "N", 2: (40.0, 26.0, 46.0)}
    out = io.BytesIO()
    Image.new("RGB", (400, 250), (240, 240, 240)).save(out, "JPEG", exif=exif.tobytes())
    return out.getvalue()


@pytest.fixture
def strict_api(api: Api) -> Api:
    api.container.settings.upload_image_validation = "strict"
    return api


def test_scan_images_are_validated_and_stripped(strict_api: Api) -> None:
    api = strict_api
    api.create_club()
    up = api.upload("scan", data=_photo_with_gps())
    res = api.client.post("/api/v1/scans", json={"upload_id": up["upload_id"]}, headers=api.h())
    assert res.status_code == 201, res.text
    stored = api.container.blobs.get_bytes(up["blob_path"])
    with Image.open(io.BytesIO(stored)) as image:
        assert not image.getexif()
    junk = api.upload("scan", data=b"<html><script>alert(1)</script></html>")
    scan = api.client.post("/api/v1/scans", json={"upload_id": junk["upload_id"]}, headers=api.h()).json()
    detail = api.client.get(f"/api/v1/scans/{scan['id']}", headers=api.h()).json()
    assert detail["status"] == "rejected" and detail["rejected_reason"] == "quality_no_card"


def test_template_references_are_validated(strict_api: Api) -> None:
    api = strict_api
    api.create_club()
    course_id, _tee = api.course()
    up = api.upload("template_reference", course_id, data=b"GIF89a" + b"\x00" * 100)
    res = api.client.post(f"/api/v1/courses/{course_id}/templates", json={"upload_id": up["upload_id"]}, headers=api.h())
    error = res.json()["error"]
    assert res.status_code == 422 and error["code"] == "template_reference_invalid"
    assert error["details"] == {"reason": "unsupported_format"}


def test_upload_tickets_are_short_lived_and_typed(api: Api) -> None:
    api.create_club()
    bad = api.client.post("/api/v1/uploads", json={"purpose": "scan", "content_type": "text/html", "size_bytes": 10}, headers=api.h())
    assert bad.status_code == 422
    extra = api.client.post(
        "/api/v1/uploads", json={"purpose": "scan", "content_type": "image/jpeg", "size_bytes": 10, "admin": True}, headers=api.h()
    )
    assert extra.status_code == 422  # extra=forbid
    ticket = api.upload("scan")
    assert json.dumps(ticket)  # serialisable
    assert api.container.upload_ttl.total_seconds() == 600

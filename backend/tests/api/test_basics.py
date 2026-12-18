"""Health, meta, auth, error envelope, clubs, tenancy and roles."""

from __future__ import annotations

from fastapi.testclient import TestClient

from tests.conftest import ADMIN, OWNER, STAFF, Api, hdr


def test_health_and_meta(client: TestClient) -> None:
    res = client.get("/api/v1/health", headers={"X-Request-Id": "req-123"})
    assert res.status_code == 200 and res.json()["status"] == "ok"
    assert res.headers["x-request-id"] == "req-123"
    ready = client.get("/api/v1/health/ready")
    assert ready.status_code == 200 and ready.json()["checks"] == {"database": "ok", "storage": "ok"}
    plans = client.get("/api/v1/meta/plans").json()["items"]
    assert [p["code"] for p in plans] == ["trial", "starter", "club", "pro", "premier"]
    assert plans[0]["included_cards"] == 10 and plans[0]["trial_months"] == 1 and plans[0]["prices"] == {}


def test_ready_reports_failures(client: TestClient, container, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    class BrokenBlobs:
        def exists(self, path: str) -> tuple[bool, int]:
            raise OSError("storage down")

    class BrokenEngine:
        def connect(self) -> None:
            raise OSError("database down")

    monkeypatch.setattr(container, "blobs", BrokenBlobs())
    monkeypatch.setattr(container, "engine", BrokenEngine())
    res = client.get("/api/v1/health/ready")
    assert res.status_code == 503 and res.json() == {"status": "fail", "checks": {"database": "fail", "storage": "fail"}}


def test_auth_required_and_error_envelope(client: TestClient) -> None:
    res = client.get("/api/v1/me")
    body = res.json()
    assert res.status_code == 401 and body["error"]["code"] == "unauthenticated"
    assert body["error"]["request_id"] == res.headers["x-request-id"]
    missing = client.get("/api/v1/nope", headers=hdr())
    assert missing.status_code == 404 and missing.json()["error"]["code"] == "not_found"
    method = client.put("/api/v1/health")
    assert method.status_code == 405 and method.json()["error"]["code"] == "bad_request"


def test_validation_error_shape(client: TestClient) -> None:
    res = client.post("/api/v1/clubs", json={"name": "X", "country": "ES", "timezone": "Mars/Base", "bogus": 1}, headers=hdr())
    assert res.status_code == 422
    errors = res.json()["error"]["details"]["errors"]
    assert {"loc": ["body", "bogus"], "type": "extra_forbidden"} in errors
    assert any(e["loc"] == ["body", "timezone"] for e in errors)


def test_body_limit(client: TestClient) -> None:
    res = client.post("/api/v1/clubs", content=b"x", headers={**hdr(), "content-length": str(11 * 1024 * 1024)})
    assert res.status_code == 413 and res.json()["error"]["code"] == "payload_too_large"
    assert res.json()["error"]["details"] == {"max_bytes": 10 * 1024 * 1024}

    def chunks():  # type: ignore[no-untyped-def]
        # No Content-Length (chunked): the limit is enforced while the body streams in.
        for _ in range(11):
            yield b"x" * (1024 * 1024)

    streamed = client.post("/api/v1/clubs", content=chunks(), headers={**hdr(), "content-type": "application/json"})
    assert streamed.status_code == 413 and streamed.json()["error"]["code"] == "payload_too_large"


def test_me_and_clubs(api: Api) -> None:
    club_id = api.create_club()
    me = api.client.get("/api/v1/me", headers=hdr()).json()
    assert me["email"] == OWNER and me["memberships"] == [{"club_id": club_id, "club_name": "Demo Golf Club", "role": "owner"}]
    patched = api.client.patch("/api/v1/me", json={"display_name": "Owner", "locale": "fr"}, headers=hdr()).json()
    assert patched["display_name"] == "Owner" and patched["locale"] == "fr"
    cleared = api.client.patch("/api/v1/me", json={"locale": None}, headers=hdr()).json()
    assert cleared["locale"] is None
    clubs = api.client.get("/api/v1/clubs", headers=hdr()).json()["items"]
    assert clubs == [{"id": club_id, "name": "Demo Golf Club", "role": "owner", "plan_code": "trial", "subscription_status": "trialing"}]
    second = api.create_club(name="Demo Golf Club")
    assert api.client.get("/api/v1/club", headers=hdr(OWNER, second)).json()["slug"] == "demo-golf-club-2"


def test_club_settings_and_roles(api: Api) -> None:
    club_id = api.create_club()
    club = api.client.get("/api/v1/club", headers=api.h()).json()
    assert club["settings"]["currency"] is None and club["settings"]["retention_days"] == 90
    patch = {"name": "Real Club", "country": "gb", "settings": {"retention_days": 30, "monthly_card_cap": 100, "auto_approve_enabled": True}}
    updated = api.client.patch("/api/v1/club", json=patch, headers=api.h()).json()
    assert updated["name"] == "Real Club" and updated["country"] == "GB" and updated["settings"]["monthly_card_cap"] == 100
    cleared = api.client.patch("/api/v1/club", json={"settings": {"monthly_card_cap": None}}, headers=api.h()).json()
    assert cleared["settings"]["monthly_card_cap"] is None
    bad = api.client.patch("/api/v1/club", json={"settings": {"retention_days": 31}}, headers=api.h())
    assert bad.status_code == 422
    bad_tz = api.client.patch("/api/v1/club", json={"timezone": "Nowhere/City"}, headers=api.h())
    assert bad_tz.status_code == 422
    api.add_member(STAFF, "staff")
    assert api.client.patch("/api/v1/club", json={"name": "x"}, headers=api.h(STAFF)).json()["error"]["code"] == "forbidden_role"
    assert api.client.get("/api/v1/club", headers=api.h(STAFF)).status_code == 200
    assert api.client.get("/api/v1/club", headers=hdr(OWNER)).json()["error"]["code"] == "club_header_required"
    assert api.client.get("/api/v1/club", headers=hdr(OWNER, "not-a-uuid")).json()["error"]["code"] == "bad_request"
    unknown = hdr(OWNER, "00000000-0000-0000-0000-000000000000")
    assert api.client.get("/api/v1/club", headers=unknown).json()["error"]["code"] == "club_not_found"
    assert api.client.get("/api/v1/club", headers=hdr(ADMIN, club_id)).json()["error"]["code"] == "club_access_denied"


def test_platform_admin_access_is_audited_once(api: Api) -> None:
    club_id = api.create_club()
    for _ in range(2):
        res = api.client.get("/api/v1/club", headers=hdr("ops@cardsnap.test", club_id, platform=True))
        assert res.status_code == 200
    log = api.client.get("/api/v1/audit-log", headers=api.h(), params={"entity_type": "club"}).json()["items"]
    assert sum(1 for e in log if e["action"] == "platform_admin_access") == 1
    me = api.client.get("/api/v1/me", headers=hdr("ops@cardsnap.test", platform=True)).json()
    assert me["is_platform_admin"] is True


def test_dashboard(api: Api) -> None:
    api.create_club()
    data = api.client.get("/api/v1/dashboard", headers=api.h()).json()
    assert data["usage"]["period"] == "trial" and data["usage"]["included_cards"] == 10
    assert data["scan_counts"]["approved"] == 0 and data["recent_scans"] == [] and data["open_competitions"] == []

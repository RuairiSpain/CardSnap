"""Club feedback, prompt state and the platform inbox triage (API.md §16, ADR-0028)."""

from __future__ import annotations

import sqlalchemy as sa

from app.db.models import AuditLog
from tests.conftest import ADMIN, STAFF, Api, hdr

OPS = "ops@cardsnap.test"


def test_submit_list_and_privacy(api: Api) -> None:
    api.create_club()
    api.add_member(STAFF, "staff")
    body = {
        "rating": 4,
        "nps": 8,
        "category": "accuracy",
        "comment": "  Names on <b>wet</b> cards\r\n\r\n\r\n\r\nstruggle\x00 ",
        "route": "validation",
        "app_version": "1.2.0",
        "locale": "es",
    }
    created = api.client.post("/api/v1/feedback", json=body, headers=api.h(STAFF))
    assert created.status_code == 201, created.text
    item = created.json()
    assert item["comment"] == "Names on <b>wet</b> cards\n\nstruggle" and item["status"] == "new" and "admin_note" not in item
    assert item["route"] == "validation" and item["app_version"] == "1.2.0" and item["locale"] == "es"
    path = api.client.post("/api/v1/feedback", json={**body, "route": "/c/1/scans?q=x"}, headers=api.h(STAFF)).json()
    assert path["route"] is None
    owner_item = api.client.post("/api/v1/feedback", json={"rating": 2, "category": "bug"}, headers=api.h()).json()
    staff_view = api.client.get("/api/v1/feedback", headers=api.h(STAFF)).json()
    assert {i["id"] for i in staff_view["items"]} == {item["id"], path["id"]}
    assert staff_view["prompt"]["approved_scans"] == 0 and staff_view["prompt"]["last_submitted_at"] is not None
    owner_view = api.client.get("/api/v1/feedback", headers=api.h()).json()
    assert owner_item["id"] in {i["id"] for i in owner_view["items"]} and len(owner_view["items"]) == 3


def test_validation_and_rate_limit(api: Api) -> None:
    api.create_club()
    for bad in ({"rating": 0, "category": "bug"}, {"rating": 3, "nps": 11, "category": "bug"}, {"rating": 3, "category": "x"}):
        res = api.client.post("/api/v1/feedback", json=bad, headers=api.h())
        assert res.status_code == 422, bad
    too_long = api.client.post("/api/v1/feedback", json={"rating": 3, "category": "bug", "comment": "x" * 2001}, headers=api.h())
    assert too_long.status_code == 422
    codes = [api.client.post("/api/v1/feedback", json={"rating": 5, "category": "other"}, headers=api.h()).status_code for _ in range(40)]
    assert 429 in codes


def test_platform_inbox_filters_and_triage(api: Api) -> None:
    club_id = api.create_club()
    api.add_member(ADMIN, "admin")
    low = api.client.post("/api/v1/feedback", json={"rating": 1, "category": "billing", "comment": "Invoice?"}, headers=api.h()).json()
    api.client.post("/api/v1/feedback", json={"rating": 5, "category": "feature_request"}, headers=api.h(ADMIN))
    ops = hdr(OPS, platform=True)
    everything = api.client.get("/api/v1/admin/feedback", headers=ops).json()
    assert len(everything["items"]) == 2 and everything["items"][0]["club_name"] == "Demo Golf Club"
    assert everything["items"][0]["region"] == "europe" and everything["items"][0]["country"] == "ES"
    for params, expected in (
        ({"rating": 1}, 1),
        ({"category": "billing"}, 1),
        ({"region": "europe"}, 2),
        ({"region": "asia_pacific"}, 0),
        ({"country": "es"}, 2),
        ({"club_id": club_id}, 2),
        ({"status": "done"}, 0),
        ({"from": "2000-01-01", "to": "2000-01-02"}, 0),
        ({"limit": 1}, 1),
    ):
        assert len(api.client.get("/api/v1/admin/feedback", params=params, headers=ops).json()["items"]) == expected, params
    assert api.client.get("/api/v1/admin/feedback", params={"region": "mars"}, headers=ops).status_code == 422
    triaged = api.client.patch(
        f"/api/v1/admin/feedback/{low['id']}", json={"status": "planned", "admin_note": "Refund in May"}, headers=ops
    ).json()
    assert triaged["status"] == "planned" and triaged["admin_note"] == "Refund in May"
    back = api.client.patch(f"/api/v1/admin/feedback/{low['id']}", json={"status": "new"}, headers=ops)
    assert back.status_code == 422
    club_view = api.client.get("/api/v1/feedback", headers=api.h()).json()["items"]
    assert all("admin_note" not in i for i in club_view)
    missing = api.client.patch("/api/v1/admin/feedback/00000000-0000-0000-0000-000000000000", json={"status": "done"}, headers=ops)
    assert missing.status_code == 404
    with api.container.session() as session:
        actions = [a.action for a in session.scalars(sa.select(AuditLog).where(AuditLog.entity_type == "feedback"))]
    assert actions.count("feedback.created") == 2 and actions.count("feedback.triaged") == 1

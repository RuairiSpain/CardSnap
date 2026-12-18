"""Contract tests: real responses validate against the Pydantic response models (extra="forbid")."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel

from app.api.schemas.responses import (
    BillingOut,
    ClubOut,
    ClubSummaryOut,
    CompetitionOut,
    CourseOut,
    GolferOut,
    InviteCreatedOut,
    InviteOut,
    Items,
    MemberOut,
    MeOut,
    Page,
    PlanOut,
    RoundOut,
    ScanSummaryOut,
    TeeOut,
    WebhookCreatedOut,
    WebhookEndpointOut,
    doc,
)
from tests.api.test_scans import PARS, setup_card_course
from tests.conftest import Api, hdr, truth_card


def check(model: type[BaseModel], response: Any, status: int = 200) -> dict[str, Any]:
    assert response.status_code == status, response.text
    body: dict[str, Any] = response.json()
    model.model_validate(body)
    return body


def test_main_resources_match_response_models(api: Api) -> None:
    course_id, tee_id, john, _ana = setup_card_course(api)
    c = api.client
    check(Items[PlanOut], c.get("/api/v1/meta/plans"))
    check(MeOut, c.get("/api/v1/me", headers=hdr()))
    check(Items[ClubSummaryOut], c.get("/api/v1/clubs", headers=hdr()))
    check(ClubOut, c.get("/api/v1/club", headers=api.h()))
    check(ClubOut, c.patch("/api/v1/club", json={"settings": {"monthly_card_cap": 50}}, headers=api.h()))
    check(Items[MemberOut], c.get("/api/v1/members", headers=api.h()))
    check(InviteCreatedOut, c.post("/api/v1/invites", json={"email": "new@demo.test", "role": "staff"}, headers=api.h()), 201)
    check(Items[InviteOut], c.get("/api/v1/invites", headers=api.h()))
    check(Items[CourseOut], c.get("/api/v1/courses", headers=api.h()))
    check(CourseOut, c.get(f"/api/v1/courses/{course_id}", headers=api.h()))
    check(TeeOut, c.patch(f"/api/v1/courses/{course_id}/tees/{tee_id}", json={"name": "Yellow"}, headers=api.h()))
    scan = check(
        ScanSummaryOut, api.scan(truth=truth_card([("John Smith", PARS, "36")]), course_id=course_id, tee_id=tee_id), 201
    )
    check(Page[ScanSummaryOut], c.get("/api/v1/scans", headers=api.h()))
    approved = c.post(f"/api/v1/scans/{scan['id']}/approve", json={}, headers=api.h())
    assert approved.status_code == 200, approved.text
    for round_ in approved.json()["rounds"]:
        RoundOut.model_validate(round_)
    check(Page[RoundOut], c.get(f"/api/v1/golfers/{john}/rounds", headers=api.h()))
    check(Page[GolferOut], c.get("/api/v1/golfers", headers=api.h()))
    check(GolferOut, c.get(f"/api/v1/golfers/{john}", headers=api.h()))
    check(GolferOut, c.post("/api/v1/golfers", json={"display_name": "New Golfer", "handicap_index": 3.4}, headers=api.h()), 201)
    comp = {"name": "Medal", "played_on": "2026-05-10", "course_id": course_id, "tee_ids": [tee_id], "format": "stroke"}
    created = check(CompetitionOut, c.post("/api/v1/competitions", json=comp, headers=api.h()), 201)
    check(CompetitionOut, c.get(f"/api/v1/competitions/{created['id']}", headers=api.h()))
    check(Page[CompetitionOut], c.get("/api/v1/competitions", headers=api.h()))
    check(BillingOut, c.get("/api/v1/billing", headers=api.h()))
    api.upgrade("pro")
    check(BillingOut, c.get("/api/v1/billing", headers=api.h()))
    hook = check(
        WebhookCreatedOut, c.post("/api/v1/webhooks", json={"url": "https://example.com/h", "events": ["ping"]}, headers=api.h()), 201
    )
    check(Items[WebhookEndpointOut], c.get("/api/v1/webhooks", headers=api.h()))
    check(WebhookEndpointOut, c.patch(f"/api/v1/webhooks/{hook['endpoint']['id']}", json={"active": False}, headers=api.h()))


def test_routes_document_their_models(client: Any) -> None:
    spec = client.get("/api/v1/openapi.json").json()
    scans = spec["paths"]["/api/v1/scans"]
    assert "ScanSummaryOut" in str(scans["post"]["responses"]["201"]) and "ErrorOut" in str(scans["post"]["responses"]["4XX"])
    assert doc(ClubOut, 201)[201] == {"model": ClubOut}

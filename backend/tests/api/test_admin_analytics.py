"""Platform admin, accuracy analytics, evaluation dataset and audit log (API.md §10.8-§11)."""

from __future__ import annotations

import json

from tests.api.test_scans import setup_card_course
from tests.conftest import Api, hdr, truth_card

OPS = "ops@cardsnap.test"


def test_platform_admin_endpoints(api: Api) -> None:
    club_id = api.create_club()
    assert api.client.get("/api/v1/admin/clubs", headers=hdr()).json()["error"]["code"] == "platform_admin_required"
    ops = hdr(OPS, platform=True)
    clubs = api.client.get("/api/v1/admin/clubs", params={"q": "demo", "limit": 1}, headers=ops).json()
    assert clubs["items"][0]["id"] == club_id and clubs["items"][0]["members_count"] == 1 and clubs["next_cursor"] is None
    detail = api.client.get(f"/api/v1/admin/clubs/{club_id}", headers=ops).json()
    assert detail["subscription"]["plan_code"] == "trial" and detail["usage"]["period"] == "trial"
    extended = api.client.post(f"/api/v1/admin/clubs/{club_id}/extend-trial", json={"days": 14}, headers=ops)
    assert extended.status_code == 200
    granted = api.client.post(f"/api/v1/admin/clubs/{club_id}/grant-cards", json={"cards": 5, "reason": "pilot"}, headers=ops).json()
    assert granted["used_cards"] == -5 and granted["remaining_included"] == 15
    missing = api.client.get("/api/v1/admin/clubs/00000000-0000-0000-0000-000000000000", headers=ops)
    assert missing.json()["error"]["code"] == "club_not_found"
    api.upgrade("pro")
    not_trial = api.client.post(f"/api/v1/admin/clubs/{club_id}/extend-trial", json={"days": 14}, headers=ops)
    assert not_trial.json()["error"]["code"] == "not_on_trial"
    log = api.client.get("/api/v1/audit-log", headers=api.h()).json()["items"]
    assert {"trial.extended", "cards.granted", "club.created", "subscription.changed"} <= {e["action"] for e in log}


def test_accuracy_and_evaluation_dataset(api: Api) -> None:
    course_id, tee_id, _, _ = setup_card_course(api)
    scan_id = api.scan(truth=truth_card([("John Smith", ["4"] * 9, "35")]), course_id=course_id, tee_id=tee_id).json()["id"]
    detail = api.client.get(f"/api/v1/scans/{scan_id}", headers=api.h()).json()
    out = next(c for c in detail["cells"] if c["kind"] == "out")
    api.client.patch(f"/api/v1/scans/{scan_id}/cells", json={"edits": [{"cell_id": out["id"], "value": "36"}]}, headers=api.h())
    assert api.client.post(f"/api/v1/scans/{scan_id}/approve", json={}, headers=api.h()).status_code == 200
    acc = api.client.get("/api/v1/analytics/accuracy", params={"from": "2026-05-01", "to": "2026-05-31"}, headers=api.h()).json()
    assert acc["scans_reviewed"] == 1 and acc["cells_corrected"] == 1 and acc["cells_total"] == 11
    assert acc["by_kind"]["out"] == {"total": 1, "corrected": 1} and acc["by_template"][0]["version"] == 1
    assert acc["weekly"][0]["week_start"] == "2026-05-11" and "by_club" not in acc
    empty = api.client.get("/api/v1/analytics/accuracy", params={"from": "2027-01-01"}, headers=api.h()).json()
    assert empty["cells_total"] == 0 and empty["cell_accuracy"] is None
    ops = hdr("ops@cardsnap.test", platform=True)
    platform = api.client.get("/api/v1/admin/accuracy", headers=ops).json()
    assert platform["by_club"][0]["corrected"] == 1
    dataset = api.client.get("/api/v1/admin/evaluation-dataset", headers=ops)
    assert dataset.headers["content-type"].startswith("application/x-ndjson")
    lines = [json.loads(line) for line in dataset.text.strip().splitlines()]
    assert len(lines) == 11 and {line["kind"] for line in lines} == {"name", "score", "out"}
    assert all(len(line["club_id_hash"]) == 16 for line in lines)
    assert api.client.get("/api/v1/admin/evaluation-dataset", params={"to": "2020-01-01"}, headers=ops).text == ""


def test_audit_log_filters(api: Api) -> None:
    api.create_club()
    golfer = api.golfer("Ann Lee")
    items = api.client.get("/api/v1/audit-log", params={"entity_type": "golfer", "entity_id": golfer}, headers=api.h()).json()["items"]
    assert [i["action"] for i in items] == ["golfer.created"] and items[0]["user_email"] == "owner@demo.test"
    by_user = api.client.get("/api/v1/audit-log", params={"user_id": items[0]["user_id"], "from": "2026-05-15", "to": "2026-05-15", "limit": 1}, headers=api.h()).json()
    assert len(by_user["items"]) == 1 and by_user["next_cursor"]

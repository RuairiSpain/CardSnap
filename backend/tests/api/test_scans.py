"""Scan registration, pipeline (inline queue + fakes) and review (API.md §6, SPEC §3.5-3.6)."""

from __future__ import annotations

import uuid
from datetime import timedelta

import sqlalchemy as sa

from app.core.clock import FixedClock
from app.db.models import Correction
from tests.conftest import NINE_HOLE_DEFINITION, STAFF, Api, ocr_card, truth_card

PARS = ["4"] * 9


def setup_card_course(api: Api) -> tuple[str, str, str, str]:
    api.create_club()
    course_id, tee_id = api.course(9)
    api.template(course_id, NINE_HOLE_DEFINITION)
    john = api.golfer("John Smith", 12.4, "1043")
    ana = api.golfer("Ana López", 18.0)
    return course_id, tee_id, john, ana


def scan_detail(api: Api, scan_id: str) -> dict:  # type: ignore[type-arg]
    res = api.client.get(f"/api/v1/scans/{scan_id}", headers=api.h())
    assert res.status_code == 200, res.text
    return res.json()  # type: ignore[no-any-return]


def test_register_process_review_approve(api: Api) -> None:
    course_id, tee_id, john, ana = setup_card_course(api)
    truth = truth_card([("John Smith", PARS, "36"), ("Ana Lopez", ["5"] * 9, "44")])
    capture = str(uuid.uuid4())
    res = api.scan(truth=truth, course_id=course_id, tee_id=tee_id, client_capture_id=capture, played_on="2026-05-14")
    assert res.status_code == 201, res.text
    summary = res.json()
    assert summary["status"] == "uploaded" and summary["min_band"] is None
    again = api.client.post("/api/v1/scans", json={"upload_id": summary["id"], "client_capture_id": capture}, headers=api.h())
    assert again.status_code == 200 and again.json()["id"] == summary["id"]
    detail = scan_detail(api, summary["id"])
    assert detail["status"] == "needs_review" and detail["template_version"] == 1 and detail["score_mode"] == "gross"
    assert detail["holes_played"] == 9 and detail["quality"]["alignment_inliers"] == 300
    players = {p["position"]: p for p in detail["players"]}
    assert players[1]["golfer_id"] == john and players[2]["golfer_id"] == ana
    assert players[1]["gross_total"] == 36 and players[1]["reconciles"] is True
    assert players[2]["totals"]["out"]["match"] is False and players[2]["reconciliation_issues"] == ["out_mismatch"]
    assert players[1]["handicap_source"] == "golfer_record" and players[1]["playing_handicap"] is not None
    cells = {(c["player_position"], c["kind"], c["hole_number"]): c for c in detail["cells"]}
    out_cell = cells[(2, "out", None)]
    assert out_cell["vision_value"] == "44" and out_cell["ocr_value"] == "" and out_cell["polygon"] is not None
    blocked = api.client.post(f"/api/v1/scans/{summary['id']}/approve", json={"overrides": []}, headers=api.h())
    assert blocked.status_code == 409 and blocked.json()["error"]["details"] == {"positions": [2]}
    edited = api.client.patch(
        f"/api/v1/scans/{summary['id']}/cells", json={"edits": [{"cell_id": out_cell["id"], "value": "45"}]}, headers=api.h()
    ).json()
    p2 = next(p for p in edited["players"] if p["position"] == 2)
    assert p2["reconciles"] is True
    fixed = next(c for c in edited["cells"] if c["id"] == out_cell["id"])
    assert fixed["corrected"] is True and fixed["band"] == "green" and fixed["confidence"] == 1.0
    invalid = api.client.patch(
        f"/api/v1/scans/{summary['id']}/cells", json={"edits": [{"cell_id": out_cell["id"], "value": "abc"}]}, headers=api.h()
    )
    assert invalid.json()["error"]["code"] == "cell_value_invalid"
    approved = api.client.post(f"/api/v1/scans/{summary['id']}/approve", json={"overrides": []}, headers=api.h())
    assert approved.status_code == 200, approved.text
    body = approved.json()
    assert body["scan"]["status"] == "approved" and len(body["rounds"]) == 2
    assert {r["golfer_display_name"] for r in body["rounds"]} == {"John Smith", "Ana López"}
    aliases = api.client.get(f"/api/v1/golfers/{ana}", headers=api.h()).json()["aliases"]
    assert aliases == []  # "Ana Lopez" normalises to the display name, nothing learned
    rounds = api.client.get(f"/api/v1/golfers/{john}/rounds", headers=api.h()).json()["items"]
    assert rounds[0]["gross_total"] == 36 and rounds[0]["played_on"] == "2026-05-14"
    not_review = api.client.patch(f"/api/v1/scans/{summary['id']}/cells", json={"edits": [{"cell_id": out_cell["id"], "value": "1"}]}, headers=api.h())
    assert not_review.json()["error"]["code"] == "scan_invalid_status"
    assert api.client.delete(f"/api/v1/scans/{summary['id']}", headers=api.h()).status_code == 409
    reopened = api.client.post(f"/api/v1/scans/{summary['id']}/reopen", headers=api.h()).json()
    assert reopened["status"] == "needs_review"
    assert api.client.get(f"/api/v1/golfers/{john}/rounds", headers=api.h()).json()["items"] == []
    counts = api.client.get("/api/v1/scans/counts", headers=api.h()).json()
    assert counts["needs_review"] == 1 and set(counts) == {"uploaded", "processing", "needs_review", "auto_approved", "approved", "rejected", "failed"}


def test_auto_approve(api: Api) -> None:
    course_id, tee_id, john, ana = setup_card_course(api)
    api.client.patch("/api/v1/club", json={"settings": {"auto_approve_enabled": True}}, headers=api.h())
    truth = truth_card([("John Smith", PARS, "36"), ("Ana Lopez", ["5"] * 9, "45")])
    res = api.scan(truth=truth, ocr=ocr_card(NINE_HOLE_DEFINITION, truth), course_id=course_id, tee_id=tee_id)
    detail = scan_detail(api, res.json()["id"])
    assert detail["warnings"] == [], detail["warnings"]
    assert detail["status"] == "auto_approved", [(c["kind"], c["band"], c["confidence"]) for c in detail["cells"]]
    assert detail["reviewed_by_user_id"] is None and detail["approved_at"] is not None
    assert len(api.client.get(f"/api/v1/golfers/{john}/rounds", headers=api.h()).json()["items"]) == 1


def test_quality_rejections_credit_usage(api: Api, aligner) -> None:  # type: ignore[no-untyped-def]
    api.create_club()
    aligner.blur = 10.0
    blurry = api.scan().json()
    assert scan_detail(api, blurry["id"])["rejected_reason"] == "quality_blur"
    aligner.blur, aligner.glare = 200.0, 0.5
    glare = api.scan().json()
    assert scan_detail(api, glare["id"])["rejected_reason"] == "quality_glare"
    aligner.glare, aligner.card_found = 0.001, False
    no_card = api.scan().json()
    assert scan_detail(api, no_card["id"])["rejected_reason"] == "quality_no_card"
    aligner.decode_error = True
    broken = api.scan().json()
    assert scan_detail(api, broken["id"])["rejected_reason"] == "quality_no_card"
    usage = api.client.get("/api/v1/billing", headers=api.h()).json()["usage"]
    assert usage["used_cards"] == 0
    res = api.client.post(f"/api/v1/scans/{blurry['id']}/reprocess", headers=api.h())
    assert res.json()["error"]["code"] == "scan_invalid_status"


def test_vision_only_moderate_warnings_and_duplicates(api: Api, aligner) -> None:  # type: ignore[no-untyped-def]
    api.create_club()
    aligner.blur, aligner.glare = 40.0, 0.05
    data = b"same-image" * 20
    first = api.upload("scan", data=data)
    res = api.client.post("/api/v1/scans", json={"upload_id": first["upload_id"]}, headers=api.h())
    detail = scan_detail(api, res.json()["id"])
    codes = {w["code"] for w in detail["warnings"]}
    assert {"blur_moderate", "glare_moderate", "course_unknown"} <= codes
    assert detail["template_id"] is None and all(c["polygon"] is None for c in detail["cells"])
    second = api.upload("scan", data=data)
    res2 = api.client.post("/api/v1/scans", json={"upload_id": second["upload_id"]}, headers=api.h())
    detail2 = scan_detail(api, res2.json()["id"])
    assert detail2["duplicate_of_scan_id"] == detail["id"]
    assert "duplicate_suspected" in {w["code"] for w in detail2["warnings"]}


def test_course_matched_by_template_and_weak_alignment(api: Api, aligner) -> None:  # type: ignore[no-untyped-def]
    course_id, tee_id, _, _ = setup_card_course(api)
    truth = truth_card([("John Smith", PARS, "36")])
    detail = scan_detail(api, api.scan(truth=truth).json()["id"])
    assert detail["course_id"] == course_id and detail["template_id"] is not None
    assert "tee_unknown" in {w["code"] for w in detail["warnings"]}
    aligner.inliers = 45
    weak = scan_detail(api, api.scan(truth=truth, course_id=course_id).json()["id"])
    assert "alignment_weak" in {w["code"] for w in weak["warnings"]}
    aligner.inliers = 10
    failed = scan_detail(api, api.scan(truth=truth, course_id=course_id).json()["id"])
    assert all(c["polygon"] is None for c in failed["cells"])


def test_auto_layout_draft_from_scan_and_activation_requeues(api: Api) -> None:
    import json

    api.create_club()
    course_id, tee_id = api.course(9)
    up = api.upload("scan")
    rows = [["Hole", *[str(i) for i in range(1, 10)], "Out"], ["Par", *["4"] * 9, "36"], [""] * 11, [""] * 11]
    cells = [
        {"row": r, "col": c, "text": t, "box": {"x": 0.05 + c * 0.08, "y": 0.2 + r * 0.05, "w": 0.08, "h": 0.05}}
        for r, row in enumerate(rows)
        for c, t in enumerate(row)
    ]
    blobs = api.container.blobs
    blobs.put_bytes(up["blob_path"] + ".layout.json", json.dumps({"tables": [{"row_count": 4, "column_count": 11, "cells": cells}]}).encode(), "application/json")
    blobs.put_bytes(up["blob_path"] + ".truth.json", json.dumps(truth_card([("John Smith", PARS, "36")])).encode(), "application/json")
    res = api.client.post("/api/v1/scans", json={"upload_id": up["upload_id"], "course_id": course_id, "tee_id": tee_id}, headers=api.h())
    detail = scan_detail(api, res.json()["id"])
    assert detail["template_status"] == "draft" and "template_draft_pending" in {w["code"] for w in detail["warnings"]}
    second = scan_detail(api, api.scan(truth=truth_card([("Ana", PARS, None)]), course_id=course_id, tee_id=tee_id).json()["id"])
    assert second["template_id"] == detail["template_id"]  # the draft is reused
    activated = api.client.post(f"/api/v1/templates/{detail['template_id']}/activate", headers=api.h())
    assert activated.status_code == 200
    after = scan_detail(api, detail["id"])
    assert after["status"] == "needs_review" and "template_draft_pending" not in {w["code"] for w in after["warnings"]}


def test_register_errors_and_trial_limit(api: Api, clock: FixedClock) -> None:
    api.create_club()
    missing = api.client.post("/api/v1/scans", json={"upload_id": str(uuid.uuid4())}, headers=api.h())
    assert missing.status_code == 404 and missing.json()["error"]["code"] == "upload_not_found"
    up = api.upload("scan")
    api.container.blobs.put_bytes(up["blob_path"], b"", "image/jpeg")
    empty = api.client.post("/api/v1/scans", json={"upload_id": up["upload_id"]}, headers=api.h())
    assert empty.json()["error"]["code"] == "upload_blob_missing"
    up = api.upload("scan")
    assert api.client.post("/api/v1/scans", json={"upload_id": up["upload_id"]}, headers=api.h()).status_code == 201
    used = api.client.post("/api/v1/scans", json={"upload_id": up["upload_id"]}, headers=api.h())
    assert used.json()["error"]["code"] == "upload_already_used"
    old = api.upload("scan")
    clock.set(clock.now() + timedelta(hours=25))
    expired = api.client.post("/api/v1/scans", json={"upload_id": old["upload_id"]}, headers=api.h())
    assert expired.status_code == 410 and expired.json()["error"]["code"] == "upload_expired"
    bad_tee = api.client.post("/api/v1/scans", json={"upload_id": api.upload()["upload_id"], "tee_id": str(uuid.uuid4())}, headers=api.h())
    assert bad_tee.status_code == 404
    spare = api.upload("scan")
    for _ in range(9):
        assert api.scan().status_code == 201
    blocked = api.client.post("/api/v1/scans", json={"upload_id": spare["upload_id"]}, headers=api.h())
    error = blocked.json()["error"]
    assert blocked.status_code == 402 and error["code"] == "trial_limit_reached"
    assert error["details"] == {"plan_code": "trial", "included_cards": 10, "used_cards": 10, "upgrade_url": f"https://app.test/c/{api.club_id}/billing"}
    early = api.client.post("/api/v1/uploads", json={"purpose": "scan", "content_type": "image/jpeg", "size_bytes": 5}, headers=api.h())
    assert early.status_code == 402
    clock.set(clock.now() + timedelta(days=31))
    expired_trial = api.client.post("/api/v1/uploads", json={"purpose": "scan", "content_type": "image/jpeg", "size_bytes": 5}, headers=api.h())
    assert expired_trial.json()["error"]["code"] == "trial_expired"


def test_idempotency_key_header(api: Api) -> None:
    api.create_club()
    key = str(uuid.uuid4())
    up = api.upload("scan")
    first = api.client.post("/api/v1/scans", json={"upload_id": up["upload_id"]}, headers={**api.h(), "Idempotency-Key": key})
    second = api.client.post("/api/v1/scans", json={"upload_id": up["upload_id"]}, headers={**api.h(), "Idempotency-Key": key})
    assert first.status_code == 201 and second.status_code == 200 and first.json()["id"] == second.json()["id"]
    bad = api.client.post("/api/v1/scans", json={"upload_id": up["upload_id"]}, headers={**api.h(), "Idempotency-Key": "nope"})
    assert bad.status_code == 422


def test_player_and_meta_updates_reject_reprocess_delete(api: Api) -> None:
    course_id, tee_id, john, ana = setup_card_course(api)
    api.add_member(STAFF, "staff")
    truth = truth_card([("J Smyth", PARS, "36")])
    scan_id = api.scan(truth=truth, course_id=course_id).json()["id"]
    detail = scan_detail(api, scan_id)
    player = detail["players"][0]
    assert player["golfer_id"] is None and player["golfer_candidates"][0]["golfer_id"] == john
    approve = api.client.post(f"/api/v1/scans/{scan_id}/approve", json={}, headers=api.h())
    assert approve.json()["error"]["code"] == "tee_required"
    meta = api.client.patch(f"/api/v1/scans/{scan_id}", json={"tee_id": tee_id, "played_on": "2026-05-01"}, headers=api.h())
    assert meta.status_code == 200 and meta.json()["tee_id"] == tee_id
    approve = api.client.post(f"/api/v1/scans/{scan_id}/approve", json={}, headers=api.h())
    assert approve.json()["error"]["code"] == "golfer_not_linked"
    linked = api.client.patch(
        f"/api/v1/scans/{scan_id}/players/1", json={"golfer_id": john, "handicap_index": 5.0, "override_reason": "ok"}, headers=api.h()
    ).json()
    p = linked["players"][0]
    assert p["golfer_id"] == john and p["handicap_source"] == "manual" and p["handicap_index"] == 5.0
    unknown = api.client.patch(f"/api/v1/scans/{scan_id}/players/3", json={"status": "no_return"}, headers=api.h())
    assert unknown.status_code == 404
    name_cell = next(c for c in linked["cells"] if c["kind"] == "name")
    renamed = api.client.patch(
        f"/api/v1/scans/{scan_id}/cells", json={"edits": [{"cell_id": name_cell["id"], "value": "Ana López"}]}, headers=api.h()
    ).json()
    assert renamed["players"][0]["name_text"] == "Ana López" and renamed["players"][0]["golfer_id"] == john  # manual link kept
    rejected = api.client.post(f"/api/v1/scans/{scan_id}/reject", json={"reason": "illegible", "note": "smudged"}, headers=api.h(STAFF))
    assert rejected.json()["status"] == "rejected"
    assert api.client.post(f"/api/v1/scans/{scan_id}/reject", json={"reason": "other"}, headers=api.h()).status_code == 409
    reprocessed = api.client.post(f"/api/v1/scans/{scan_id}/reprocess", headers=api.h())
    assert reprocessed.status_code == 202 and reprocessed.json()["status"] == "processing"
    after = scan_detail(api, scan_id)
    assert after["status"] == "needs_review" and after["players"][0]["golfer_id"] == john
    assert api.client.delete(f"/api/v1/scans/{scan_id}", headers=api.h(STAFF)).status_code == 403
    assert api.client.delete(f"/api/v1/scans/{scan_id}", headers=api.h()).status_code == 204
    assert api.client.get(f"/api/v1/scans/{scan_id}", headers=api.h()).json()["error"]["code"] == "scan_not_found"


def test_reprocess_preserves_reviewed_cells_and_correction_history(api: Api) -> None:
    course_id, tee_id, _john, _ana = setup_card_course(api)
    truth = truth_card([("John Smith", PARS, "36")])
    scan_id = api.scan(truth=truth, course_id=course_id, tee_id=tee_id).json()["id"]
    before = scan_detail(api, scan_id)
    name = next(cell for cell in before["cells"] if cell["kind"] == "name")
    edited = api.client.patch(
        f"/api/v1/scans/{scan_id}/cells",
        json={"edits": [{"cell_id": name["id"], "value": "John W Smith"}]},
        headers=api.h(),
    )
    assert edited.status_code == 200, edited.text
    with api.container.session() as session:
        history = session.scalars(sa.select(Correction).where(Correction.scan_id == uuid.UUID(scan_id))).all()
        assert len(history) == 1
        original_history = (
            history[0].previous_value,
            history[0].new_value,
            history[0].original_value,
            history[0].original_confidence,
            history[0].original_band,
        )

    assert api.client.post(
        f"/api/v1/scans/{scan_id}/reject",
        json={"reason": "other", "note": "retry extraction"},
        headers=api.h(),
    ).status_code == 200
    assert api.client.post(f"/api/v1/scans/{scan_id}/reprocess", headers=api.h()).status_code == 202

    after = scan_detail(api, scan_id)
    corrected = next(cell for cell in after["cells"] if cell["id"] == name["id"])
    assert corrected["value"] == "John W Smith"
    assert corrected["original_value"] == "John Smith"
    assert corrected["corrected"] is True
    assert next(player for player in after["players"] if player["position"] == 1)["name_text"] == "John W Smith"
    with api.container.session() as session:
        history = session.scalars(sa.select(Correction).where(Correction.scan_id == uuid.UUID(scan_id))).all()
        assert len(history) == 1
        assert (
            history[0].previous_value,
            history[0].new_value,
            history[0].original_value,
            history[0].original_confidence,
            history[0].original_band,
        ) == original_history


def test_scan_list_filters_and_pagination(api: Api) -> None:
    course_id, tee_id, _, _ = setup_card_course(api)
    for name in ("John Smith", "Peter Brown", "Mary Jones"):
        api.scan(truth=truth_card([(name, PARS, None)]), course_id=course_id, tee_id=tee_id)
    page1 = api.client.get("/api/v1/scans", params={"limit": 2}, headers=api.h()).json()
    assert len(page1["items"]) == 2 and page1["next_cursor"]
    page2 = api.client.get("/api/v1/scans", params={"limit": 2, "cursor": page1["next_cursor"]}, headers=api.h()).json()
    assert len(page2["items"]) == 1 and page2["next_cursor"] is None
    found = api.client.get("/api/v1/scans", params={"q": "peter", "status": ["needs_review"], "course_id": course_id}, headers=api.h()).json()
    assert [i["player_names"] for i in found["items"]] == [["Peter Brown"]]
    assert api.client.get("/api/v1/scans", params={"cursor": "!!"}, headers=api.h()).json()["error"]["code"] == "bad_request"
    dated = api.client.get("/api/v1/scans", params={"from": "2030-01-01", "to": "2030-12-31"}, headers=api.h()).json()
    assert dated["items"] == []


def test_patch_course_requeues_with_other_template(api: Api) -> None:
    course_id, tee_id, _, _ = setup_card_course(api)
    truth = truth_card([("John Smith", PARS, "36")])
    scan_id = api.scan(truth=truth).json()["id"]
    detail = scan_detail(api, scan_id)
    assert detail["course_id"] == course_id
    api.upgrade("club")
    other_course, _ = api.course(9)
    api.template(other_course, NINE_HOLE_DEFINITION)
    res = api.client.patch(f"/api/v1/scans/{scan_id}", json={"course_id": other_course}, headers=api.h())
    assert res.status_code == 202 and res.json()["status"] == "processing"
    assert scan_detail(api, scan_id)["course_id"] == other_course


def test_cross_tenant_scan_is_404(api: Api) -> None:
    course_id, tee_id, _, _ = setup_card_course(api)
    scan_id = api.scan(truth=truth_card([("John Smith", PARS, None)]), course_id=course_id, tee_id=tee_id).json()["id"]
    other = Api(api.client, api.container)
    other.create_club("rival@club.test", "Rival")
    for method, path in [
        ("get", f"/api/v1/scans/{scan_id}"),
        ("post", f"/api/v1/scans/{scan_id}/reopen"),
        ("delete", f"/api/v1/scans/{scan_id}"),
        ("get", f"/api/v1/courses/{course_id}"),
    ]:
        res = getattr(api.client, method)(path, headers=other.h("rival@club.test"))
        assert res.status_code == 404, (method, path)

"""Courses, tees, uploads and templates (API.md §4, §5, §8)."""

from __future__ import annotations

import copy
import json

from tests.conftest import NINE_HOLE_DEFINITION, STAFF, Api


def test_course_crud_and_validation(api: Api) -> None:
    api.create_club()
    res = api.client.post("/api/v1/courses", json={"name": "Old", "holes_count": 9}, headers=api.h())
    course = res.json()
    assert res.status_code == 201 and course["holes"][0] == {"number": 1, "par": 4, "stroke_index": 1}
    assert course["active_template_id"] is None and course["archived"] is False
    limit = api.client.post("/api/v1/courses", json={"name": "Second", "holes_count": 9}, headers=api.h())
    assert limit.status_code == 402 and limit.json()["error"]["code"] == "plan_limit_courses"
    archived = api.client.patch(f"/api/v1/courses/{course['id']}", json={"archived": True, "name": "Old course"}, headers=api.h())
    assert archived.json()["archived"] is True and archived.json()["name"] == "Old course"
    assert api.client.get("/api/v1/courses", headers=api.h()).json()["items"] == []
    assert len(api.client.get("/api/v1/courses?include_archived=true", headers=api.h()).json()["items"]) == 1
    restored = api.client.patch(f"/api/v1/courses/{course['id']}", json={"archived": False}, headers=api.h())
    assert restored.json()["archived"] is False
    bad = [{"number": n, "par": 4, "stroke_index": 1} for n in range(1, 10)]
    res = api.client.put(f"/api/v1/courses/{course['id']}/holes", json={"holes": bad}, headers=api.h())
    assert res.status_code == 422 and res.json()["error"]["code"] == "hole_definition_invalid"
    good = [{"number": n, "par": 3 if n == 2 else 4, "stroke_index": 10 - n} for n in range(1, 10)]
    holes = api.client.put(f"/api/v1/courses/{course['id']}/holes", json={"holes": good}, headers=api.h()).json()["holes"]
    assert holes[1] == {"number": 2, "par": 3, "stroke_index": 8}
    missing = api.client.get("/api/v1/courses/00000000-0000-0000-0000-000000000001", headers=api.h())
    assert missing.status_code == 404 and missing.json()["error"]["details"] == {"resource": "course"}


def test_tees(api: Api) -> None:
    api.create_club()
    course_id, tee_id = api.course(9)
    course = api.client.get(f"/api/v1/courses/{course_id}", headers=api.h()).json()
    tee = course["tees"][0]
    assert tee["par"] == 36 and tee["total_length"] == 9 * 350 and tee["length_unit"] == "yards"
    patch = {
        "name": "Yellow",
        "front9_course_rating": 35.5,
        "holes": [{"number": 1, "length": 300, "par_override": 5, "stroke_index_override": 2}, {"number": 2, "stroke_index_override": 1}],
    }
    updated = api.client.patch(f"/api/v1/courses/{course_id}/tees/{tee_id}", json=patch, headers=api.h()).json()
    assert updated["name"] == "Yellow" and updated["par"] == 37 and updated["front9_course_rating"] == 35.5
    assert updated["holes"][0]["stroke_index"] == 2 and updated["holes"][2]["length"] == 0
    bad_si = {"holes": [{"number": 1, "stroke_index_override": 3}]}
    res = api.client.patch(f"/api/v1/courses/{course_id}/tees/{tee_id}", json=bad_si, headers=api.h())
    assert res.json()["error"]["code"] == "hole_definition_invalid"
    dup = {"holes": [{"number": 1}, {"number": 1}]}
    assert api.client.patch(f"/api/v1/courses/{course_id}/tees/{tee_id}", json=dup, headers=api.h()).status_code == 422
    invalid = {"name": "Red", "colour": "red", "gender": "female", "course_rating": 70.0, "slope_rating": 300}
    assert api.client.post(f"/api/v1/courses/{course_id}/tees", json=invalid, headers=api.h()).status_code == 422
    red = {"name": "Red", "colour": "#FF0000", "gender": "female", "course_rating": 34.1, "slope_rating": 118}
    red_tee = api.client.post(f"/api/v1/courses/{course_id}/tees", json=red, headers=api.h()).json()
    assert red_tee["length_unit"] == "metres"  # club default units
    assert api.client.delete(f"/api/v1/courses/{course_id}/tees/{red_tee['id']}", headers=api.h()).status_code == 204
    api.scan(course_id=course_id, tee_id=tee_id)
    in_use = api.client.delete(f"/api/v1/courses/{course_id}/tees/{tee_id}", headers=api.h())
    assert in_use.status_code == 409 and in_use.json()["error"]["code"] == "tee_in_use"


def test_uploads_validation(api: Api) -> None:
    api.create_club()
    api.add_member(STAFF, "staff")
    course_id, _ = api.course(9)
    body = {"purpose": "template_reference", "content_type": "image/jpeg", "size_bytes": 10}
    assert api.client.post("/api/v1/uploads", json=body, headers=api.h()).status_code == 422
    staff = api.client.post("/api/v1/uploads", json={**body, "course_id": course_id}, headers=api.h(STAFF))
    assert staff.json()["error"]["code"] == "forbidden_role"
    big = {"purpose": "scan", "content_type": "image/jpeg", "size_bytes": 10_485_761}
    assert api.client.post("/api/v1/uploads", json=big, headers=api.h()).status_code == 422
    gif = {"purpose": "scan", "content_type": "image/gif", "size_bytes": 10}
    assert api.client.post("/api/v1/uploads", json=gif, headers=api.h()).status_code == 422
    unknown_course = {"purpose": "scan", "content_type": "image/png", "size_bytes": 10, "course_id": "00000000-0000-0000-0000-000000000009"}
    assert api.client.post("/api/v1/uploads", json=unknown_course, headers=api.h()).status_code == 404
    ok = api.upload("template_reference", course_id)
    assert ok["blob_path"].startswith(f"templates/{api.club_id}/{course_id}/uploads/") and ok["method"] == "PUT"


def test_template_lifecycle(api: Api, aligner) -> None:  # type: ignore[no-untyped-def]
    api.create_club()
    course_id, _ = api.course(9)
    bad = copy.deepcopy(NINE_HOLE_DEFINITION)
    bad["grids"][0]["positions"][2] = "h1"
    up = api.upload("template_reference", course_id)
    res = api.client.post(f"/api/v1/courses/{course_id}/templates", json={"upload_id": up["upload_id"], "definition": bad}, headers=api.h())
    assert res.status_code == 422 and res.json()["error"]["details"]["errors"][0]["code"] == "duplicate_hole"
    template_id = api.template(course_id, NINE_HOLE_DEFINITION, activate=False)
    template = api.client.get(f"/api/v1/templates/{template_id}", headers=api.h()).json()
    assert template["status"] == "draft" and template["version"] == 1 and template["source"] == "manual"
    assert template["reference_image"]["width"] == 2000
    put = api.client.put(f"/api/v1/templates/{template_id}", json={"definition": bad}, headers=api.h())
    assert put.json()["error"]["code"] == "template_definition_invalid"
    assert api.client.put(f"/api/v1/templates/{template_id}", json={"definition": NINE_HOLE_DEFINITION}, headers=api.h()).status_code == 200
    activated = api.client.post(f"/api/v1/templates/{template_id}/activate", headers=api.h()).json()
    assert activated["status"] == "active" and activated["activated_at"] is not None
    assert api.client.put(f"/api/v1/templates/{template_id}", json={"definition": NINE_HOLE_DEFINITION}, headers=api.h()).status_code == 409
    clone = api.client.post(f"/api/v1/templates/{template_id}/clone", headers=api.h()).json()
    assert clone["version"] == 2 and clone["status"] == "draft"
    listed = api.client.get(f"/api/v1/courses/{course_id}/templates", headers=api.h()).json()["items"]
    assert [t["version"] for t in listed] == [2, 1] and "definition" not in listed[0]
    second = api.client.post(f"/api/v1/templates/{clone['id']}/activate", headers=api.h()).json()
    assert second["status"] == "active"
    assert api.client.get(f"/api/v1/templates/{template_id}", headers=api.h()).json()["status"] == "archived"
    assert api.client.get(f"/api/v1/courses/{course_id}", headers=api.h()).json()["active_template_id"] == clone["id"]
    third = api.client.post(f"/api/v1/templates/{clone['id']}/clone", headers=api.h()).json()
    assert api.client.delete(f"/api/v1/templates/{third['id']}", headers=api.h()).status_code == 204
    assert api.client.delete(f"/api/v1/templates/{clone['id']}", headers=api.h()).json()["error"]["code"] == "template_not_draft"
    empty = api.template(course_id, {"schema_version": 1, "fields": [], "grids": []}, activate=False)
    res = api.client.post(f"/api/v1/templates/{empty}/activate", headers=api.h())
    assert res.json()["error"]["code"] == "template_definition_invalid"
    aligner.deskew_ok = False
    up = api.upload("template_reference", course_id)
    res = api.client.post(f"/api/v1/courses/{course_id}/templates", json={"upload_id": up["upload_id"]}, headers=api.h())
    assert res.json()["error"]["code"] == "template_reference_invalid"


def test_template_upload_rules(api: Api) -> None:
    api.create_club()
    course_id, _ = api.course(9)
    scan_upload = api.upload("scan")
    res = api.client.post(f"/api/v1/courses/{course_id}/templates", json={"upload_id": scan_upload["upload_id"]}, headers=api.h())
    assert res.json()["error"]["code"] == "upload_not_found"
    up = api.upload("template_reference", course_id)
    api.container.blobs.delete(up["blob_path"])
    res = api.client.post(f"/api/v1/courses/{course_id}/templates", json={"upload_id": up["upload_id"]}, headers=api.h())
    assert res.json()["error"]["code"] == "upload_blob_missing"


def test_auto_layout(api: Api) -> None:
    api.create_club()
    course_id, _ = api.course(9)
    up = api.upload("template_reference", course_id)
    res = api.client.post(f"/api/v1/courses/{course_id}/templates/auto-layout", json={"upload_id": up["upload_id"]}, headers=api.h())
    assert res.status_code == 422 and res.json()["error"]["code"] == "auto_layout_failed"
    up = api.upload("template_reference", course_id)
    rows = [["Hole", *[str(i) for i in range(1, 10)], "Out"], ["Par", *["4"] * 9, "36"], [""] * 11, [""] * 11]
    cells = [
        {"row": r, "col": c, "text": text, "box": {"x": 0.05 + c * 0.08, "y": 0.2 + r * 0.05, "w": 0.08, "h": 0.05}}
        for r, row in enumerate(rows)
        for c, text in enumerate(row)
    ]
    layout = {"tables": [{"row_count": 4, "column_count": 11, "cells": cells}]}
    api.container.blobs.put_bytes(up["blob_path"] + ".layout.json", json.dumps(layout).encode(), "application/json")
    res = api.client.post(f"/api/v1/courses/{course_id}/templates/auto-layout", json={"upload_id": up["upload_id"]}, headers=api.h())
    assert res.status_code == 201, res.text
    template = res.json()
    assert template["source"] == "auto_layout" and template["definition"]["grids"][0]["lines"] == ["hole", "par", "score:1", "score:2"]
    reuse = api.client.post(f"/api/v1/courses/{course_id}/templates/auto-layout", json={"upload_id": up["upload_id"]}, headers=api.h())
    assert reuse.json()["error"]["code"] == "upload_already_used"

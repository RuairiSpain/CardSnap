"""Competitions, leaderboard with count-back and CSV (API.md §9, SPEC §3.8)."""

from __future__ import annotations

from typing import Any

from tests.api.test_scans import setup_card_course
from tests.conftest import Api, truth_card


def _competition(api: Api, course_id: str, tee_id: str, **extra: Any) -> dict[str, Any]:
    body = {"name": "Monthly Medal", "played_on": "2026-05-14", "course_id": course_id, "tee_ids": [tee_id], "format": "stroke", **extra}
    res = api.client.post("/api/v1/competitions", json=body, headers=api.h())
    assert res.status_code == 201, res.text
    return res.json()  # type: ignore[no-any-return]


def _approved_scan(api: Api, competition_id: str, players: list[tuple[str, list[str]]]) -> str:
    res = api.scan(truth=truth_card([(n, s, None) for n, s in players]), competition_id=competition_id)
    assert res.status_code == 201, res.text
    scan_id: str = res.json()["id"]
    approved = api.client.post(f"/api/v1/scans/{scan_id}/approve", json={}, headers=api.h())
    assert approved.status_code == 200, approved.text
    return scan_id


def test_competition_lifecycle_and_leaderboard(api: Api) -> None:
    course_id, tee_id, john, ana = setup_card_course(api)
    comp = _competition(
        api,
        course_id,
        tee_id,
        format="stableford",
        divisions=[
            {"name": "Div 1", "min_handicap_index": -10.0, "max_handicap_index": 15.0, "sort_order": 0},
            {"name": "Div 2", "min_handicap_index": 15.1, "max_handicap_index": 54.0, "sort_order": 1},
        ],
    )
    assert comp["allowance_pct"] == 95 and comp["holes"] == 9 and comp["nine"] is None and len(comp["divisions"]) == 2
    scan_id = _approved_scan(api, comp["id"], [("John Smith", ["4"] * 9), ("Ana Lopez", ["5"] * 9)])
    board = api.client.get(f"/api/v1/competitions/{comp['id']}/leaderboard", headers=api.h()).json()
    assert [r["display_name"] for r in board["rows"]] == ["John Smith", "Ana López"]
    first = board["rows"][0]
    assert first["position"] == 1 and first["position_label"] == "1" and set(first["countback"]) == {"last9", "last6", "last3", "last1"}
    assert first["countback"]["last9"] is None and first["division_id"] == comp["divisions"][0]["id"]
    div2 = api.client.get(
        f"/api/v1/competitions/{comp['id']}/leaderboard", params={"division_id": comp["divisions"][1]["id"]}, headers=api.h()
    ).json()
    assert [r["display_name"] for r in div2["rows"]] == ["Ana López"]
    unknown_div = api.client.get(
        f"/api/v1/competitions/{comp['id']}/leaderboard", params={"division_id": comp["id"]}, headers=api.h()
    )
    assert unknown_div.status_code == 404
    csv = api.client.get(f"/api/v1/competitions/{comp['id']}/results.csv", headers=api.h())
    assert csv.headers["content-type"].startswith("text/csv") and csv.content.startswith(b"\xef\xbb\xbfposition,display_name")
    assert b"\r\n1,John Smith,1043,Div 1," in csv.content
    view = api.client.get(f"/api/v1/competitions/{comp['id']}", headers=api.h()).json()
    assert view["entries_count"] == 2 and view["pending_scans_count"] == 0
    patched = api.client.patch(f"/api/v1/competitions/{comp['id']}", json={"allowance_pct": 100, "pcc": 1}, headers=api.h()).json()
    assert patched["allowance_pct"] == 100 and patched["pcc"] == 1
    assert api.client.delete(f"/api/v1/competitions/{comp['id']}", headers=api.h()).json()["error"]["code"] == "competition_has_rounds"
    closed = api.client.post(f"/api/v1/competitions/{comp['id']}/close", headers=api.h()).json()
    assert closed["status"] == "closed"
    blocked = api.scan(competition_id=comp["id"])
    assert blocked.status_code == 409 and blocked.json()["error"]["code"] == "competition_closed"
    reopened = api.client.post(f"/api/v1/competitions/{comp['id']}/reopen", headers=api.h()).json()
    assert reopened["status"] == "open"
    pending = api.scan(truth=truth_card([("John Smith", ["4"] * 9, None)]), competition_id=comp["id"]).json()
    res = api.client.post(f"/api/v1/competitions/{comp['id']}/publish", headers=api.h())
    assert res.status_code == 409 and res.json()["error"]["details"] == {"count": 1}
    assert api.client.post(f"/api/v1/scans/{pending['id']}/reject", json={"reason": "duplicate"}, headers=api.h()).status_code == 200
    published = api.client.post(f"/api/v1/competitions/{comp['id']}/publish", headers=api.h()).json()
    assert published["status"] == "published" and published["published_at"] is not None
    assert api.client.post(f"/api/v1/competitions/{comp['id']}/publish", headers=api.h()).status_code == 200
    assert api.client.post(f"/api/v1/scans/{scan_id}/reopen", headers=api.h()).json()["error"]["code"] == "competition_published"
    for action in ("close", "reopen"):
        assert api.client.post(f"/api/v1/competitions/{comp['id']}/{action}", headers=api.h()).status_code == 409
    assert api.client.patch(f"/api/v1/competitions/{comp['id']}", json={"name": "x"}, headers=api.h()).status_code == 409
    listed = api.client.get("/api/v1/competitions", params={"status": "published", "from": "2026-05-01", "to": "2026-05-31"}, headers=api.h())
    assert [c["id"] for c in listed.json()["items"]] == [comp["id"]]


def test_competition_validation_and_delete(api: Api) -> None:
    course_id, tee_id, _, _ = setup_card_course(api)
    bad_nine = api.client.post(
        "/api/v1/competitions",
        json={"name": "N", "played_on": "2026-05-14", "course_id": course_id, "tee_ids": [tee_id], "format": "stroke", "nine": "front"},
        headers=api.h(),
    )
    assert bad_nine.status_code == 422
    too_many_holes = api.client.post(
        "/api/v1/competitions",
        json={"name": "N", "played_on": "2026-05-14", "course_id": course_id, "tee_ids": [tee_id], "format": "stroke", "holes": 18},
        headers=api.h(),
    )
    assert too_many_holes.status_code == 422
    bad_div = api.client.post(
        "/api/v1/competitions",
        json={
            "name": "N", "played_on": "2026-05-14", "course_id": course_id, "tee_ids": [tee_id], "format": "par_bogey",
            "divisions": [{"name": "D", "min_handicap_index": 20.0, "max_handicap_index": 10.0}],
        },
        headers=api.h(),
    )
    assert bad_div.status_code == 422
    comp = _competition(api, course_id, tee_id, format="par_bogey", scoring_basis="gross")
    scan = api.scan(competition_id=comp["id"]).json()
    assert scan["competition_name"] == "Monthly Medal" and scan["course_id"] == course_id
    assert api.client.delete(f"/api/v1/competitions/{comp['id']}", headers=api.h()).status_code == 204
    assert api.client.get(f"/api/v1/scans/{scan['id']}", headers=api.h()).json()["competition_id"] is None


def test_stroke_net_nr_and_tees_change(api: Api) -> None:
    course_id, tee_id, john, ana = setup_card_course(api)
    comp = _competition(api, course_id, tee_id)
    _approved_scan(api, comp["id"], [("John Smith", ["4"] * 9), ("Ana Lopez", ["5"] * 8 + ["NR"])])
    board = api.client.get(f"/api/v1/competitions/{comp['id']}/leaderboard", headers=api.h()).json()
    assert [r["position_label"] for r in board["rows"]] == ["1", "NR"] and board["rows"][1]["position"] is None
    patched = api.client.patch(f"/api/v1/competitions/{comp['id']}", json={"format": "stableford", "tee_ids": [tee_id]}, headers=api.h())
    assert patched.status_code == 200 and patched.json()["format"] == "stableford"
    board = api.client.get(f"/api/v1/competitions/{comp['id']}/leaderboard", headers=api.h()).json()
    assert [r["position_label"] for r in board["rows"]] == ["1", "2"]

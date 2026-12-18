"""Scratch/handicap leaderboards, phases, scorecards and public share links (API.md §9, §17; ADR-0029)."""

from __future__ import annotations

from datetime import timedelta
from typing import Any

import sqlalchemy as sa

from app.db.models import Golfer, Round
from tests.api.test_competitions import _approved_scan, _competition
from tests.api.test_scans import setup_card_course
from tests.conftest import NOW, STAFF, Api


def test_scratch_and_handicap_boards_and_scorecard(api: Api) -> None:
    course_id, tee_id, john, _ana = setup_card_course(api)
    comp = _competition(api, course_id, tee_id, format="stableford")
    _approved_scan(api, comp["id"], [("John Smith", ["4"] * 9), ("Ana Lopez", ["5"] * 9)])
    url = f"/api/v1/competitions/{comp['id']}/leaderboard"
    default = api.client.get(url, headers=api.h()).json()
    assert default["type"] == "handicap" and default["default_type"] == "handicap" and default["scoring_basis"] == "net"
    scratch = api.client.get(url, params={"type": "scratch"}, headers=api.h()).json()
    assert scratch["type"] == "scratch" and scratch["scoring_basis"] == "gross"
    assert scratch["rows"][0]["display_name"] == "John Smith" and scratch["rows"][0]["thru"] is None
    assert scratch["rows"][0]["points"] <= default["rows"][0]["points"]
    assert all("to_par" in r and r["in_progress"] is False for r in scratch["rows"])
    assert api.client.get(url, params={"type": "best"}, headers=api.h()).status_code == 422
    csv = api.client.get(f"/api/v1/competitions/{comp['id']}/results.csv", params={"type": "scratch"}, headers=api.h())
    assert csv.status_code == 200

    row = next(r for r in default["rows"] if r["golfer_id"] == john)
    card = api.client.get(f"/api/v1/competitions/{comp['id']}/entries/{row['round_id']}/scorecard", headers=api.h()).json()
    assert card["golfer"]["id"] == john and card["tee"]["name"] == "White" and len(card["holes"]) == 9
    assert card["holes"][0]["length"] == 350 and card["holes"][0]["gross"] == 4
    assert card["totals"]["out"]["gross"] == 36 and card["totals"]["in"]["gross"] is None and card["totals"]["total"]["gross"] == 36
    assert card["totals"]["total"]["strokes_received"] == sum(h["strokes_received"] for h in card["holes"])
    assert card["positions"] == {"scratch": "1", "handicap": row["position_label"]}
    assert card["image"]["url"] and card["image_deleted"] is False
    other = api.client.get(f"/api/v1/competitions/{comp['id']}/entries/{comp['id']}/scorecard", headers=api.h())
    assert other.status_code == 404


def test_phase_year_and_search_filters(api: Api) -> None:
    course_id, tee_id, _john, _ana = setup_card_course(api)
    past = _competition(api, course_id, tee_id, name="Spring Medal", played_on="2026-04-01")
    _competition(api, course_id, tee_id, name="Summer Cup", played_on="2026-07-01")
    current = _competition(api, course_id, tee_id, name="May 50%_Stableford", played_on="2026-05-14")
    assert api.client.post(f"/api/v1/competitions/{past['id']}/publish", headers=api.h()).status_code == 200

    def names(**params: Any) -> list[str]:
        res = api.client.get("/api/v1/competitions", params=params, headers=api.h())
        assert res.status_code == 200, res.text
        return [c["name"] for c in res.json()["items"]]

    assert names(status="upcoming") == ["Summer Cup"]
    assert names(status="current") == ["May 50%_Stableford"]
    assert names(status="past") == ["Spring Medal"]
    assert names(status="published") == ["Spring Medal"]
    assert names(year=2025) == [] and len(names(year=2026)) == 3
    assert names(q="medal") == ["Spring Medal"]
    assert names(q="50%_") == ["May 50%_Stableford"] and names(q="%") == ["May 50%_Stableford"]
    assert api.client.get("/api/v1/competitions", params={"status": "soon"}, headers=api.h()).status_code == 422
    detail = api.client.get(f"/api/v1/competitions/{current['id']}", headers=api.h()).json()
    assert detail["phase"] == "current"


def test_in_progress_card_shows_thru(api: Api) -> None:
    course_id, tee_id, _john, _ana = setup_card_course(api)
    comp = _competition(api, course_id, tee_id)
    _approved_scan(api, comp["id"], [("John Smith", ["4"] * 9), ("Ana Lopez", ["5"] * 9)])
    with api.container.session() as session:
        rnd = session.scalars(sa.select(Round).join(Golfer, Golfer.id == Round.golfer_id).where(Golfer.display_name == "Ana López")).one()
        rnd.hole_scores = [{**h, "gross": None} if h["hole"] > 5 else h for h in rnd.hole_scores]
        rnd.gross_total = rnd.net_total = None
    url = f"/api/v1/competitions/{comp['id']}/leaderboard"
    live = api.client.get(url, params={"type": "scratch"}, headers=api.h()).json()
    ana = next(r for r in live["rows"] if r["display_name"] == "Ana López")
    assert ana["in_progress"] is True and ana["thru"] == 5 and ana["position"] is not None
    assert ana["to_par"] == sum(5 - h for h in PARS_FIRST_FIVE(api, course_id))
    assert api.client.post(f"/api/v1/competitions/{comp['id']}/close", headers=api.h()).status_code == 200
    closed = api.client.get(url, params={"type": "scratch"}, headers=api.h()).json()
    ana = next(r for r in closed["rows"] if r["display_name"] == "Ana López")
    assert ana["in_progress"] is False and ana["position_label"] == "NR" and ana["thru"] is None


def PARS_FIRST_FIVE(api: Api, course_id: str) -> list[int]:  # noqa: N802 - reads like a constant at the call site
    course = api.client.get(f"/api/v1/courses/{course_id}", headers=api.h()).json()
    return [h["par"] for h in sorted(course["holes"], key=lambda h: h["number"])[:5]]


def test_share_links(api: Api) -> None:
    course_id, tee_id, _john, _ana = setup_card_course(api)
    api.add_member(STAFF, "staff")
    comp = _competition(api, course_id, tee_id, format="stableford")
    _approved_scan(api, comp["id"], [("John Smith", ["4"] * 9)])
    shares = f"/api/v1/competitions/{comp['id']}/shares"
    not_published = api.client.post(shares, json={}, headers=api.h())
    assert not_published.status_code == 409
    assert api.client.post(f"/api/v1/competitions/{comp['id']}/publish", headers=api.h()).status_code == 200
    assert api.client.post(shares, json={}, headers=api.h(STAFF)).status_code == 403
    past = api.client.post(shares, json={"expires_at": "2000-01-01T00:00:00Z"}, headers=api.h())
    assert past.status_code == 422
    created = api.client.post(shares, json={}, headers=api.h())
    assert created.status_code == 201, created.text
    share = created.json()
    assert share["url"].endswith(share["token"]) and share["active"] is True and len(share["token"]) >= 40
    listed = api.client.get(shares, headers=api.h()).json()["items"]
    assert listed[0]["id"] == share["id"] and "token" not in listed[0]

    public = api.client.get(f"/api/v1/public/leaderboards/{share['token']}")
    assert public.status_code == 200 and public.headers["cache-control"] == "no-store"
    body = public.json()
    assert body["club"] == {"name": "Demo Golf Club"} and body["competition"]["name"] == "Monthly Medal"
    row = body["rows"][0]
    assert row["display_name"] == "John Smith"
    assert not {"golfer_id", "membership_number", "handicap_index", "scan_id", "round_id"} & set(row)
    scratch = api.client.get(f"/api/v1/public/leaderboards/{share['token']}", params={"type": "scratch"}).json()
    assert scratch["type"] == "scratch"
    assert api.client.get(shares, headers=api.h()).json()["items"][0]["view_count"] == 2

    assert api.client.get("/api/v1/public/leaderboards/" + "A" * 43).status_code == 404
    assert api.client.get("/api/v1/public/leaderboards/short").status_code == 422
    revoked = api.client.delete(f"{shares}/{share['id']}", headers=api.h()).json()
    assert revoked["active"] is False and revoked["revoked_at"] is not None
    assert api.client.get(f"/api/v1/public/leaderboards/{share['token']}").status_code == 404
    assert api.client.delete(f"{shares}/{comp['id']}", headers=api.h()).status_code == 404


def test_share_expiry_bounds_and_cross_tenant_404(api: Api) -> None:
    course_id, tee_id, john, _ana = setup_card_course(api)
    comp = _competition(api, course_id, tee_id, format="stableford")
    _approved_scan(api, comp["id"], [("John Smith", ["4"] * 9)])
    assert api.client.post(f"/api/v1/competitions/{comp['id']}/publish", headers=api.h()).status_code == 200
    shares = f"/api/v1/competitions/{comp['id']}/shares"
    too_far = (NOW + timedelta(days=400)).isoformat()
    assert api.client.post(shares, json={"expires_at": too_far}, headers=api.h()).status_code == 422
    soon = (NOW + timedelta(days=1)).isoformat()
    share = api.client.post(shares, json={"expires_at": soon}, headers=api.h()).json()
    public = f"/api/v1/public/leaderboards/{share['token']}"
    assert api.client.get(public).status_code == 200

    board = api.client.get(f"/api/v1/competitions/{comp['id']}/leaderboard", headers=api.h()).json()
    round_id = next(r["round_id"] for r in board["rows"] if r["golfer_id"] == john)
    rival = Api(api.client, api.container)
    rival.create_club("rival@club.test", "Rival")
    for method, path in [
        ("get", shares),
        ("post", shares),
        ("delete", f"{shares}/{share['id']}"),
        ("get", f"/api/v1/competitions/{comp['id']}/leaderboard"),
        ("get", f"/api/v1/competitions/{comp['id']}/entries/{round_id}/scorecard"),
    ]:
        kwargs: dict[str, Any] = {"json": {}} if method == "post" else {}
        res = getattr(api.client, method)(path, headers=rival.h("rival@club.test"), **kwargs)
        assert res.status_code == 404, (method, path, res.text)

    api.container.clock.set(NOW + timedelta(days=2))  # type: ignore[attr-defined]
    assert api.client.get(public).status_code == 404
    assert api.client.get(shares, headers=api.h()).json()["items"][0]["active"] is False

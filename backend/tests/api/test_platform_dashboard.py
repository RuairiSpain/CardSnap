"""Platform owner dashboard, rollups and the read-only support role (API.md §15, ADR-0027)."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

import sqlalchemy as sa

from app.core.clock import FixedClock
from app.core.container import Container
from app.core.rate_limit import Policy
from app.db.models import AuditLog, PlatformDailyStat, User
from app.services import platform_dashboard_service as dash
from app.timers import run_platform_rollup
from tests.api.test_scans import setup_card_course
from tests.conftest import NOW, Api, hdr, truth_card

OPS = "ops@cardsnap.test"
SUPPORT = "support@cardsnap.test"


def _approved(api: Api, course_id: str, tee_id: str) -> str:
    res = api.scan(truth=truth_card([("John Smith", ["4"] * 9, None)]), course_id=course_id, tee_id=tee_id)
    assert res.status_code == 201, res.text
    scan_id: str = res.json()["id"]
    assert api.client.post(f"/api/v1/scans/{scan_id}/approve", json={}, headers=api.h()).status_code == 200
    return scan_id


def _make_support(api: Api, container: Container) -> dict[str, str]:
    headers = hdr(SUPPORT)
    assert api.client.get("/api/v1/me", headers=headers).json()["platform_role"] is None
    with container.session() as session:
        user = session.scalars(sa.select(User).where(User.email == SUPPORT)).one()
        user.is_platform_support = True
    assert api.client.get("/api/v1/me", headers=headers).json()["platform_role"] == "support"
    return headers


def _real_range() -> dict[str, str]:
    """Rows get created_at from the wall clock (not the FixedClock), so creation counts use the real date."""
    today = datetime.now(UTC).date()
    return {"from": (today - timedelta(days=1)).isoformat(), "to": (today + timedelta(days=1)).isoformat()}


def test_access_roles(api: Api, container: Container) -> None:
    api.create_club()
    assert api.client.get("/api/v1/admin/dashboard/summary", headers=hdr()).json()["error"]["code"] == "platform_admin_required"
    support = _make_support(api, container)
    assert api.client.get("/api/v1/admin/dashboard/summary", headers=support).status_code == 200
    assert api.client.get("/api/v1/admin/feedback", headers=support).status_code == 200
    # Support is read-only: platform writes still need a platform admin.
    assert api.client.get("/api/v1/admin/clubs", headers=support).json()["error"]["code"] == "platform_admin_required"
    fake = "00000000-0000-0000-0000-000000000000"
    patch = api.client.patch(f"/api/v1/admin/feedback/{fake}", json={"status": "done"}, headers=support)
    assert patch.json()["error"]["code"] == "platform_admin_required"
    me = api.client.get("/api/v1/me", headers=hdr(OPS, platform=True)).json()
    assert me["platform_role"] == "admin" and me["is_platform_admin"] is True


def test_summary_regions_country_club(api: Api, clock: FixedClock) -> None:
    clock.set(datetime.now(UTC))
    club_id = api.create_club()  # country "es" -> Europe
    ops = hdr(OPS, platform=True)
    api.course(9)
    fb = api.client.post("/api/v1/feedback", json={"rating": 5, "nps": 10, "category": "other"}, headers=api.h())
    assert fb.status_code == 201
    summary = api.client.get("/api/v1/admin/dashboard/summary", params=_real_range(), headers=ops).json()
    assert summary["clubs"]["total"] == 1 and summary["clubs"]["trial"] == 1 and summary["clubs"]["paid"] == 0
    assert summary["staff_users"] == 1
    assert summary["satisfaction"]["responses"] == 1 and summary["satisfaction"]["csat_avg"] == 5.0
    assert summary["satisfaction"]["nps"] == 100 and summary["satisfaction"]["open_feedback"] == 1
    assert summary["revenue"]["mrr"] == [] and summary["costs"]["gross_margin"] is None
    assert {p["plan_code"]: p["clubs"] for p in summary["plan_mix"]}["trial"] == 1
    assert set(summary["cards"]) == {"today", "last_7_days", "last_30_days", "month_to_date", "last_12_months", "in_range"}
    api.upgrade("pro")
    paid = api.client.get("/api/v1/admin/dashboard/summary", headers=ops).json()
    assert paid["clubs"]["paid"] == 1 and paid["revenue"]["mrr"] == [{"currency": "EUR", "amount_minor": 6900}]
    assert paid["revenue"]["arr_eur_minor"] == 6900 * 12 and paid["costs"]["gross_margin"] == 1.0

    regions = api.client.get("/api/v1/admin/dashboard/regions", params=_real_range(), headers=ops).json()
    europe = next(r for r in regions["rows"] if r["key"] == "europe")
    assert europe["clubs"] == 1 and europe["paid"] == 1 and europe["responses"] == 1
    assert all(r["clubs"] == 0 for r in regions["rows"] if r["key"] != "europe")
    region = api.client.get("/api/v1/admin/dashboard/regions/europe", headers=ops).json()
    assert region["scope"]["region"] == "europe" and [c["key"] for c in region["countries"]] == ["ES"]
    assert api.client.get("/api/v1/admin/dashboard/regions/atlantis", headers=ops).status_code == 404
    empty = api.client.get("/api/v1/admin/dashboard/summary", params={"region": "north_america"}, headers=ops).json()
    assert empty["clubs"]["total"] == 0
    country = api.client.get("/api/v1/admin/dashboard/countries/es", headers=ops).json()
    assert country["region"] == "europe" and country["club_rows"][0]["club_id"] == club_id
    assert country["club_rows"][0]["plan_code"] == "pro" and country["club_rows"][0]["included_cards"] == 2000
    assert api.client.get("/api/v1/admin/dashboard/countries/1x", headers=ops).status_code == 422
    club = api.client.get(f"/api/v1/admin/dashboard/clubs/{club_id}", params=_real_range(), headers=ops).json()
    assert club["club"]["region"] == "europe" and club["members_count"] == 1 and club["competitions_count"] == 0
    assert club["feedback"][0]["rating"] == 5 and club["feedback"][0]["admin_note"] is None
    assert len(club["series"]) == 3
    with api.container.session() as session:
        access = session.scalars(sa.select(AuditLog).where(AuditLog.action == "platform_admin_access", AuditLog.club_id == uuid.UUID(club_id))).all()
    assert any(a.data["path"].endswith("/admin/dashboard/clubs/{club_id}") for a in access)
    missing = api.client.get("/api/v1/admin/dashboard/clubs/00000000-0000-0000-0000-000000000000", headers=ops)
    assert missing.json()["error"]["code"] == "club_not_found"
    bad = api.client.get("/api/v1/admin/dashboard/summary", params={"from": "2026-05-10", "to": "2026-05-01"}, headers=ops)
    assert bad.status_code == 422


def test_timeseries_and_rollup_match_live(api: Api, clock: FixedClock) -> None:
    clock.set(datetime.now(UTC))
    course_id, tee_id, _john, _ana = setup_card_course(api)
    _approved(api, course_id, tee_id)
    ops = hdr(OPS, platform=True)
    real = _real_range()
    live = api.client.get("/api/v1/admin/dashboard/timeseries", params={**real, "granularity": "day"}, headers=ops).json()
    assert sum(p["cards"] for p in live["points"]) == 1 and sum(p["new_clubs"] for p in live["points"]) == 1
    approvals = api.client.get(
        "/api/v1/admin/dashboard/timeseries", params={"from": clock.now().date().isoformat(), "to": clock.now().date().isoformat()}, headers=ops
    ).json()
    assert approvals["points"][0]["approved"] == 1
    monthly = api.client.get("/api/v1/admin/dashboard/timeseries", params={**real, "granularity": "month"}, headers=ops).json()
    assert monthly["granularity"] == "month" and sum(p["cards"] for p in monthly["points"]) == 1

    # Move the clock past the real "today" so it becomes a completed day, roll it up, and compare.
    real_day = datetime.now(UTC).date()
    clock.set(datetime.combine(real_day + timedelta(days=2), NOW.timetz()))
    before = api.client.get("/api/v1/admin/dashboard/summary", params=real, headers=ops).json()
    done = run_platform_rollup(container=api.container)
    assert done[-1] == (real_day + timedelta(days=1)).isoformat() and real_day.isoformat() in done
    run_platform_rollup(container=api.container)  # idempotent
    with api.container.session() as session:
        markers = session.scalars(sa.select(PlatformDailyStat).where(PlatformDailyStat.club_id.is_(None), PlatformDailyStat.day == real_day))
        assert [m.scans_created for m in markers] == [1]
        assert dash.rolled_up_days(session, real_day, real_day, real_day + timedelta(days=2)) == {real_day}
    after = api.client.get("/api/v1/admin/dashboard/summary", params=real, headers=ops).json()
    assert after["cards"]["in_range"] == before["cards"]["in_range"] == 1
    assert after["top_clubs"] == before["top_clubs"] and after["top_clubs"][0]["cards"] == 1


def test_admin_competition_drilldown_is_read_only_and_audited(api: Api, container: Container) -> None:
    course_id, tee_id, _john, _ana = setup_card_course(api)
    body = {"name": "Medal", "played_on": "2026-05-14", "course_id": course_id, "tee_ids": [tee_id], "format": "stroke"}
    comp = api.client.post("/api/v1/competitions", json=body, headers=api.h()).json()
    scan = api.scan(truth=truth_card([("John Smith", ["4"] * 9, None)]), competition_id=comp["id"]).json()
    assert api.client.post(f"/api/v1/scans/{scan['id']}/approve", json={}, headers=api.h()).status_code == 200
    support = _make_support(api, container)
    base = f"/api/v1/admin/clubs/{api.club_id}/competitions"
    listed = api.client.get(base, params={"status": "current"}, headers=support).json()
    assert [c["id"] for c in listed["items"]] == [comp["id"]] and listed["items"][0]["phase"] == "current"
    assert api.client.get(f"{base}/{comp['id']}", headers=support).json()["name"] == "Medal"
    board = api.client.get(f"{base}/{comp['id']}/leaderboard", params={"type": "scratch"}, headers=support).json()
    assert board["type"] == "scratch" and board["rows"][0]["gross"] == 36
    card = api.client.get(f"{base}/{comp['id']}/entries/{board['rows'][0]['round_id']}/scorecard", headers=support).json()
    assert card["golfer"]["display_name"] == "John Smith" and len(card["holes"]) == 9
    assert api.client.get("/api/v1/admin/clubs/00000000-0000-0000-0000-000000000000/competitions", headers=support).status_code == 404
    with container.session() as session:
        rows = session.scalars(sa.select(AuditLog).where(AuditLog.action == "platform_admin_access")).all()
    assert {r.data.get("role") for r in rows} == {"support"} and len(rows) == 4


def test_old_range_is_bounded_and_counts_nothing(api: Api) -> None:
    api.create_club()
    ops = hdr(OPS, platform=True)
    old = api.client.get("/api/v1/admin/dashboard/summary", params={"from": "1990-01-01", "to": "1990-12-31"}, headers=ops)
    assert old.status_code == 200, old.text
    assert old.json()["cards"]["in_range"] == 0 and old.json()["range"] == {"from": "1990-01-01", "to": "1990-12-31"}
    too_long = api.client.get("/api/v1/admin/dashboard/summary", params={"from": "1990-01-01", "to": "1992-12-31"}, headers=ops)
    assert too_long.status_code == 422


def test_support_reads_are_audited_and_rate_limited(api: Api, container: Container) -> None:
    api.create_club()
    support = _make_support(api, container)
    assert api.client.get("/api/v1/admin/feedback", headers=support).status_code == 200
    assert api.client.get("/api/v1/admin/feedback", headers=support).status_code == 200
    with container.session() as session:
        entries = session.scalars(sa.select(AuditLog).where(AuditLog.action == "platform_admin_access", AuditLog.club_id.is_(None))).all()
    assert [(e.data["path"], e.data["role"]) for e in entries] == [("/api/v1/admin/feedback", "support")]  # once per hour
    # PlatformStaffDep shares the per-user admin_user bucket with PlatformDep (shrunk here to keep the test fast).
    container.rate_limiter.policies["admin_user"] = Policy(capacity=1, refill_per_second=0.001)
    container.rate_limiter.reset()
    assert api.client.get("/api/v1/admin/dashboard/regions", headers=support).status_code == 200
    limited = api.client.get("/api/v1/admin/dashboard/regions", headers=support)
    assert limited.status_code == 429 and limited.json()["error"]["details"]["policy"] == "admin_user"

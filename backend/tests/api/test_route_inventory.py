"""The FastAPI route table must equal the API.md §14 inventory (copied verbatim)."""

from __future__ import annotations

from fastapi.routing import APIRoute

from app.main import create_app
from tests.conftest import make_settings

INVENTORY: set[tuple[str, str]] = {
    ("GET", "/api/v1/health"),
    ("GET", "/api/v1/health/ready"),
    ("GET", "/api/v1/meta/plans"),
    ("GET", "/api/v1/me"),
    ("PATCH", "/api/v1/me"),
    ("POST", "/api/v1/clubs"),
    ("GET", "/api/v1/clubs"),
    ("GET", "/api/v1/club"),
    ("PATCH", "/api/v1/club"),
    ("GET", "/api/v1/dashboard"),
    ("GET", "/api/v1/members"),
    ("PATCH", "/api/v1/members/{membership_id}"),
    ("DELETE", "/api/v1/members/{membership_id}"),
    ("GET", "/api/v1/invites"),
    ("POST", "/api/v1/invites"),
    ("DELETE", "/api/v1/invites/{invite_id}"),
    ("GET", "/api/v1/invites/lookup"),
    ("POST", "/api/v1/invites/accept"),
    ("POST", "/api/v1/uploads"),
    ("GET", "/api/v1/courses"),
    ("POST", "/api/v1/courses"),
    ("GET", "/api/v1/courses/{course_id}"),
    ("PATCH", "/api/v1/courses/{course_id}"),
    ("PUT", "/api/v1/courses/{course_id}/holes"),
    ("POST", "/api/v1/courses/{course_id}/tees"),
    ("PATCH", "/api/v1/courses/{course_id}/tees/{tee_id}"),
    ("DELETE", "/api/v1/courses/{course_id}/tees/{tee_id}"),
    ("GET", "/api/v1/courses/{course_id}/templates"),
    ("POST", "/api/v1/courses/{course_id}/templates"),
    ("POST", "/api/v1/courses/{course_id}/templates/auto-layout"),
    ("GET", "/api/v1/templates/{template_id}"),
    ("PUT", "/api/v1/templates/{template_id}"),
    ("POST", "/api/v1/templates/{template_id}/activate"),
    ("POST", "/api/v1/templates/{template_id}/clone"),
    ("DELETE", "/api/v1/templates/{template_id}"),
    ("POST", "/api/v1/scans"),
    ("GET", "/api/v1/scans"),
    ("GET", "/api/v1/scans/counts"),
    ("GET", "/api/v1/scans/{scan_id}"),
    ("PATCH", "/api/v1/scans/{scan_id}"),
    ("DELETE", "/api/v1/scans/{scan_id}"),
    ("PATCH", "/api/v1/scans/{scan_id}/cells"),
    ("PATCH", "/api/v1/scans/{scan_id}/players/{position}"),
    ("POST", "/api/v1/scans/{scan_id}/approve"),
    ("POST", "/api/v1/scans/{scan_id}/reject"),
    ("POST", "/api/v1/scans/{scan_id}/reprocess"),
    ("POST", "/api/v1/scans/{scan_id}/reopen"),
    ("GET", "/api/v1/golfers"),
    ("POST", "/api/v1/golfers"),
    ("GET", "/api/v1/golfers/match"),
    ("POST", "/api/v1/golfers/import"),
    ("GET", "/api/v1/golfers/{golfer_id}"),
    ("PATCH", "/api/v1/golfers/{golfer_id}"),
    ("POST", "/api/v1/golfers/{golfer_id}/aliases"),
    ("DELETE", "/api/v1/golfers/{golfer_id}/aliases/{alias_id}"),
    ("GET", "/api/v1/golfers/{golfer_id}/handicap-history"),
    ("POST", "/api/v1/golfers/{golfer_id}/handicap-history"),
    ("GET", "/api/v1/golfers/{golfer_id}/rounds"),
    ("GET", "/api/v1/golfers/{golfer_id}/export"),
    ("POST", "/api/v1/golfers/{golfer_id}/erase"),
    ("GET", "/api/v1/competitions"),
    ("POST", "/api/v1/competitions"),
    ("GET", "/api/v1/competitions/{competition_id}"),
    ("PATCH", "/api/v1/competitions/{competition_id}"),
    ("DELETE", "/api/v1/competitions/{competition_id}"),
    ("POST", "/api/v1/competitions/{competition_id}/close"),
    ("POST", "/api/v1/competitions/{competition_id}/reopen"),
    ("POST", "/api/v1/competitions/{competition_id}/publish"),
    ("GET", "/api/v1/competitions/{competition_id}/leaderboard"),
    ("GET", "/api/v1/competitions/{competition_id}/results.csv"),
    ("GET", "/api/v1/billing"),
    ("POST", "/api/v1/billing/checkout-session"),
    ("POST", "/api/v1/billing/portal-session"),
    ("POST", "/api/v1/billing/webhook"),
    ("GET", "/api/v1/usage/history"),
    ("GET", "/api/v1/exports/rounds.csv"),
    ("GET", "/api/v1/webhooks"),
    ("POST", "/api/v1/webhooks"),
    ("PATCH", "/api/v1/webhooks/{webhook_id}"),
    ("DELETE", "/api/v1/webhooks/{webhook_id}"),
    ("POST", "/api/v1/webhooks/{webhook_id}/rotate-secret"),
    ("POST", "/api/v1/webhooks/{webhook_id}/test"),
    ("GET", "/api/v1/webhooks/{webhook_id}/deliveries"),
    ("GET", "/api/v1/analytics/accuracy"),
    ("GET", "/api/v1/audit-log"),
    ("GET", "/api/v1/admin/clubs"),
    ("GET", "/api/v1/admin/clubs/{club_id}"),
    ("POST", "/api/v1/admin/clubs/{club_id}/extend-trial"),
    ("POST", "/api/v1/admin/clubs/{club_id}/grant-cards"),
    ("GET", "/api/v1/admin/accuracy"),
    ("GET", "/api/v1/admin/evaluation-dataset"),
    # §9 additions (ADR-0029)
    ("GET", "/api/v1/competitions/{competition_id}/entries/{round_id}/scorecard"),
    ("GET", "/api/v1/competitions/{competition_id}/shares"),
    ("POST", "/api/v1/competitions/{competition_id}/shares"),
    ("DELETE", "/api/v1/competitions/{competition_id}/shares/{share_id}"),
    # §15 platform dashboard (ADR-0027)
    ("GET", "/api/v1/admin/dashboard/summary"),
    ("GET", "/api/v1/admin/dashboard/timeseries"),
    ("GET", "/api/v1/admin/dashboard/regions"),
    ("GET", "/api/v1/admin/dashboard/regions/{region}"),
    ("GET", "/api/v1/admin/dashboard/countries/{country}"),
    ("GET", "/api/v1/admin/dashboard/clubs/{club_id}"),
    ("GET", "/api/v1/admin/clubs/{club_id}/competitions"),
    ("GET", "/api/v1/admin/clubs/{club_id}/competitions/{competition_id}"),
    ("GET", "/api/v1/admin/clubs/{club_id}/competitions/{competition_id}/leaderboard"),
    ("GET", "/api/v1/admin/clubs/{club_id}/competitions/{competition_id}/entries/{round_id}/scorecard"),
    # §16 feedback (ADR-0028)
    ("POST", "/api/v1/feedback"),
    ("GET", "/api/v1/feedback"),
    ("GET", "/api/v1/admin/feedback"),
    ("PATCH", "/api/v1/admin/feedback/{feedback_id}"),
    # §17 public (ADR-0029; app.api.public_routes.PUBLIC_ROUTES)
    ("GET", "/api/v1/public/leaderboards/{token}"),
}
LOCAL_BLOB: set[tuple[str, str]] = {
    ("PUT", "/api/v1/_local-blob/{blob_path}"),
    ("GET", "/api/v1/_local-blob/{blob_path}"),
}


def _routes(app: object) -> set[tuple[str, str]]:
    found: set[tuple[str, str]] = set()
    for route in app.routes:  # type: ignore[attr-defined]
        if isinstance(route, APIRoute):
            path = route.path.replace(":path}", "}")
            found.update((method, path) for method in route.methods if method != "HEAD")
    return {r for r in found if not r[1].endswith(("/openapi.json", "/docs", "/docs/oauth2-redirect"))}


def test_inventory_matches_api_md(client) -> None:  # type: ignore[no-untyped-def]
    assert _routes(client.app) == INVENTORY


def test_local_blob_routes_only_with_local_backend(tmp_path) -> None:  # type: ignore[no-untyped-def]
    from app.core.container import build_container

    container = build_container(make_settings(blob_backend="local", local_blob_dir=str(tmp_path)))
    app = create_app(container=container)
    assert _routes(app) == INVENTORY | LOCAL_BLOB
    container.engine.dispose()


def test_public_allow_list_matches_unauthenticated_routes(client) -> None:  # type: ignore[no-untyped-def]
    from app.api.deps import get_identity
    from app.api.public_routes import PUBLIC_ROUTES

    def deps(dependant):  # type: ignore[no-untyped-def]
        for dep in dependant.dependencies:
            yield dep.call
            yield from deps(dep)

    unauthenticated = {
        (method, route.path)
        for route in client.app.routes
        if isinstance(route, APIRoute) and get_identity not in set(deps(route.dependant))
        for method in route.methods
        if method != "HEAD" and not route.path.endswith(("/openapi.json", "/docs", "/docs/oauth2-redirect"))
    }
    assert unauthenticated == set(PUBLIC_ROUTES)

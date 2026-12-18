"""Members and invites (API.md §3)."""

from __future__ import annotations

from datetime import timedelta

from app.core.clock import FixedClock
from tests.conftest import ADMIN, OWNER, STAFF, Api, hdr


def _invite(api: Api, email: str, role: str = "staff", as_user: str = OWNER) -> tuple[int, dict]:  # type: ignore[type-arg]
    res = api.client.post("/api/v1/invites", json={"email": email, "role": role}, headers=api.h(as_user))
    return res.status_code, res.json()


def test_invite_lifecycle(api: Api, container) -> None:  # type: ignore[no-untyped-def]
    api.create_club()
    status, body = _invite(api, "New@Club.test")
    assert status == 201 and body["invite"]["email"] == "new@club.test"
    token = body["accept_url"].rsplit("/", 1)[1]
    assert container.email.sent[-1][0] == "new@club.test"
    lookup = api.client.get("/api/v1/invites/lookup", params={"token": token}).json()
    assert lookup["club_name"] == "Demo Golf Club" and lookup["role"] == "staff"
    assert len(api.client.get("/api/v1/invites", headers=api.h()).json()["items"]) == 1
    assert _invite(api, "third@club.test")[1]["error"]["code"] == "plan_limit_members"  # trial: 2 members incl. pending
    # Bound to the invited address: a leaked link is useless to anybody else (same 404 as an unknown token).
    stolen = api.client.post("/api/v1/invites/accept", json={"token": token}, headers=hdr("someone@else.test"))
    assert stolen.status_code == 404 and stolen.json()["error"]["code"] == "invite_invalid"
    accepted = api.client.post("/api/v1/invites/accept", json={"token": token}, headers=hdr("NEW@club.test"))
    assert accepted.status_code == 200 and accepted.json()["role"] == "staff"
    again = api.client.post("/api/v1/invites/accept", json={"token": token}, headers=hdr("new@club.test"))
    assert again.json()["error"]["code"] == "invite_already_accepted"
    other = api.client.post("/api/v1/invites/accept", json={"token": token}, headers=hdr("x@y.test"))
    assert other.json()["error"]["code"] == "invite_invalid"
    bad = api.client.get("/api/v1/invites/lookup", params={"token": "x" * 20})
    assert bad.status_code == 404 and bad.json()["error"]["code"] == "invite_invalid"


def test_invite_rules(api: Api, clock: FixedClock) -> None:
    api.create_club()
    api.upgrade("club")
    api.add_member(ADMIN, "admin")
    assert _invite(api, "boss@club.test", "owner", ADMIN)[1]["error"]["code"] == "forbidden_role"
    assert _invite(api, OWNER)[1]["error"]["code"] == "member_already_exists"
    status, body = _invite(api, "late@club.test")
    token = body["accept_url"].rsplit("/", 1)[1]
    clock.set(clock.now() + timedelta(days=8))
    assert api.client.get("/api/v1/invites/lookup", params={"token": token}).status_code == 410
    expired = api.client.post("/api/v1/invites/accept", json={"token": token}, headers=hdr("late@club.test"))
    assert expired.json()["error"]["code"] == "invite_expired"
    status, body = _invite(api, "revoked@club.test")
    invite_id = body["invite"]["id"]
    assert api.client.delete(f"/api/v1/invites/{invite_id}", headers=api.h()).status_code == 204
    assert api.client.delete(f"/api/v1/invites/{invite_id}", headers=api.h()).status_code == 204
    token = body["accept_url"].rsplit("/", 1)[1]
    assert api.client.post("/api/v1/invites/accept", json={"token": token}, headers=hdr("r@x.test")).status_code == 404
    status, body = _invite(api, "dup@club.test")
    token = body["accept_url"].rsplit("/", 1)[1]
    dup = api.client.post("/api/v1/invites/accept", json={"token": token}, headers=hdr(ADMIN))
    assert dup.json()["error"]["code"] == "invite_invalid"  # an existing member cannot redeem someone else's invite


def test_members_roles_and_last_owner(api: Api) -> None:
    api.create_club()
    api.upgrade("club")
    api.add_member(ADMIN, "admin")
    api.add_member(STAFF, "staff")
    members = {m["email"]: m for m in api.client.get("/api/v1/members", headers=api.h()).json()["items"]}
    owner_id, admin_id, staff_id = members[OWNER]["id"], members[ADMIN]["id"], members[STAFF]["id"]
    res = api.client.patch(f"/api/v1/members/{owner_id}", json={"role": "staff"}, headers=api.h())
    assert res.json()["error"]["code"] == "last_owner"
    assert api.client.patch(f"/api/v1/members/{staff_id}", json={"role": "owner"}, headers=api.h(ADMIN)).status_code == 403
    promoted = api.client.patch(f"/api/v1/members/{staff_id}", json={"role": "admin"}, headers=api.h(ADMIN))
    assert promoted.json()["role"] == "admin"
    assert api.client.delete(f"/api/v1/members/{owner_id}", headers=api.h()).json()["error"]["code"] == "last_owner"
    assert api.client.delete(f"/api/v1/members/{owner_id}", headers=api.h(ADMIN)).status_code == 403
    assert api.client.delete(f"/api/v1/members/{admin_id}", headers=api.h(ADMIN)).status_code == 204
    missing = api.client.delete(f"/api/v1/members/{admin_id}", headers=api.h())
    assert missing.status_code == 404 and missing.json()["error"]["details"]["resource"] == "membership"


def test_staff_may_remove_only_themselves(api: Api) -> None:
    api.create_club()
    api.upgrade("club")
    api.add_member(STAFF, "staff")
    api.add_member("other@club.test", "staff")
    members = {m["email"]: m["id"] for m in api.client.get("/api/v1/members", headers=api.h()).json()["items"]}
    assert api.client.delete(f"/api/v1/members/{members['other@club.test']}", headers=api.h(STAFF)).status_code == 403
    assert api.client.delete(f"/api/v1/members/{members[STAFF]}", headers=api.h(STAFF)).status_code == 204

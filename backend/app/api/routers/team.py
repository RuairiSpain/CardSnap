"""Members and invites (API.md §3)."""

from __future__ import annotations

import uuid
from typing import Any

from fastapi import APIRouter, Query, Response

from app.api.deps import AdminDep, ContainerDep, CurrentUserDep, InviteLimit, SessionDep, StaffDep, TokenLimit, service
from app.api.schemas.clubs import InviteAccept, InviteCreate, MemberPatch
from app.api.schemas.responses import InviteCreatedOut, InviteOut, Items, MemberOut, doc
from app.services.member_service import MemberService, accept_invite, lookup_invite

router = APIRouter(tags=["team"])


@router.get("/members", responses=doc(Items[MemberOut]))
def list_members(ctx: AdminDep, session: SessionDep, container: ContainerDep) -> dict[str, Any]:
    return {"items": service(MemberService, session, container, ctx).list_members()}


@router.patch("/members/{membership_id}", responses=doc(MemberOut))
def patch_member(membership_id: uuid.UUID, body: MemberPatch, ctx: AdminDep, session: SessionDep, container: ContainerDep) -> dict[str, Any]:
    return service(MemberService, session, container, ctx).change_role(membership_id, body.role)


# Staff may call this to leave the club themselves; removing anyone else requires admin (checked in the service).
@router.delete("/members/{membership_id}", status_code=204)
def delete_member(membership_id: uuid.UUID, ctx: StaffDep, session: SessionDep, container: ContainerDep) -> Response:
    service(MemberService, session, container, ctx).remove(membership_id)
    return Response(status_code=204)


@router.get("/invites", responses=doc(Items[InviteOut]))
def list_invites(ctx: AdminDep, session: SessionDep, container: ContainerDep) -> dict[str, Any]:
    return {"items": service(MemberService, session, container, ctx).list_invites()}


@router.post("/invites", status_code=201, dependencies=[InviteLimit], responses=doc(InviteCreatedOut, 201))
def create_invite(body: InviteCreate, ctx: AdminDep, session: SessionDep, container: ContainerDep) -> dict[str, Any]:
    return service(MemberService, session, container, ctx).create_invite(body.email, body.role)


@router.get("/invites/lookup", dependencies=[TokenLimit])
def invite_lookup(session: SessionDep, container: ContainerDep, token: str = Query(min_length=10, max_length=200)) -> dict[str, Any]:
    return lookup_invite(session, container, token)


@router.post("/invites/accept", dependencies=[TokenLimit])
def invite_accept(body: InviteAccept, current: CurrentUserDep, session: SessionDep, container: ContainerDep) -> dict[str, Any]:
    return accept_invite(session, container, current.user, body.token)


@router.delete("/invites/{invite_id}", status_code=204)
def revoke_invite(invite_id: uuid.UUID, ctx: AdminDep, session: SessionDep, container: ContainerDep) -> Response:
    service(MemberService, session, container, ctx).revoke_invite(invite_id)
    return Response(status_code=204)

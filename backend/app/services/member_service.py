"""Team: members and invites (API.md §3, SPEC FR-1.4/1.5).

Invite security (ADR-0025): 256-bit random tokens, only their SHA-256 is stored; 7-day expiry; revocable;
single-use (a conditional UPDATE ... WHERE accepted_at IS NULL claims the invite atomically); bound to the invited
e-mail address (the accepting account's verified token e-mail must match). Lookups and accepts are rate limited per
IP, and a wrong token, a revoked invite and another person's invite all answer the same 404 `invite_invalid`.
"""

from __future__ import annotations

import hashlib
import secrets
import uuid
from datetime import timedelta
from typing import Any

import sqlalchemy as sa
from sqlalchemy.orm import Session

from app.core import audit
from app.core.clock import ensure_utc, iso
from app.core.container import Container
from app.core.email_templates import invite_email
from app.core.errors import AppError
from app.db.models import Club, Invite, Membership, User
from app.db.repositories.platform import ClubRepository, UserRepository
from app.domain import pricing
from app.domain.enums import Locale, Role, role_at_least
from app.services.base import Service
from app.services.usage_service import UsageService
from app.services.views import invite_view, member_view

INVITE_TTL = timedelta(days=7)


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


class MemberService(Service):
    def _owners(self) -> int:
        return self.repo(Membership).count(Membership.role == Role.OWNER)

    def _users(self, memberships: list[Membership]) -> dict[uuid.UUID, User]:
        return UserRepository(self.session).by_ids([m.user_id for m in memberships])

    def list_members(self) -> list[dict[str, Any]]:
        memberships = self.repo(Membership).list(order_by=[Membership.created_at, Membership.id])
        users = self._users(memberships)
        return [member_view(m, users[m.user_id]) for m in memberships]

    def change_role(self, membership_id: uuid.UUID, role: Role) -> dict[str, Any]:
        membership = self.repo(Membership).require(membership_id, "membership")
        if Role.OWNER in (role, membership.role) and self.actor.role is not Role.OWNER:
            raise AppError("forbidden_role", "Only an owner may grant or revoke owner")
        if membership.role is Role.OWNER and role is not Role.OWNER and self._owners() <= 1:
            raise AppError("last_owner")
        previous = membership.role
        membership.role = role
        self.audit("member.role_changed", "membership", membership.id, {"from": previous.value, "to": role.value})
        self.session.flush()
        return member_view(membership, self._users([membership])[membership.user_id])

    def remove(self, membership_id: uuid.UUID) -> None:
        membership = self.repo(Membership).require(membership_id, "membership")
        is_self = membership.user_id == self.actor.user_id
        if not is_self and not role_at_least(self.actor.role, Role.ADMIN):
            raise AppError("forbidden_role", "Only admins may remove other members")
        if membership.role is Role.OWNER and self.actor.role is not Role.OWNER and not is_self:
            raise AppError("forbidden_role", "Only an owner may remove an owner")
        if membership.role is Role.OWNER and self._owners() <= 1:
            raise AppError("last_owner")
        self.audit("member.removed", "membership", membership.id, {"user_id": str(membership.user_id)})
        self.repo(Membership).delete(membership)
        self.session.flush()

    # --- invites --------------------------------------------------------------------------------

    def _pending(self) -> list[Invite]:
        return self.repo(Invite).list(
            Invite.accepted_at.is_(None),
            Invite.revoked_at.is_(None),
            Invite.expires_at > self.now(),
            order_by=[Invite.created_at.desc(), Invite.id],
        )

    def list_invites(self) -> list[dict[str, Any]]:
        return [invite_view(i) for i in self._pending()]

    def create_invite(self, email: str, role: Role) -> dict[str, Any]:
        email = email.strip().lower()
        if role is Role.OWNER and self.actor.role is not Role.OWNER:
            raise AppError("forbidden_role", "Only owners may invite an owner")
        usage = self.other(UsageService)
        plan = pricing.PLANS[usage.subscription().plan_code]
        members = self.repo(Membership).count()
        if plan.max_members is not None and members + len(self._pending()) >= plan.max_members:
            raise AppError("plan_limit_members", details={"plan_code": plan.code.value, "max_members": plan.max_members})
        existing = self.session.scalars(
            sa.select(Membership)
            .join(User, User.id == Membership.user_id)
            .where(Membership.club_id == self.club_id, sa.func.lower(User.email) == email)
        ).first()
        if existing is not None:
            raise AppError("member_already_exists")
        token = secrets.token_urlsafe(32)
        invite = self.repo(Invite).add(
            Invite(
                email=email,
                role=role,
                token_hash=hash_token(token),
                invited_by_user_id=self.actor.user_id,
                expires_at=self.now() + INVITE_TTL,
            )
        )
        self.session.flush()
        accept_url = f"{self.settings.app_base_url}/invite/{token}"
        club = usage.club()
        rendered = invite_email(Locale(club.default_locale), club.name, role.value, accept_url)
        self.container.email.send(email, rendered.subject, rendered.html, rendered.text)
        self.audit("invite.created", "invite", invite.id, {"email": email, "role": role.value})
        return {"invite": invite_view(invite), "accept_url": accept_url}

    def revoke_invite(self, invite_id: uuid.UUID) -> None:
        invite = self.repo(Invite).require(invite_id, "invite")
        if invite.revoked_at is None:
            invite.revoked_at = self.now()
            self.audit("invite.revoked", "invite", invite.id)
        self.session.flush()


def _invite_by_token(session: Session, token: str) -> Invite:
    invite = session.scalars(sa.select(Invite).where(Invite.token_hash == hash_token(token))).first()
    if invite is None or invite.revoked_at is not None:
        raise AppError("invite_invalid")
    return invite


def lookup_invite(session: Session, container: Container, token: str) -> dict[str, Any]:
    invite = _invite_by_token(session, token)
    if ensure_utc(invite.expires_at) <= container.clock.now():
        raise AppError("invite_expired")
    club = ClubRepository(session).by_id(invite.club_id)
    if club is None:
        raise AppError("invite_invalid")
    return {"club_name": club.name, "role": invite.role.value, "expires_at": iso(invite.expires_at)}


def invite_matches_user(invite: Invite, user: User) -> bool:
    return invite.email.strip().lower() == (user.email or "").strip().lower()


def accept_invite(session: Session, container: Container, user: User, token: str) -> dict[str, Any]:
    invite = _invite_by_token(session, token)
    if not invite_matches_user(invite, user):
        # Same answer as an unknown token: a leaked link is useless to anyone but the invitee.
        raise AppError("invite_invalid")
    if invite.accepted_at is not None:
        raise AppError("invite_already_accepted")
    now = container.clock.now()
    if ensure_utc(invite.expires_at) <= now:
        raise AppError("invite_expired")
    clubs = ClubRepository(session)
    club: Club | None = clubs.by_id(invite.club_id)
    if club is None:
        raise AppError("invite_invalid")
    if clubs.membership(club.id, user.id) is not None:
        raise AppError("member_already_exists")
    claimed = session.execute(
        sa.update(Invite)
        .where(Invite.id == invite.id, Invite.accepted_at.is_(None), Invite.revoked_at.is_(None))
        .values(accepted_at=now, accepted_by_user_id=user.id)
        .execution_options(synchronize_session=False)
    )
    if getattr(claimed, "rowcount", 0) != 1:
        raise AppError("invite_already_accepted")
    session.expire(invite, ["accepted_at", "accepted_by_user_id"])
    session.add(Membership(club_id=club.id, user_id=user.id, role=invite.role))
    audit.record(
        session,
        action="invite.accepted",
        entity_type="invite",
        entity_id=invite.id,
        club_id=club.id,
        user_id=user.id,
        data={"role": invite.role.value},
    )
    session.flush()
    return {"club_id": str(club.id), "role": invite.role.value}

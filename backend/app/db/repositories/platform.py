"""Platform-wide (non-tenant) data access: users, clubs, memberships of a user, Stripe events."""

from __future__ import annotations

import uuid
from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.orm import Session

from app.db.models import Club, Membership, StripeEvent, Subscription, User


class UserRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def by_subject(self, subject: str) -> User | None:
        return self.session.scalars(sa.select(User).where(User.external_subject == subject)).first()

    def by_id(self, user_id: uuid.UUID) -> User | None:
        return self.session.get(User, user_id)

    def by_ids(self, ids: Sequence[uuid.UUID]) -> dict[uuid.UUID, User]:
        if not ids:
            return {}
        return {u.id: u for u in self.session.scalars(sa.select(User).where(User.id.in_(set(ids))))}

    def add(self, user: User) -> User:
        self.session.add(user)
        return user


class ClubRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def by_id(self, club_id: uuid.UUID) -> Club | None:
        club = self.session.get(Club, club_id)
        return club if club is not None and club.deleted_at is None else None

    def slug_exists(self, slug: str) -> bool:
        return self.session.scalars(sa.select(Club.id).where(Club.slug == slug)).first() is not None

    def memberships_of(self, user_id: uuid.UUID) -> list[tuple[Membership, Club, Subscription | None]]:
        stmt = (
            sa.select(Membership, Club, Subscription)
            .join(Club, Club.id == Membership.club_id)
            .outerjoin(Subscription, Subscription.club_id == Club.id)
            .where(Membership.user_id == user_id, Club.deleted_at.is_(None))
            .order_by(Club.name, Club.id)
        )
        return [(m, c, s) for m, c, s in self.session.execute(stmt).all()]

    def membership(self, club_id: uuid.UUID, user_id: uuid.UUID) -> Membership | None:
        stmt = sa.select(Membership).where(Membership.club_id == club_id, Membership.user_id == user_id)
        return self.session.scalars(stmt).first()

    def search(self, q: str | None, offset: int, limit: int) -> list[Club]:
        stmt = sa.select(Club).where(Club.deleted_at.is_(None))
        if q:
            stmt = stmt.where(Club.name.ilike(f"%{q}%"))
        return list(self.session.scalars(stmt.order_by(Club.name, Club.id).offset(offset).limit(limit)))

    def members_count(self, club_id: uuid.UUID) -> int:
        stmt = sa.select(sa.func.count()).select_from(Membership).where(Membership.club_id == club_id)
        return int(self.session.execute(stmt).scalar_one())

    def subscription_by_customer(self, customer_id: str) -> Subscription | None:
        return self.session.scalars(sa.select(Subscription).where(Subscription.stripe_customer_id == customer_id)).first()

    def subscription_by_stripe_id(self, subscription_id: str) -> Subscription | None:
        stmt = sa.select(Subscription).where(Subscription.stripe_subscription_id == subscription_id)
        return self.session.scalars(stmt).first()

    def subscription_of(self, club_id: uuid.UUID) -> Subscription | None:
        return self.session.scalars(sa.select(Subscription).where(Subscription.club_id == club_id)).first()


class StripeEventRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def get(self, event_id: str) -> StripeEvent | None:
        return self.session.get(StripeEvent, event_id)

    def add(self, event: StripeEvent) -> StripeEvent:
        self.session.add(event)
        return event

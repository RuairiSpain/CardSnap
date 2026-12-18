"""Club feedback and satisfaction (SPEC §3.13, API.md §16, ADR-0028).

Club side: staff submit CSAT (1-5), an optional NPS answer (0-10), a category and a plain-text comment; staff see their
own submissions, club admins see the club's. The platform admin note is internal and never shown to the club.
Platform side: a filterable, paginated inbox across clubs plus status triage (audited).
"""

from __future__ import annotations

import uuid
from datetime import UTC, date, datetime, time, timedelta
from typing import Any

import sqlalchemy as sa
from sqlalchemy.orm import Session

from app.core.clock import iso
from app.core.errors import AppError, not_found
from app.db.models import Club, Feedback, Scan
from app.domain import feedback as rules
from app.domain import regions
from app.domain.enums import DONE_STATUSES, FeedbackCategory, FeedbackStatus, Locale, Role, role_at_least
from app.domain.regions import Region
from app.core import audit
from app.services.base import Service
from app.services.pagination import Page, decode_cursor, encode_cursor


def _validation(field: str, message: str) -> AppError:
    return AppError("validation_error", details={"errors": [{"loc": ["body", field], "type": "value_error", "msg": message}]})


def feedback_view(item: Feedback) -> dict[str, Any]:
    return {
        "id": str(item.id),
        "club_id": str(item.club_id),
        "user_id": str(item.user_id),
        "rating": item.rating,
        "nps": item.nps,
        "category": item.category.value,
        "comment": item.comment,
        "route": item.route,
        "app_version": item.app_version,
        "locale": item.locale.value if item.locale else None,
        "status": item.status.value,
        "created_at": iso(item.created_at),
        "updated_at": iso(item.updated_at),
    }


def admin_feedback_view(item: Feedback, club: Club | None) -> dict[str, Any]:
    country = club.country.upper() if club else None
    return {
        **feedback_view(item),
        "admin_note": item.admin_note,
        "club_name": club.name if club else None,
        "country": country,
        "region": regions.region_of(country).value,
    }


class FeedbackService(Service):
    def create(self, data: dict[str, Any]) -> dict[str, Any]:
        try:
            rating = rules.validate_rating(int(data["rating"]))
            nps = rules.validate_nps(data.get("nps"))
            comment = rules.clean_text(data.get("comment"), rules.COMMENT_MAX)
        except rules.FeedbackError as exc:
            raise _validation(exc.field, str(exc)) from exc
        locale = data.get("locale")
        item = self.repo(Feedback).add(
            Feedback(
                id=uuid.uuid4(),
                user_id=self.actor.user_id,
                rating=rating,
                nps=nps,
                category=FeedbackCategory(data["category"]),
                comment=comment,
                route=rules.clean_route(data.get("route")),
                app_version=rules.clean_app_version(data.get("app_version")),
                locale=Locale(locale) if locale else None,
                status=FeedbackStatus.NEW,
            )
        )
        self.session.flush()
        self.audit("feedback.created", "feedback", item.id, {"rating": rating, "category": item.category.value})
        return feedback_view(item)

    def list(self, limit: int, cursor: str | None) -> dict[str, Any]:
        stmt = self.repo(Feedback).select()
        if not role_at_least(self.actor.role, Role.ADMIN):
            stmt = stmt.where(Feedback.user_id == self.actor.user_id)
        offset = decode_cursor(cursor)
        rows = list(self.session.scalars(stmt.order_by(Feedback.created_at.desc(), Feedback.id).offset(offset).limit(limit + 1)))
        return {
            "items": [feedback_view(r) for r in rows[:limit]],
            "next_cursor": encode_cursor(offset + limit) if len(rows) > limit else None,
            "prompt": self.prompt_state(),
        }

    def prompt_state(self) -> dict[str, Any]:
        """Inputs for the client's gentle prompt rule (frontend src/lib/feedbackPrompt.ts)."""
        user_id = self.actor.user_id
        approved = self.repo(Scan).count(
            Scan.status.in_(DONE_STATUSES), sa.or_(Scan.uploaded_by_user_id == user_id, Scan.reviewed_by_user_id == user_id)
        )
        last = self.session.execute(sa.select(sa.func.max(Feedback.created_at)).where(Feedback.user_id == user_id)).scalar_one()
        return {"approved_scans": approved, "last_submitted_at": iso(last) if last else None}


# --- platform inbox -----------------------------------------------------------------------------


def _region_criteria(region: Region) -> sa.ColumnElement[bool]:
    if region is Region.OTHER:
        return sa.func.upper(Club.country).not_in(list(regions.COUNTRY_REGION))
    return sa.func.upper(Club.country).in_(list(regions.countries_in(region)))


def admin_list(
    session: Session,
    *,
    region: Region | None,
    country: str | None,
    club_id: uuid.UUID | None,
    rating: int | None,
    category: FeedbackCategory | None,
    status: FeedbackStatus | None,
    date_from: date | None,
    date_to: date | None,
    limit: int,
    cursor: str | None,
) -> Page[dict[str, Any]]:
    stmt = sa.select(Feedback, Club).join(Club, Club.id == Feedback.club_id)
    if region is not None:
        stmt = stmt.where(_region_criteria(region))
    if country:
        stmt = stmt.where(sa.func.upper(Club.country) == regions.normalize_country(country))
    if club_id is not None:
        stmt = stmt.where(Feedback.club_id == club_id)
    if rating is not None:
        stmt = stmt.where(Feedback.rating == rating)
    if category is not None:
        stmt = stmt.where(Feedback.category == category)
    if status is not None:
        stmt = stmt.where(Feedback.status == status)
    if date_from is not None:
        stmt = stmt.where(Feedback.created_at >= datetime.combine(date_from, time.min, UTC))
    if date_to is not None:
        stmt = stmt.where(Feedback.created_at < datetime.combine(date_to + timedelta(days=1), time.min, UTC))
    offset = decode_cursor(cursor)
    rows = session.execute(stmt.order_by(Feedback.created_at.desc(), Feedback.id).offset(offset).limit(limit + 1)).all()
    items = [admin_feedback_view(item, club) for item, club in rows[:limit]]
    return Page(items, encode_cursor(offset + limit) if len(rows) > limit else None)


def admin_patch(session: Session, user_id: uuid.UUID, feedback_id: uuid.UUID, changes: dict[str, Any]) -> dict[str, Any]:
    item = session.get(Feedback, feedback_id)
    if item is None:
        raise not_found("feedback")
    data: dict[str, Any] = {}
    new_status = changes.get("status")
    if new_status is not None:
        target = FeedbackStatus(new_status)
        if not rules.transition_allowed(item.status, target):
            raise _validation("status", f"cannot move from {item.status.value} to {target.value}")
        if target is not item.status:
            data["status"] = {"from": item.status.value, "to": target.value}
            item.status = target
    if "admin_note" in changes:
        try:
            note = rules.clean_text(changes["admin_note"], rules.ADMIN_NOTE_MAX)
        except rules.FeedbackError as exc:
            raise _validation("admin_note", str(exc)) from exc
        if note != item.admin_note:
            data["admin_note_changed"] = True
            item.admin_note = note
    session.flush()
    if data:
        audit.record(
            session, action="feedback.triaged", entity_type="feedback", entity_id=item.id, club_id=item.club_id, user_id=user_id, data=data
        )
    return admin_feedback_view(item, session.get(Club, item.club_id))

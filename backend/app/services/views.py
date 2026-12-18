"""Presenters: ORM rows -> JSON shapes of API.md. Shared by routers, webhooks and exports."""

from __future__ import annotations

import uuid
from collections.abc import Iterable, Sequence
from datetime import date, datetime, timedelta
from decimal import Decimal
from typing import Any

from app.core.clock import iso
from app.db.models import (
    AuditLog,
    Club,
    Competition,
    CompetitionDivision,
    Course,
    CourseHole,
    Golfer,
    GolferAlias,
    HandicapHistory,
    Invite,
    Membership,
    Round,
    Scan,
    ScanCell,
    ScanPlayer,
    Subscription,
    Tee,
    TeeHole,
    Template,
    User,
    WebhookDelivery,
    WebhookEndpoint,
)
from app.domain.confidence import min_band
from app.domain.enums import CellKind, ConfidenceBand, SubscriptionStatus
from app.services.ports import BlobStore

JSON = dict[str, Any]


def sid(value: uuid.UUID | None) -> str | None:
    return str(value) if value is not None else None


def dec(value: Decimal | None) -> float | None:
    return float(value) if value is not None else None


def day(value: date | None) -> str | None:
    return value.isoformat() if value is not None else None


def enum_value(value: Any) -> Any:
    return getattr(value, "value", value)


# --- clubs / members --------------------------------------------------------------------------


def club_view(club: Club, subscription: Subscription | None) -> JSON:
    return {
        "id": str(club.id),
        "name": club.name,
        "slug": club.slug,
        "country": club.country,
        "timezone": club.timezone,
        "settings": {
            "default_locale": enum_value(club.default_locale),
            "units": enum_value(club.units),
            "currency": enum_value(club.currency),
            "auto_approve_enabled": club.auto_approve_enabled,
            "retention_days": club.retention_days,
            "default_allowance_pct": club.default_allowance_pct,
            "card_handicap_meaning": enum_value(club.card_handicap_meaning),
            "monthly_card_cap": club.monthly_card_cap,
        },
        "plan_code": enum_value(subscription.plan_code) if subscription else "trial",
        "subscription_status": enum_value(subscription.status) if subscription else SubscriptionStatus.TRIALING.value,
        "created_at": iso(club.created_at),
    }


def club_summary_view(membership: Membership, club: Club, subscription: Subscription | None) -> JSON:
    return {
        "id": str(club.id),
        "name": club.name,
        "role": enum_value(membership.role),
        "plan_code": enum_value(subscription.plan_code) if subscription else "trial",
        "subscription_status": enum_value(subscription.status) if subscription else "trialing",
    }


def me_view(
    user: User,
    memberships: Iterable[tuple[Membership, Club, Subscription | None]],
    is_platform_admin: bool,
    platform_role: str | None = None,
) -> JSON:
    return {
        "id": str(user.id),
        "email": user.email,
        "display_name": user.display_name,
        "locale": enum_value(user.locale),
        "is_platform_admin": is_platform_admin,
        "platform_role": platform_role if platform_role is not None else ("admin" if is_platform_admin else None),
        "memberships": [
            {"club_id": str(c.id), "club_name": c.name, "role": enum_value(m.role)} for m, c, _ in memberships
        ],
    }


def member_view(membership: Membership, user: User) -> JSON:
    return {
        "id": str(membership.id),
        "user_id": str(user.id),
        "email": user.email,
        "display_name": user.display_name,
        "role": enum_value(membership.role),
        "created_at": iso(membership.created_at),
    }


def invite_view(invite: Invite) -> JSON:
    return {
        "id": str(invite.id),
        "email": invite.email,
        "role": enum_value(invite.role),
        "invited_by_user_id": str(invite.invited_by_user_id),
        "expires_at": iso(invite.expires_at),
        "created_at": iso(invite.created_at),
    }


# --- courses / tees / templates ---------------------------------------------------------------


def tee_view(tee: Tee, tee_holes: Sequence[TeeHole], course_holes: Sequence[CourseHole]) -> JSON:
    by_number = {h.number: h for h in tee_holes}
    holes: list[JSON] = []
    par_total = 0
    length_total = 0
    for ch in sorted(course_holes, key=lambda h: h.number):
        th = by_number.get(ch.number)
        par = th.par_override if th and th.par_override is not None else ch.par
        si = th.stroke_index_override if th and th.stroke_index_override is not None else ch.stroke_index
        length = th.length if th else 0
        par_total += par
        length_total += length
        holes.append(
            {
                "number": ch.number,
                "length": length,
                "par_override": th.par_override if th else None,
                "stroke_index_override": th.stroke_index_override if th else None,
                "par": par,
                "stroke_index": si,
            }
        )
    return {
        "id": str(tee.id),
        "course_id": str(tee.course_id),
        "name": tee.name,
        "colour": tee.colour,
        "gender": enum_value(tee.gender),
        "course_rating": dec(tee.course_rating),
        "slope_rating": tee.slope_rating,
        "front9_course_rating": dec(tee.front9_course_rating),
        "front9_slope_rating": tee.front9_slope_rating,
        "back9_course_rating": dec(tee.back9_course_rating),
        "back9_slope_rating": tee.back9_slope_rating,
        "length_unit": enum_value(tee.length_unit),
        "par": par_total,
        "total_length": length_total,
        "sort_order": tee.sort_order,
        "holes": holes,
    }


def course_view(
    course: Course,
    holes: Sequence[CourseHole],
    tees: Sequence[tuple[Tee, Sequence[TeeHole]]],
    active_template_id: uuid.UUID | None,
) -> JSON:
    return {
        "id": str(course.id),
        "name": course.name,
        "holes_count": course.holes_count,
        "archived": course.archived_at is not None,
        "holes": [{"number": h.number, "par": h.par, "stroke_index": h.stroke_index} for h in sorted(holes, key=lambda h: h.number)],
        "tees": [tee_view(t, th, holes) for t, th in sorted(tees, key=lambda x: (x[0].sort_order, x[0].name))],
        "active_template_id": sid(active_template_id),
        "created_at": iso(course.created_at),
        "updated_at": iso(course.updated_at),
    }


def image_view(blobs: BlobStore, path: str, width: int | None, height: int | None, now: datetime, ttl: timedelta) -> JSON:
    return {
        "url": blobs.create_read_url(path, ttl),
        "width": width,
        "height": height,
        "expires_at": iso(now + ttl),
    }


def template_view(template: Template, blobs: BlobStore, now: datetime, ttl: timedelta, *, definition: bool = True) -> JSON:
    data: JSON = {
        "id": str(template.id),
        "course_id": str(template.course_id),
        "version": template.version,
        "status": enum_value(template.status),
        "source": enum_value(template.source),
        "reference_image": image_view(
            blobs, template.reference_blob_path, template.reference_width, template.reference_height, now, ttl
        ),
        "created_by_user_id": sid(template.created_by_user_id),
        "created_at": iso(template.created_at),
        "activated_at": iso(template.activated_at),
    }
    if definition:
        data["definition"] = template.definition
    return data


# --- scans ------------------------------------------------------------------------------------


def scan_summary_view(
    scan: Scan,
    *,
    course_name: str | None,
    competition_name: str | None,
    players: Sequence[ScanPlayer],
    bands: Sequence[ConfidenceBand],
    blobs: BlobStore,
    ttl: timedelta,
) -> JSON:
    band = min_band(bands)
    return {
        "id": str(scan.id),
        "status": enum_value(scan.status),
        "course_id": sid(scan.course_id),
        "course_name": course_name,
        "competition_id": sid(scan.competition_id),
        "competition_name": competition_name,
        "played_on": day(scan.played_on),
        "player_count": len(players),
        "player_names": [p.name_text or "?" for p in sorted(players, key=lambda p: p.position)],
        "min_band": band.value if band else None,
        "warning_codes": sorted({w["code"] for w in scan.warnings or []}),
        "thumbnail_url": None if scan.image_deleted_at else blobs.create_read_url(scan.blob_path, ttl),
        "uploaded_by_user_id": str(scan.uploaded_by_user_id),
        "created_at": iso(scan.created_at),
        "updated_at": iso(scan.updated_at),
    }


def golfer_brief(golfer: Golfer | None) -> JSON | None:
    if golfer is None:
        return None
    return {
        "id": str(golfer.id),
        "display_name": golfer.display_name,
        "handicap_index": dec(golfer.handicap_index),
        "membership_number": golfer.membership_number,
    }


def scan_player_view(player: ScanPlayer, golfer: Golfer | None, name_cell_id: uuid.UUID | None) -> JSON:
    computed = player.computed or {}
    return {
        "position": player.position,
        "name_cell_id": sid(name_cell_id),
        "name_text": player.name_text,
        "golfer_id": sid(player.golfer_id),
        "golfer": golfer_brief(golfer),
        "golfer_candidates": list(player.golfer_candidates or [])[:5],
        "tee_id": sid(player.tee_id),
        "status": enum_value(player.status),
        "handicap_index": dec(player.handicap_index),
        "course_handicap": player.course_handicap,
        "playing_handicap": player.playing_handicap,
        "handicap_source": enum_value(player.handicap_source),
        "holes": computed.get("holes", []),
        "totals": computed.get("totals", {}),
        "gross_total": player.gross_total,
        "net_total": player.net_total,
        "points_total": player.points_total,
        "par_bogey_total": player.par_bogey_total,
        "adjusted_gross_score": player.adjusted_gross_score,
        "score_differential": dec(player.score_differential),
        "reconciles": player.reconciles,
        "reconciliation_issues": computed.get("reconciliation_issues", []),
        "override_reason": player.override_reason,
        "marker_signed": player.marker_signed,
        "player_signed": player.player_signed,
    }


def scan_cell_view(cell: ScanCell) -> JSON:
    return {
        "id": str(cell.id),
        "player_position": cell.player_position,
        "kind": enum_value(cell.kind),
        "hole_number": cell.hole_number,
        "value": cell.value,
        "original_value": cell.original_value,
        "ocr_value": cell.ocr_value,
        "vision_value": cell.vision_value,
        "confidence": cell.confidence,
        "band": enum_value(cell.band),
        "signals": cell.signals,
        "polygon": cell.polygon,
        "corrected": cell.corrected,
    }


def scan_detail_view(
    scan: Scan,
    *,
    template: Template | None,
    players: Sequence[ScanPlayer],
    cells: Sequence[ScanCell],
    golfers: dict[uuid.UUID, Golfer],
    blobs: BlobStore,
    now: datetime,
    ttl: timedelta,
) -> JSON:
    name_cells = {c.player_position: c.id for c in cells if c.kind is CellKind.NAME}
    image = None
    if scan.image_deleted_at is None:
        image = image_view(blobs, scan.blob_path, scan.image_width, scan.image_height, now, ttl)
    return {
        "id": str(scan.id),
        "status": enum_value(scan.status),
        "course_id": sid(scan.course_id),
        "tee_id": sid(scan.tee_id),
        "competition_id": sid(scan.competition_id),
        "template_id": sid(scan.template_id),
        "template_version": template.version if template else None,
        "template_status": enum_value(template.status) if template else None,
        "played_on": day(scan.played_on),
        "score_mode": enum_value(scan.score_mode),
        "holes_played": scan.holes_played,
        "nine": enum_value(scan.nine),
        "image": image,
        "quality": scan.quality,
        "warnings": list(scan.warnings or []),
        "duplicate_of_scan_id": sid(scan.duplicate_of_scan_id),
        "players": [
            scan_player_view(p, golfers.get(p.golfer_id) if p.golfer_id else None, name_cells.get(p.position))
            for p in sorted(players, key=lambda p: p.position)
        ],
        "cells": [scan_cell_view(c) for c in sorted(cells, key=_cell_order)],
        "rejected_reason": enum_value(scan.rejected_reason),
        "error_code": scan.error_code,
        "uploaded_by_user_id": str(scan.uploaded_by_user_id),
        "reviewed_by_user_id": sid(scan.reviewed_by_user_id),
        "approved_at": iso(scan.approved_at),
        "created_at": iso(scan.created_at),
        "updated_at": iso(scan.updated_at),
        "image_deleted": scan.image_deleted_at is not None,
    }


def _cell_order(cell: ScanCell) -> tuple[int, int, str, str]:
    return (cell.player_position or 0, cell.hole_number or 0, enum_value(cell.kind), cell.field_key or "")


# --- golfers / rounds -------------------------------------------------------------------------


def alias_view(alias: GolferAlias) -> JSON:
    return {"id": str(alias.id), "alias": alias.alias, "source": enum_value(alias.source), "created_at": iso(alias.created_at)}


def golfer_view(golfer: Golfer, aliases: Sequence[GolferAlias] = ()) -> JSON:
    return {
        "id": str(golfer.id),
        "display_name": golfer.display_name,
        "first_name": golfer.first_name,
        "last_name": golfer.last_name,
        "membership_number": golfer.membership_number,
        "gender": enum_value(golfer.gender),
        "handicap_index": dec(golfer.handicap_index),
        "home_club_name": golfer.home_club_name,
        "email": golfer.email,
        "active": golfer.active,
        "erased": golfer.erased_at is not None,
        "aliases": [alias_view(a) for a in sorted(aliases, key=lambda a: (a.created_at, a.id))],
        "created_at": iso(golfer.created_at),
        "updated_at": iso(golfer.updated_at),
    }


def history_view(entry: HandicapHistory) -> JSON:
    return {
        "id": str(entry.id),
        "handicap_index": dec(entry.handicap_index),
        "effective_date": day(entry.effective_date),
        "source": enum_value(entry.source),
        "note": entry.note,
        "created_at": iso(entry.created_at),
    }


def round_view(rnd: Round, *, golfer_name: str, course_name: str, tee_name: str) -> JSON:
    return {
        "id": str(rnd.id),
        "golfer_id": str(rnd.golfer_id),
        "golfer_display_name": golfer_name,
        "scan_id": str(rnd.scan_id),
        "competition_id": sid(rnd.competition_id),
        "course_id": str(rnd.course_id),
        "course_name": course_name,
        "tee_id": str(rnd.tee_id),
        "tee_name": tee_name,
        "played_on": day(rnd.played_on),
        "holes_played": rnd.holes_played,
        "nine": enum_value(rnd.nine),
        "status": enum_value(rnd.status),
        "handicap_index": dec(rnd.handicap_index),
        "course_handicap": rnd.course_handicap,
        "playing_handicap": rnd.playing_handicap,
        "allowance_pct": rnd.allowance_pct,
        "gross_total": rnd.gross_total,
        "net_total": rnd.net_total,
        "stableford_points": rnd.stableford_points,
        "par_bogey_total": rnd.par_bogey_total,
        "adjusted_gross_score": rnd.adjusted_gross_score,
        "score_differential": dec(rnd.score_differential),
        "pcc": rnd.pcc,
        "hole_scores": list(rnd.hole_scores or []),
        "created_at": iso(rnd.created_at),
    }


# --- competitions -----------------------------------------------------------------------------


def division_view(division: CompetitionDivision) -> JSON:
    return {
        "id": str(division.id),
        "name": division.name,
        "min_handicap_index": dec(division.min_handicap_index),
        "max_handicap_index": dec(division.max_handicap_index),
        "sort_order": division.sort_order,
    }


def competition_view(
    comp: Competition,
    tee_ids: Sequence[uuid.UUID],
    divisions: Sequence[CompetitionDivision],
    entries_count: int,
    pending_scans_count: int,
) -> JSON:
    return {
        "id": str(comp.id),
        "name": comp.name,
        "played_on": day(comp.played_on),
        "course_id": str(comp.course_id),
        "tee_ids": [str(t) for t in tee_ids],
        "format": enum_value(comp.format),
        "scoring_basis": enum_value(comp.scoring_basis),
        "allowance_pct": comp.allowance_pct,
        "holes": comp.holes,
        "nine": enum_value(comp.nine),
        "pcc": comp.pcc,
        "status": enum_value(comp.status),
        "divisions": [division_view(d) for d in sorted(divisions, key=lambda d: (d.sort_order, d.id))],
        "entries_count": entries_count,
        "pending_scans_count": pending_scans_count,
        "created_at": iso(comp.created_at),
        "updated_at": iso(comp.updated_at),
        "published_at": iso(comp.published_at),
    }


def competition_summary_view(comp: Competition, entries_count: int) -> JSON:
    return {
        "id": str(comp.id),
        "name": comp.name,
        "played_on": day(comp.played_on),
        "format": enum_value(comp.format),
        "status": enum_value(comp.status),
        "entries_count": entries_count,
    }


# --- integrations / audit ---------------------------------------------------------------------


def webhook_endpoint_view(endpoint: WebhookEndpoint) -> JSON:
    return {
        "id": str(endpoint.id),
        "url": endpoint.url,
        "events": list(endpoint.events or []),
        "active": endpoint.active,
        "created_at": iso(endpoint.created_at),
        "last_success_at": iso(endpoint.last_success_at),
        "last_failure_at": iso(endpoint.last_failure_at),
        "failure_count": endpoint.failure_count,
    }


def delivery_view(delivery: WebhookDelivery) -> JSON:
    return {
        "id": str(delivery.id),
        "event_type": enum_value(delivery.event_type),
        "status": enum_value(delivery.status),
        "attempts": delivery.attempts,
        "last_status_code": delivery.last_status_code,
        "created_at": iso(delivery.created_at),
        "next_attempt_at": iso(delivery.next_attempt_at),
    }


def audit_view(entry: AuditLog, user_email: str | None) -> JSON:
    return {
        "id": str(entry.id),
        "created_at": iso(entry.created_at),
        "user_id": sid(entry.user_id),
        "user_email": user_email,
        "action": entry.action,
        "entity_type": entry.entity_type,
        "entity_id": sid(entry.entity_id),
        "data": entry.data or {},
    }

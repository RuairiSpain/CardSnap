"""SQLAlchemy 2.0 models (DATA_MODEL.md). No cascades: deletions are explicit in services."""

from __future__ import annotations

import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Any

import sqlalchemy as sa
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, UTCDateTime, created_at_col, enum_type, updated_at_col, uuid_pk
from app.domain.enums import (
    AliasSource,
    BillingInterval,
    CardHandicapMeaning,
    CellKind,
    CompetitionFormat,
    CompetitionStatus,
    ConfidenceBand,
    Currency,
    FeedbackCategory,
    FeedbackStatus,
    Gender,
    HandicapHistorySource,
    HandicapSource,
    Locale,
    Nine,
    PlanCode,
    PlayerStatus,
    RejectReason,
    Role,
    ScanStatus,
    ScoreMode,
    ScoringBasis,
    SubscriptionStatus,
    TeeGender,
    TemplateSource,
    TemplateStatus,
    Units,
    UploadPurpose,
    UsageEventKind,
    WebhookDeliveryStatus,
    WebhookEventType,
)

Uuid = sa.Uuid(as_uuid=True)
Dec41 = sa.Numeric(4, 1, asdecimal=True)


def fk(table: str) -> sa.ForeignKey:
    return sa.ForeignKey(f"{table}.id", ondelete="NO ACTION")


def club_fk() -> Any:
    return mapped_column(Uuid, fk("clubs"), nullable=False)


def not_null_where(column: str) -> dict[str, Any]:
    clause = sa.text(f"{column} IS NOT NULL")
    return {"sqlite_where": clause, "mssql_where": clause}


# --- 1. Identity and tenancy -------------------------------------------------------------------


class User(Base):
    __tablename__ = "users"
    __table_args__ = (
        sa.UniqueConstraint("external_subject"),
        sa.Index("ix_users_email", "email"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    external_subject: Mapped[str] = mapped_column(sa.Unicode(200), nullable=False)
    email: Mapped[str] = mapped_column(sa.Unicode(320), nullable=False)
    display_name: Mapped[str] = mapped_column(sa.Unicode(120), nullable=False)
    locale: Mapped[Locale | None] = mapped_column(enum_type(Locale, "locale"), nullable=True)
    is_platform_admin: Mapped[bool] = mapped_column(sa.Boolean, nullable=False, default=False)
    # Read-only platform staff (dashboard, feedback inbox); granted server-side only (scripts/make_admin.py --support).
    is_platform_support: Mapped[bool] = mapped_column(sa.Boolean, nullable=False, default=False)
    last_login_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), nullable=True)
    created_at: Mapped[datetime] = created_at_col()
    updated_at: Mapped[datetime] = updated_at_col()


class Club(Base):
    __tablename__ = "clubs"
    __table_args__ = (
        sa.UniqueConstraint("slug"),
        sa.Index("ix_clubs_country", "country"),
        sa.CheckConstraint("retention_days IN (7, 30, 60, 90, 180, 365)", name="retention_days"),
        sa.CheckConstraint("default_allowance_pct BETWEEN 0 AND 100", name="default_allowance_pct"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    name: Mapped[str] = mapped_column(sa.Unicode(120), nullable=False)
    slug: Mapped[str] = mapped_column(sa.Unicode(80), nullable=False)
    country: Mapped[str] = mapped_column(sa.Unicode(2), nullable=False)
    timezone: Mapped[str] = mapped_column(sa.Unicode(64), nullable=False)
    default_locale: Mapped[Locale] = mapped_column(enum_type(Locale, "default_locale"), nullable=False, default=Locale.EN)
    units: Mapped[Units] = mapped_column(enum_type(Units, "units"), nullable=False, default=Units.YARDS)
    currency: Mapped[Currency | None] = mapped_column(enum_type(Currency, "currency"), nullable=True)
    auto_approve_enabled: Mapped[bool] = mapped_column(sa.Boolean, nullable=False, default=False)
    retention_days: Mapped[int] = mapped_column(sa.SmallInteger, nullable=False, default=90)
    default_allowance_pct: Mapped[int] = mapped_column(sa.SmallInteger, nullable=False, default=95)
    card_handicap_meaning: Mapped[CardHandicapMeaning] = mapped_column(
        enum_type(CardHandicapMeaning, "card_handicap_meaning"),
        nullable=False,
        default=CardHandicapMeaning.PLAYING_HANDICAP,
    )
    monthly_card_cap: Mapped[int | None] = mapped_column(sa.Integer, nullable=True)
    created_at: Mapped[datetime] = created_at_col()
    updated_at: Mapped[datetime] = updated_at_col()
    deleted_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), nullable=True)


class Membership(Base):
    __tablename__ = "memberships"
    __table_args__ = (
        sa.UniqueConstraint("club_id", "user_id"),
        sa.Index("ix_memberships_user_id", "user_id"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    club_id: Mapped[uuid.UUID] = club_fk()
    user_id: Mapped[uuid.UUID] = mapped_column(Uuid, fk("users"), nullable=False)
    role: Mapped[Role] = mapped_column(enum_type(Role, "role"), nullable=False)
    created_at: Mapped[datetime] = created_at_col()
    updated_at: Mapped[datetime] = updated_at_col()


class Invite(Base):
    __tablename__ = "invites"
    __table_args__ = (
        sa.UniqueConstraint("token_hash"),
        sa.Index("ix_invites_club_id_accepted_at_revoked_at", "club_id", "accepted_at", "revoked_at"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    club_id: Mapped[uuid.UUID] = club_fk()
    email: Mapped[str] = mapped_column(sa.Unicode(320), nullable=False)
    role: Mapped[Role] = mapped_column(enum_type(Role, "role"), nullable=False)
    token_hash: Mapped[str] = mapped_column(sa.Unicode(64), nullable=False)
    invited_by_user_id: Mapped[uuid.UUID] = mapped_column(Uuid, fk("users"), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False)
    accepted_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), nullable=True)
    accepted_by_user_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, fk("users"), nullable=True)
    revoked_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), nullable=True)
    created_at: Mapped[datetime] = created_at_col()


# --- 2. Billing and usage ----------------------------------------------------------------------


class Subscription(Base):
    __tablename__ = "subscriptions"
    __table_args__ = (
        sa.UniqueConstraint("club_id"),
        sa.Index("uq_subscriptions_stripe_customer_id", "stripe_customer_id", unique=True, **not_null_where("stripe_customer_id")),
        sa.Index(
            "uq_subscriptions_stripe_subscription_id",
            "stripe_subscription_id",
            unique=True,
            **not_null_where("stripe_subscription_id"),
        ),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    club_id: Mapped[uuid.UUID] = club_fk()
    plan_code: Mapped[PlanCode] = mapped_column(enum_type(PlanCode, "plan_code"), nullable=False)
    interval: Mapped[BillingInterval | None] = mapped_column(enum_type(BillingInterval, "interval"), nullable=True)
    status: Mapped[SubscriptionStatus] = mapped_column(enum_type(SubscriptionStatus, "status"), nullable=False)
    trial_started_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), nullable=True)
    trial_ends_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), nullable=True)
    stripe_customer_id: Mapped[str | None] = mapped_column(sa.Unicode(64), nullable=True)
    stripe_subscription_id: Mapped[str | None] = mapped_column(sa.Unicode(64), nullable=True)
    stripe_price_lookup_key: Mapped[str | None] = mapped_column(sa.Unicode(80), nullable=True)
    current_period_start: Mapped[datetime | None] = mapped_column(UTCDateTime(), nullable=True)
    current_period_end: Mapped[datetime | None] = mapped_column(UTCDateTime(), nullable=True)
    cancel_at_period_end: Mapped[bool] = mapped_column(sa.Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = created_at_col()
    updated_at: Mapped[datetime] = updated_at_col()


class UsageEvent(Base):
    __tablename__ = "usage_events"
    __table_args__ = (
        sa.Index("ix_usage_events_club_id_period", "club_id", "period"),
        sa.Index("uq_usage_events_scan_id_kind", "scan_id", "kind", unique=True, **not_null_where("scan_id")),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    club_id: Mapped[uuid.UUID] = club_fk()
    scan_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, fk("scans"), nullable=True)
    kind: Mapped[UsageEventKind] = mapped_column(enum_type(UsageEventKind, "kind"), nullable=False)
    quantity: Mapped[int] = mapped_column(sa.Integer, nullable=False)
    period: Mapped[str] = mapped_column(sa.Unicode(7), nullable=False)
    plan_code: Mapped[PlanCode] = mapped_column(enum_type(PlanCode, "plan_code"), nullable=False)
    is_overage: Mapped[bool] = mapped_column(sa.Boolean, nullable=False, default=False)
    note: Mapped[str | None] = mapped_column(sa.Unicode(200), nullable=True)
    created_by_user_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, fk("users"), nullable=True)
    created_at: Mapped[datetime] = created_at_col()


class UsageMonth(Base):
    __tablename__ = "usage_months"
    __table_args__ = (sa.UniqueConstraint("club_id", "period"),)

    id: Mapped[uuid.UUID] = uuid_pk()
    club_id: Mapped[uuid.UUID] = club_fk()
    period: Mapped[str] = mapped_column(sa.Unicode(7), nullable=False)
    used_cards: Mapped[int] = mapped_column(sa.Integer, nullable=False, default=0)
    overage_cards: Mapped[int] = mapped_column(sa.Integer, nullable=False, default=0)
    overage_invoiced_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), nullable=True)
    stripe_invoice_id: Mapped[str | None] = mapped_column(sa.Unicode(64), nullable=True)
    updated_at: Mapped[datetime] = updated_at_col()


class StripeEvent(Base):
    __tablename__ = "stripe_events"

    id: Mapped[str] = mapped_column(sa.Unicode(80), primary_key=True)
    type: Mapped[str] = mapped_column(sa.Unicode(80), nullable=False)
    club_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, fk("clubs"), nullable=True)
    received_at: Mapped[datetime] = created_at_col()
    processed_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), nullable=True)


# --- 3. Courses, tees and templates ------------------------------------------------------------


class Course(Base):
    __tablename__ = "courses"
    __table_args__ = (
        sa.Index("ix_courses_club_id_name", "club_id", "name"),
        sa.CheckConstraint("holes_count IN (9, 18)", name="holes_count"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    club_id: Mapped[uuid.UUID] = club_fk()
    name: Mapped[str] = mapped_column(sa.Unicode(120), nullable=False)
    holes_count: Mapped[int] = mapped_column(sa.SmallInteger, nullable=False)
    archived_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), nullable=True)
    created_at: Mapped[datetime] = created_at_col()
    updated_at: Mapped[datetime] = updated_at_col()


class CourseHole(Base):
    __tablename__ = "course_holes"
    __table_args__ = (
        sa.UniqueConstraint("course_id", "number"),
        sa.CheckConstraint("par BETWEEN 3 AND 6", name="par"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    club_id: Mapped[uuid.UUID] = club_fk()
    course_id: Mapped[uuid.UUID] = mapped_column(Uuid, fk("courses"), nullable=False)
    number: Mapped[int] = mapped_column(sa.SmallInteger, nullable=False)
    par: Mapped[int] = mapped_column(sa.SmallInteger, nullable=False)
    stroke_index: Mapped[int] = mapped_column(sa.SmallInteger, nullable=False)


class Tee(Base):
    __tablename__ = "tees"
    __table_args__ = (
        sa.Index("ix_tees_club_id_course_id_sort_order", "club_id", "course_id", "sort_order"),
        sa.UniqueConstraint("course_id", "name"),
        sa.CheckConstraint("slope_rating BETWEEN 55 AND 155", name="slope_rating"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    club_id: Mapped[uuid.UUID] = club_fk()
    course_id: Mapped[uuid.UUID] = mapped_column(Uuid, fk("courses"), nullable=False)
    name: Mapped[str] = mapped_column(sa.Unicode(60), nullable=False)
    colour: Mapped[str] = mapped_column(sa.Unicode(7), nullable=False)
    gender: Mapped[TeeGender] = mapped_column(enum_type(TeeGender, "gender"), nullable=False)
    course_rating: Mapped[Decimal] = mapped_column(Dec41, nullable=False)
    slope_rating: Mapped[int] = mapped_column(sa.SmallInteger, nullable=False)
    front9_course_rating: Mapped[Decimal | None] = mapped_column(Dec41, nullable=True)
    front9_slope_rating: Mapped[int | None] = mapped_column(sa.SmallInteger, nullable=True)
    back9_course_rating: Mapped[Decimal | None] = mapped_column(Dec41, nullable=True)
    back9_slope_rating: Mapped[int | None] = mapped_column(sa.SmallInteger, nullable=True)
    length_unit: Mapped[Units] = mapped_column(enum_type(Units, "length_unit"), nullable=False)
    sort_order: Mapped[int] = mapped_column(sa.SmallInteger, nullable=False, default=0)
    created_at: Mapped[datetime] = created_at_col()
    updated_at: Mapped[datetime] = updated_at_col()


class TeeHole(Base):
    __tablename__ = "tee_holes"
    __table_args__ = (sa.UniqueConstraint("tee_id", "number"),)

    id: Mapped[uuid.UUID] = uuid_pk()
    club_id: Mapped[uuid.UUID] = club_fk()
    tee_id: Mapped[uuid.UUID] = mapped_column(Uuid, fk("tees"), nullable=False)
    number: Mapped[int] = mapped_column(sa.SmallInteger, nullable=False)
    length: Mapped[int] = mapped_column(sa.SmallInteger, nullable=False, default=0)
    par_override: Mapped[int | None] = mapped_column(sa.SmallInteger, nullable=True)
    stroke_index_override: Mapped[int | None] = mapped_column(sa.SmallInteger, nullable=True)


class Template(Base):
    __tablename__ = "templates"
    __table_args__ = (
        sa.UniqueConstraint("course_id", "version"),
        sa.Index(
            "uq_templates_course_id_active",
            "course_id",
            unique=True,
            sqlite_where=sa.text("status = 'active'"),
            mssql_where=sa.text("status = 'active'"),
        ),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    club_id: Mapped[uuid.UUID] = club_fk()
    course_id: Mapped[uuid.UUID] = mapped_column(Uuid, fk("courses"), nullable=False)
    version: Mapped[int] = mapped_column(sa.Integer, nullable=False)
    status: Mapped[TemplateStatus] = mapped_column(enum_type(TemplateStatus, "status"), nullable=False)
    source: Mapped[TemplateSource] = mapped_column(enum_type(TemplateSource, "source"), nullable=False)
    reference_blob_path: Mapped[str] = mapped_column(sa.Unicode(400), nullable=False)
    reference_width: Mapped[int] = mapped_column(sa.Integer, nullable=False)
    reference_height: Mapped[int] = mapped_column(sa.Integer, nullable=False)
    definition: Mapped[dict[str, Any]] = mapped_column(sa.JSON, nullable=False)
    created_by_user_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, fk("users"), nullable=True)
    created_from_scan_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, sa.ForeignKey("scans.id", use_alter=True, name="fk_templates_created_from_scan_id_scans"), nullable=True
    )
    activated_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), nullable=True)
    created_at: Mapped[datetime] = created_at_col()
    updated_at: Mapped[datetime] = updated_at_col()


class UploadIntent(Base):
    __tablename__ = "upload_intents"
    __table_args__ = (
        sa.UniqueConstraint("blob_path"),
        sa.Index("ix_upload_intents_club_id_consumed_at_created_at", "club_id", "consumed_at", "created_at"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    club_id: Mapped[uuid.UUID] = club_fk()
    purpose: Mapped[UploadPurpose] = mapped_column(enum_type(UploadPurpose, "purpose"), nullable=False)
    course_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, fk("courses"), nullable=True)
    blob_path: Mapped[str] = mapped_column(sa.Unicode(400), nullable=False)
    content_type: Mapped[str] = mapped_column(sa.Unicode(40), nullable=False)
    size_bytes: Mapped[int] = mapped_column(sa.Integer, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False)
    consumed_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), nullable=True)
    created_by_user_id: Mapped[uuid.UUID] = mapped_column(Uuid, fk("users"), nullable=False)
    created_at: Mapped[datetime] = created_at_col()


# --- 4. Scans ----------------------------------------------------------------------------------


class Scan(Base):
    __tablename__ = "scans"
    __table_args__ = (
        sa.UniqueConstraint("upload_id"),
        sa.Index("ix_scans_club_id_status_created_at", "club_id", "status", "created_at"),
        sa.Index("ix_scans_club_id_competition_id", "club_id", "competition_id"),
        sa.Index("ix_scans_club_id_created_at", "club_id", "created_at"),
        sa.Index("ix_scans_club_id_phash", "club_id", "phash"),
        sa.Index("ix_scans_club_id_approved_at", "club_id", "approved_at"),
        sa.Index("ix_scans_club_id_sha256", "club_id", "sha256"),
        # Cross-tenant platform dashboard scans by day (ADR-0027).
        sa.Index("ix_scans_created_at", "created_at"),
        sa.Index("ix_scans_approved_at", "approved_at"),
        sa.Index(
            "uq_scans_club_id_client_capture_id",
            "club_id",
            "client_capture_id",
            unique=True,
            **not_null_where("client_capture_id"),
        ),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    club_id: Mapped[uuid.UUID] = club_fk()
    upload_id: Mapped[uuid.UUID] = mapped_column(Uuid, fk("upload_intents"), nullable=False)
    status: Mapped[ScanStatus] = mapped_column(enum_type(ScanStatus, "status"), nullable=False)
    course_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, fk("courses"), nullable=True)
    tee_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, fk("tees"), nullable=True)
    template_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, fk("templates"), nullable=True)
    competition_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, fk("competitions"), nullable=True)
    played_on: Mapped[date | None] = mapped_column(sa.Date, nullable=True)
    score_mode_requested: Mapped[str] = mapped_column(sa.Unicode(20), nullable=False, default="auto")
    score_mode: Mapped[ScoreMode | None] = mapped_column(enum_type(ScoreMode, "score_mode"), nullable=True)
    holes_played: Mapped[int | None] = mapped_column(sa.SmallInteger, nullable=True)
    nine: Mapped[Nine | None] = mapped_column(enum_type(Nine, "nine"), nullable=True)
    blob_path: Mapped[str] = mapped_column(sa.Unicode(400), nullable=False)
    content_type: Mapped[str] = mapped_column(sa.Unicode(40), nullable=False)
    size_bytes: Mapped[int | None] = mapped_column(sa.Integer, nullable=True)
    image_width: Mapped[int | None] = mapped_column(sa.Integer, nullable=True)
    image_height: Mapped[int | None] = mapped_column(sa.Integer, nullable=True)
    sha256: Mapped[str | None] = mapped_column(sa.Unicode(64), nullable=True)
    phash: Mapped[str | None] = mapped_column(sa.Unicode(16), nullable=True)
    duplicate_of_scan_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, fk("scans"), nullable=True)
    quality: Mapped[dict[str, Any] | None] = mapped_column(sa.JSON, nullable=True)
    homography: Mapped[list[list[float]] | None] = mapped_column(sa.JSON, nullable=True)
    warnings: Mapped[list[dict[str, Any]]] = mapped_column(sa.JSON, nullable=False, default=list)
    extraction_blob_path: Mapped[str | None] = mapped_column(sa.Unicode(400), nullable=True)
    ocr_model: Mapped[str | None] = mapped_column(sa.Unicode(80), nullable=True)
    vision_model: Mapped[str | None] = mapped_column(sa.Unicode(80), nullable=True)
    client_capture_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, nullable=True)
    rejected_reason: Mapped[RejectReason | None] = mapped_column(enum_type(RejectReason, "rejected_reason"), nullable=True)
    rejected_note: Mapped[str | None] = mapped_column(sa.Unicode(500), nullable=True)
    error_code: Mapped[str | None] = mapped_column(sa.Unicode(64), nullable=True)
    error_detail: Mapped[str | None] = mapped_column(sa.Unicode(2000), nullable=True)
    attempt_count: Mapped[int] = mapped_column(sa.SmallInteger, nullable=False, default=0)
    uploaded_by_user_id: Mapped[uuid.UUID] = mapped_column(Uuid, fk("users"), nullable=False)
    reviewed_by_user_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, fk("users"), nullable=True)
    processing_started_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), nullable=True)
    processing_finished_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), nullable=True)
    approved_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), nullable=True)
    cells_total: Mapped[int | None] = mapped_column(sa.Integer, nullable=True)
    cells_corrected: Mapped[int | None] = mapped_column(sa.Integer, nullable=True)
    image_deleted_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), nullable=True)
    created_at: Mapped[datetime] = created_at_col()
    updated_at: Mapped[datetime] = updated_at_col()


class ScanPlayer(Base):
    __tablename__ = "scan_players"
    __table_args__ = (
        sa.UniqueConstraint("scan_id", "position"),
        sa.Index("ix_scan_players_club_id_golfer_id", "club_id", "golfer_id"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    club_id: Mapped[uuid.UUID] = club_fk()
    scan_id: Mapped[uuid.UUID] = mapped_column(Uuid, fk("scans"), nullable=False)
    position: Mapped[int] = mapped_column(sa.SmallInteger, nullable=False)
    name_text: Mapped[str | None] = mapped_column(sa.Unicode(120), nullable=True)
    golfer_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, fk("golfers"), nullable=True)
    golfer_candidates: Mapped[list[dict[str, Any]]] = mapped_column(sa.JSON, nullable=False, default=list)
    auto_linked: Mapped[bool] = mapped_column(sa.Boolean, nullable=False, default=False)
    tee_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, fk("tees"), nullable=True)
    status: Mapped[PlayerStatus] = mapped_column(enum_type(PlayerStatus, "status"), nullable=False, default=PlayerStatus.OK)
    handicap_index: Mapped[Decimal | None] = mapped_column(Dec41, nullable=True)
    course_handicap: Mapped[int | None] = mapped_column(sa.SmallInteger, nullable=True)
    playing_handicap: Mapped[int | None] = mapped_column(sa.SmallInteger, nullable=True)
    handicap_source: Mapped[HandicapSource] = mapped_column(
        enum_type(HandicapSource, "handicap_source"), nullable=False, default=HandicapSource.NONE
    )
    computed: Mapped[dict[str, Any] | None] = mapped_column(sa.JSON, nullable=True)
    gross_total: Mapped[int | None] = mapped_column(sa.SmallInteger, nullable=True)
    net_total: Mapped[int | None] = mapped_column(sa.SmallInteger, nullable=True)
    points_total: Mapped[int | None] = mapped_column(sa.SmallInteger, nullable=True)
    par_bogey_total: Mapped[int | None] = mapped_column(sa.SmallInteger, nullable=True)
    adjusted_gross_score: Mapped[int | None] = mapped_column(sa.SmallInteger, nullable=True)
    score_differential: Mapped[Decimal | None] = mapped_column(Dec41, nullable=True)
    reconciles: Mapped[bool] = mapped_column(sa.Boolean, nullable=False, default=False)
    override_reason: Mapped[str | None] = mapped_column(sa.Unicode(200), nullable=True)
    marker_signed: Mapped[bool | None] = mapped_column(sa.Boolean, nullable=True)
    player_signed: Mapped[bool | None] = mapped_column(sa.Boolean, nullable=True)
    created_at: Mapped[datetime] = created_at_col()
    updated_at: Mapped[datetime] = updated_at_col()


class ScanCell(Base):
    __tablename__ = "scan_cells"
    __table_args__ = (
        sa.UniqueConstraint("scan_id", "cell_key", name="uq_scan_cells_key"),
        sa.Index("ix_scan_cells_club_id_scan_id", "club_id", "scan_id"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    club_id: Mapped[uuid.UUID] = club_fk()
    scan_id: Mapped[uuid.UUID] = mapped_column(Uuid, fk("scans"), nullable=False)
    player_position: Mapped[int | None] = mapped_column(sa.SmallInteger, nullable=True)
    kind: Mapped[CellKind] = mapped_column(enum_type(CellKind, "kind"), nullable=False)
    hole_number: Mapped[int | None] = mapped_column(sa.SmallInteger, nullable=True)
    field_key: Mapped[str | None] = mapped_column(sa.Unicode(60), nullable=True)
    cell_key: Mapped[str] = mapped_column(sa.Unicode(80), nullable=False)
    value: Mapped[str] = mapped_column(sa.Unicode(80), nullable=False, default="")
    original_value: Mapped[str] = mapped_column(sa.Unicode(80), nullable=False, default="")
    ocr_value: Mapped[str | None] = mapped_column(sa.Unicode(80), nullable=True)
    ocr_confidence: Mapped[float | None] = mapped_column(sa.Float, nullable=True)
    vision_value: Mapped[str | None] = mapped_column(sa.Unicode(80), nullable=True)
    confidence: Mapped[float] = mapped_column(sa.Float, nullable=False, default=0.0)
    band: Mapped[ConfidenceBand] = mapped_column(enum_type(ConfidenceBand, "band"), nullable=False)
    original_band: Mapped[ConfidenceBand] = mapped_column(enum_type(ConfidenceBand, "original_band"), nullable=False)
    signals: Mapped[dict[str, Any]] = mapped_column(sa.JSON, nullable=False, default=dict)
    polygon: Mapped[list[list[float]] | None] = mapped_column(sa.JSON, nullable=True)
    corrected: Mapped[bool] = mapped_column(sa.Boolean, nullable=False, default=False)
    updated_at: Mapped[datetime] = updated_at_col()


class Correction(Base):
    __tablename__ = "corrections"
    __table_args__ = (
        sa.Index("ix_corrections_club_id_created_at", "club_id", "created_at"),
        sa.Index("ix_corrections_scan_id", "scan_id"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    club_id: Mapped[uuid.UUID] = club_fk()
    scan_id: Mapped[uuid.UUID] = mapped_column(Uuid, fk("scans"), nullable=False)
    cell_id: Mapped[uuid.UUID] = mapped_column(Uuid, fk("scan_cells"), nullable=False)
    kind: Mapped[CellKind] = mapped_column(enum_type(CellKind, "kind"), nullable=False)
    hole_number: Mapped[int | None] = mapped_column(sa.SmallInteger, nullable=True)
    player_position: Mapped[int | None] = mapped_column(sa.SmallInteger, nullable=True)
    previous_value: Mapped[str] = mapped_column(sa.Unicode(80), nullable=False)
    new_value: Mapped[str] = mapped_column(sa.Unicode(80), nullable=False)
    original_value: Mapped[str] = mapped_column(sa.Unicode(80), nullable=False)
    original_confidence: Mapped[float] = mapped_column(sa.Float, nullable=False)
    original_band: Mapped[ConfidenceBand] = mapped_column(enum_type(ConfidenceBand, "original_band"), nullable=False)
    ocr_value: Mapped[str | None] = mapped_column(sa.Unicode(80), nullable=True)
    vision_value: Mapped[str | None] = mapped_column(sa.Unicode(80), nullable=True)
    template_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, fk("templates"), nullable=True)
    user_id: Mapped[uuid.UUID] = mapped_column(Uuid, fk("users"), nullable=False)
    created_at: Mapped[datetime] = created_at_col()


# --- 5. Golfers and rounds ---------------------------------------------------------------------


class Golfer(Base):
    __tablename__ = "golfers"
    __table_args__ = (
        sa.Index("ix_golfers_club_id_normalized_name", "club_id", "normalized_name"),
        sa.Index("ix_golfers_club_id_active", "club_id", "active"),
        sa.Index(
            "uq_golfers_club_id_membership_number",
            "club_id",
            "membership_number",
            unique=True,
            **not_null_where("membership_number"),
        ),
        sa.CheckConstraint("handicap_index BETWEEN -10.0 AND 54.0", name="handicap_index"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    club_id: Mapped[uuid.UUID] = club_fk()
    display_name: Mapped[str] = mapped_column(sa.Unicode(120), nullable=False)
    normalized_name: Mapped[str] = mapped_column(sa.Unicode(120), nullable=False)
    first_name: Mapped[str | None] = mapped_column(sa.Unicode(60), nullable=True)
    last_name: Mapped[str | None] = mapped_column(sa.Unicode(60), nullable=True)
    membership_number: Mapped[str | None] = mapped_column(sa.Unicode(40), nullable=True)
    gender: Mapped[Gender] = mapped_column(enum_type(Gender, "gender"), nullable=False, default=Gender.UNSPECIFIED)
    handicap_index: Mapped[Decimal | None] = mapped_column(Dec41, nullable=True)
    home_club_name: Mapped[str | None] = mapped_column(sa.Unicode(120), nullable=True)
    email: Mapped[str | None] = mapped_column(sa.Unicode(320), nullable=True)
    active: Mapped[bool] = mapped_column(sa.Boolean, nullable=False, default=True)
    erased_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), nullable=True)
    created_at: Mapped[datetime] = created_at_col()
    updated_at: Mapped[datetime] = updated_at_col()


class GolferAlias(Base):
    __tablename__ = "golfer_aliases"
    __table_args__ = (
        sa.UniqueConstraint("golfer_id", "normalized_alias"),
        sa.Index("ix_golfer_aliases_club_id_normalized_alias", "club_id", "normalized_alias"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    club_id: Mapped[uuid.UUID] = club_fk()
    golfer_id: Mapped[uuid.UUID] = mapped_column(Uuid, fk("golfers"), nullable=False)
    alias: Mapped[str] = mapped_column(sa.Unicode(120), nullable=False)
    normalized_alias: Mapped[str] = mapped_column(sa.Unicode(120), nullable=False)
    source: Mapped[AliasSource] = mapped_column(enum_type(AliasSource, "source"), nullable=False)
    created_by_user_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, nullable=True)
    created_at: Mapped[datetime] = created_at_col()


class HandicapHistory(Base):
    __tablename__ = "handicap_history"
    __table_args__ = (sa.Index("ix_handicap_history_golfer_id_effective_date", "golfer_id", "effective_date"),)

    id: Mapped[uuid.UUID] = uuid_pk()
    club_id: Mapped[uuid.UUID] = club_fk()
    golfer_id: Mapped[uuid.UUID] = mapped_column(Uuid, fk("golfers"), nullable=False)
    handicap_index: Mapped[Decimal] = mapped_column(Dec41, nullable=False)
    effective_date: Mapped[date] = mapped_column(sa.Date, nullable=False)
    source: Mapped[HandicapHistorySource] = mapped_column(enum_type(HandicapHistorySource, "source"), nullable=False)
    note: Mapped[str | None] = mapped_column(sa.Unicode(200), nullable=True)
    created_by_user_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, nullable=True)
    created_at: Mapped[datetime] = created_at_col()


class Round(Base):
    __tablename__ = "rounds"
    __table_args__ = (
        sa.UniqueConstraint("scan_player_id"),
        sa.Index("ix_rounds_club_id_golfer_id_played_on", "club_id", "golfer_id", "played_on"),
        sa.Index("ix_rounds_club_id_competition_id", "club_id", "competition_id"),
        sa.Index("ix_rounds_club_id_played_on", "club_id", "played_on"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    club_id: Mapped[uuid.UUID] = club_fk()
    golfer_id: Mapped[uuid.UUID] = mapped_column(Uuid, fk("golfers"), nullable=False)
    scan_id: Mapped[uuid.UUID] = mapped_column(Uuid, fk("scans"), nullable=False)
    scan_player_id: Mapped[uuid.UUID] = mapped_column(Uuid, fk("scan_players"), nullable=False)
    competition_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, fk("competitions"), nullable=True)
    course_id: Mapped[uuid.UUID] = mapped_column(Uuid, fk("courses"), nullable=False)
    tee_id: Mapped[uuid.UUID] = mapped_column(Uuid, fk("tees"), nullable=False)
    played_on: Mapped[date] = mapped_column(sa.Date, nullable=False)
    holes_played: Mapped[int] = mapped_column(sa.SmallInteger, nullable=False)
    nine: Mapped[Nine | None] = mapped_column(enum_type(Nine, "nine"), nullable=True)
    status: Mapped[PlayerStatus] = mapped_column(enum_type(PlayerStatus, "status"), nullable=False)
    handicap_index: Mapped[Decimal | None] = mapped_column(Dec41, nullable=True)
    course_handicap: Mapped[int | None] = mapped_column(sa.SmallInteger, nullable=True)
    playing_handicap: Mapped[int | None] = mapped_column(sa.SmallInteger, nullable=True)
    allowance_pct: Mapped[int] = mapped_column(sa.SmallInteger, nullable=False)
    gross_total: Mapped[int | None] = mapped_column(sa.SmallInteger, nullable=True)
    net_total: Mapped[int | None] = mapped_column(sa.SmallInteger, nullable=True)
    stableford_points: Mapped[int | None] = mapped_column(sa.SmallInteger, nullable=True)
    par_bogey_total: Mapped[int | None] = mapped_column(sa.SmallInteger, nullable=True)
    adjusted_gross_score: Mapped[int | None] = mapped_column(sa.SmallInteger, nullable=True)
    score_differential: Mapped[Decimal | None] = mapped_column(Dec41, nullable=True)
    pcc: Mapped[int] = mapped_column(sa.SmallInteger, nullable=False, default=0)
    hole_scores: Mapped[list[dict[str, Any]]] = mapped_column(sa.JSON, nullable=False, default=list)
    created_at: Mapped[datetime] = created_at_col()
    updated_at: Mapped[datetime] = updated_at_col()


# --- 6. Competitions ---------------------------------------------------------------------------


class Competition(Base):
    __tablename__ = "competitions"
    __table_args__ = (
        sa.Index("ix_competitions_club_id_played_on", "club_id", "played_on"),
        sa.Index("ix_competitions_club_id_status", "club_id", "status"),
        sa.CheckConstraint("pcc BETWEEN -1 AND 3", name="pcc"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    club_id: Mapped[uuid.UUID] = club_fk()
    name: Mapped[str] = mapped_column(sa.Unicode(120), nullable=False)
    played_on: Mapped[date] = mapped_column(sa.Date, nullable=False)
    course_id: Mapped[uuid.UUID] = mapped_column(Uuid, fk("courses"), nullable=False)
    format: Mapped[CompetitionFormat] = mapped_column(enum_type(CompetitionFormat, "format"), nullable=False)
    scoring_basis: Mapped[ScoringBasis] = mapped_column(
        enum_type(ScoringBasis, "scoring_basis"), nullable=False, default=ScoringBasis.NET
    )
    allowance_pct: Mapped[int] = mapped_column(sa.SmallInteger, nullable=False)
    holes: Mapped[int] = mapped_column(sa.SmallInteger, nullable=False)
    nine: Mapped[Nine | None] = mapped_column(enum_type(Nine, "nine"), nullable=True)
    pcc: Mapped[int] = mapped_column(sa.SmallInteger, nullable=False, default=0)
    status: Mapped[CompetitionStatus] = mapped_column(
        enum_type(CompetitionStatus, "status"), nullable=False, default=CompetitionStatus.OPEN
    )
    published_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), nullable=True)
    created_by_user_id: Mapped[uuid.UUID] = mapped_column(Uuid, fk("users"), nullable=False)
    created_at: Mapped[datetime] = created_at_col()
    updated_at: Mapped[datetime] = updated_at_col()


class CompetitionTee(Base):
    __tablename__ = "competition_tees"
    __table_args__ = (sa.UniqueConstraint("competition_id", "tee_id"),)

    id: Mapped[uuid.UUID] = uuid_pk()
    club_id: Mapped[uuid.UUID] = club_fk()
    competition_id: Mapped[uuid.UUID] = mapped_column(Uuid, fk("competitions"), nullable=False)
    tee_id: Mapped[uuid.UUID] = mapped_column(Uuid, fk("tees"), nullable=False)
    sort_order: Mapped[int] = mapped_column(sa.SmallInteger, nullable=False, default=0)


class CompetitionDivision(Base):
    __tablename__ = "competition_divisions"
    __table_args__ = (sa.Index("ix_competition_divisions_competition_id_sort_order", "competition_id", "sort_order"),)

    id: Mapped[uuid.UUID] = uuid_pk()
    club_id: Mapped[uuid.UUID] = club_fk()
    competition_id: Mapped[uuid.UUID] = mapped_column(Uuid, fk("competitions"), nullable=False)
    name: Mapped[str] = mapped_column(sa.Unicode(60), nullable=False)
    min_handicap_index: Mapped[Decimal] = mapped_column(Dec41, nullable=False)
    max_handicap_index: Mapped[Decimal] = mapped_column(Dec41, nullable=False)
    sort_order: Mapped[int] = mapped_column(sa.SmallInteger, nullable=False, default=0)


# --- 7. Integrations and audit -----------------------------------------------------------------


class WebhookEndpoint(Base):
    __tablename__ = "webhook_endpoints"
    __table_args__ = (sa.Index("ix_webhook_endpoints_club_id_active", "club_id", "active"),)

    id: Mapped[uuid.UUID] = uuid_pk()
    club_id: Mapped[uuid.UUID] = club_fk()
    url: Mapped[str] = mapped_column(sa.Unicode(500), nullable=False)
    secret: Mapped[str] = mapped_column(sa.Unicode(80), nullable=False)
    events: Mapped[list[str]] = mapped_column(sa.JSON, nullable=False, default=list)
    active: Mapped[bool] = mapped_column(sa.Boolean, nullable=False, default=True)
    failure_count: Mapped[int] = mapped_column(sa.Integer, nullable=False, default=0)
    last_success_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), nullable=True)
    last_failure_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), nullable=True)
    created_at: Mapped[datetime] = created_at_col()
    updated_at: Mapped[datetime] = updated_at_col()


class WebhookDelivery(Base):
    __tablename__ = "webhook_deliveries"
    __table_args__ = (
        sa.Index("ix_webhook_deliveries_club_id_endpoint_id_created_at", "club_id", "endpoint_id", "created_at"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    club_id: Mapped[uuid.UUID] = club_fk()
    endpoint_id: Mapped[uuid.UUID] = mapped_column(Uuid, fk("webhook_endpoints"), nullable=False)
    event_type: Mapped[WebhookEventType] = mapped_column(enum_type(WebhookEventType, "event_type"), nullable=False)
    payload: Mapped[dict[str, Any]] = mapped_column(sa.JSON, nullable=False)
    status: Mapped[WebhookDeliveryStatus] = mapped_column(enum_type(WebhookDeliveryStatus, "status"), nullable=False)
    attempts: Mapped[int] = mapped_column(sa.SmallInteger, nullable=False, default=0)
    last_status_code: Mapped[int | None] = mapped_column(sa.SmallInteger, nullable=True)
    last_error: Mapped[str | None] = mapped_column(sa.Unicode(500), nullable=True)
    next_attempt_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), nullable=True)
    created_at: Mapped[datetime] = created_at_col()
    updated_at: Mapped[datetime] = updated_at_col()


class OutboxMessage(Base):
    """Durable queue intent created in the same transaction as the domain change."""

    __tablename__ = "outbox_messages"
    __table_args__ = (
        sa.Index("ix_outbox_messages_dispatch", "dispatched_at", "available_at", "locked_until"),
        sa.CheckConstraint("kind IN ('scan', 'webhook')", name="kind"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    club_id: Mapped[uuid.UUID] = club_fk()
    kind: Mapped[str] = mapped_column(sa.Unicode(20), nullable=False)
    payload: Mapped[dict[str, Any]] = mapped_column(sa.JSON, nullable=False)
    available_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False)
    attempts: Mapped[int] = mapped_column(sa.SmallInteger, nullable=False, default=0)
    locked_until: Mapped[datetime | None] = mapped_column(UTCDateTime(), nullable=True)
    claim_token: Mapped[uuid.UUID | None] = mapped_column(Uuid, nullable=True)
    dispatched_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), nullable=True)
    last_error: Mapped[str | None] = mapped_column(sa.Unicode(500), nullable=True)
    created_at: Mapped[datetime] = created_at_col()


class AuditLog(Base):
    __tablename__ = "audit_log"
    __table_args__ = (
        sa.Index("ix_audit_log_club_id_created_at", "club_id", "created_at"),
        sa.Index("ix_audit_log_club_id_entity_type_entity_id", "club_id", "entity_type", "entity_id"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    club_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, fk("clubs"), nullable=True)
    user_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, fk("users"), nullable=True)
    action: Mapped[str] = mapped_column(sa.Unicode(64), nullable=False)
    entity_type: Mapped[str] = mapped_column(sa.Unicode(40), nullable=False)
    entity_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, nullable=True)
    data: Mapped[dict[str, Any]] = mapped_column(sa.JSON, nullable=False, default=dict)
    ip: Mapped[str | None] = mapped_column(sa.Unicode(45), nullable=True)
    created_at: Mapped[datetime] = created_at_col()


# --- 8. Platform dashboard, feedback and leaderboard shares (ADR-0027..0029) -------------------


class Feedback(Base):
    __tablename__ = "feedback"
    __table_args__ = (
        sa.Index("ix_feedback_club_id_created_at", "club_id", "created_at"),
        sa.Index("ix_feedback_status_created_at", "status", "created_at"),
        sa.Index("ix_feedback_user_id_created_at", "user_id", "created_at"),
        sa.CheckConstraint("rating BETWEEN 1 AND 5", name="rating"),
        sa.CheckConstraint("nps IS NULL OR nps BETWEEN 0 AND 10", name="nps"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    club_id: Mapped[uuid.UUID] = club_fk()
    user_id: Mapped[uuid.UUID] = mapped_column(Uuid, fk("users"), nullable=False)
    rating: Mapped[int] = mapped_column(sa.SmallInteger, nullable=False)
    nps: Mapped[int | None] = mapped_column(sa.SmallInteger, nullable=True)
    category: Mapped[FeedbackCategory] = mapped_column(enum_type(FeedbackCategory, "category"), nullable=False)
    comment: Mapped[str | None] = mapped_column(sa.UnicodeText, nullable=True)
    route: Mapped[str | None] = mapped_column(sa.Unicode(80), nullable=True)
    app_version: Mapped[str | None] = mapped_column(sa.Unicode(40), nullable=True)
    locale: Mapped[Locale | None] = mapped_column(enum_type(Locale, "locale"), nullable=True)
    status: Mapped[FeedbackStatus] = mapped_column(enum_type(FeedbackStatus, "status"), nullable=False, default=FeedbackStatus.NEW)
    admin_note: Mapped[str | None] = mapped_column(sa.UnicodeText, nullable=True)
    created_at: Mapped[datetime] = created_at_col()
    updated_at: Mapped[datetime] = updated_at_col()


class PlatformDailyStat(Base):
    """Daily rollup per club (UTC day). The row with club_id NULL is the per-day completion marker (ADR-0027)."""

    __tablename__ = "platform_daily_stats"
    __table_args__ = (
        sa.Index("ix_platform_daily_stats_day_club_id", "day", "club_id", unique=True),
        sa.Index("ix_platform_daily_stats_club_id_day", "club_id", "day"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    day: Mapped[date] = mapped_column(sa.Date, nullable=False)
    club_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, fk("clubs"), nullable=True)
    scans_created: Mapped[int] = mapped_column(sa.Integer, nullable=False, default=0)
    scans_approved: Mapped[int] = mapped_column(sa.Integer, nullable=False, default=0)
    scans_auto_approved: Mapped[int] = mapped_column(sa.Integer, nullable=False, default=0)
    cells_total: Mapped[int] = mapped_column(sa.Integer, nullable=False, default=0)
    cells_corrected: Mapped[int] = mapped_column(sa.Integer, nullable=False, default=0)
    confidence_sum: Mapped[float] = mapped_column(sa.Float, nullable=False, default=0.0)
    feedback_count: Mapped[int] = mapped_column(sa.Integer, nullable=False, default=0)
    rating_sum: Mapped[int] = mapped_column(sa.Integer, nullable=False, default=0)
    ratings_satisfied: Mapped[int] = mapped_column(sa.Integer, nullable=False, default=0)
    nps_count: Mapped[int] = mapped_column(sa.Integer, nullable=False, default=0)
    nps_promoters: Mapped[int] = mapped_column(sa.Integer, nullable=False, default=0)
    nps_detractors: Mapped[int] = mapped_column(sa.Integer, nullable=False, default=0)
    computed_at: Mapped[datetime] = created_at_col()


class LeaderboardShare(Base):
    """Revocable public link to a published leaderboard; only the SHA-256 of the token is stored (ADR-0029)."""

    __tablename__ = "leaderboard_shares"
    __table_args__ = (
        sa.UniqueConstraint("token_hash"),
        sa.Index("ix_leaderboard_shares_club_id_competition_id", "club_id", "competition_id"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    club_id: Mapped[uuid.UUID] = club_fk()
    competition_id: Mapped[uuid.UUID] = mapped_column(Uuid, fk("competitions"), nullable=False)
    token_hash: Mapped[str] = mapped_column(sa.Unicode(64), nullable=False)
    created_by_user_id: Mapped[uuid.UUID] = mapped_column(Uuid, fk("users"), nullable=False)
    expires_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), nullable=True)
    revoked_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), nullable=True)
    last_viewed_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), nullable=True)
    view_count: Mapped[int] = mapped_column(sa.Integer, nullable=False, default=0)
    created_at: Mapped[datetime] = created_at_col()


TENANT_MODELS: tuple[type[Base], ...] = (
    Membership,
    Invite,
    Subscription,
    UsageEvent,
    UsageMonth,
    Course,
    CourseHole,
    Tee,
    TeeHole,
    Template,
    UploadIntent,
    Scan,
    ScanPlayer,
    ScanCell,
    Correction,
    Golfer,
    GolferAlias,
    HandicapHistory,
    Round,
    Competition,
    CompetitionTee,
    CompetitionDivision,
    WebhookEndpoint,
    WebhookDelivery,
    OutboxMessage,
    Feedback,
    LeaderboardShare,
)

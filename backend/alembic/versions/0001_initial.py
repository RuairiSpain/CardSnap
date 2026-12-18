"""Initial schema (DATA_MODEL.md).

Revision ID: 0001_initial
Revises:
Create Date: 2026-12-18

Hand-checked for Azure SQL: no cascades, filtered unique indexes on nullable columns, and the templates <-> scans
FK cycle broken by adding `fk_templates_created_from_scan_id_scans` after `scans` exists (inline on SQLite).
"""

# ruff: noqa: E501
from __future__ import annotations

from typing import Any

import sqlalchemy as sa
from alembic import op

revision = "0001_initial"
down_revision = None
branch_labels = None
depends_on = None

_CYCLIC_FK = "fk_templates_created_from_scan_id_scans"


def _is_sqlite() -> bool:
    return op.get_context().dialect.name == "sqlite"


def _cyclic_fk() -> list[Any]:
    return [sa.ForeignKey("scans.id", name=_CYCLIC_FK)] if _is_sqlite() else []


def upgrade() -> None:
    op.create_table(
        "users",
        sa.Column("id", sa.Uuid(), primary_key=True, nullable=False),
        sa.Column("external_subject", sa.Unicode(200), nullable=False),
        sa.Column("email", sa.Unicode(320), nullable=False),
        sa.Column("display_name", sa.Unicode(120), nullable=False),
        sa.Column("locale", sa.Enum('en', 'es', 'fr', 'de', 'it', 'pt', 'nl', 'sv', name='locale', native_enum=False, length=32, create_constraint=True), nullable=True),
        sa.Column("is_platform_admin", sa.Boolean, nullable=False),
        sa.Column("last_login_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("external_subject"),
    )
    op.create_index("ix_users_email", "users", ['email'])
    op.create_table(
        "clubs",
        sa.Column("id", sa.Uuid(), primary_key=True, nullable=False),
        sa.Column("name", sa.Unicode(120), nullable=False),
        sa.Column("slug", sa.Unicode(80), nullable=False),
        sa.Column("country", sa.Unicode(2), nullable=False),
        sa.Column("timezone", sa.Unicode(64), nullable=False),
        sa.Column("default_locale", sa.Enum('en', 'es', 'fr', 'de', 'it', 'pt', 'nl', 'sv', name='default_locale', native_enum=False, length=32, create_constraint=True), nullable=False),
        sa.Column("units", sa.Enum('yards', 'metres', name='units', native_enum=False, length=32, create_constraint=True), nullable=False),
        sa.Column("currency", sa.Enum('EUR', 'GBP', 'USD', name='currency', native_enum=False, length=32, create_constraint=True), nullable=True),
        sa.Column("auto_approve_enabled", sa.Boolean, nullable=False),
        sa.Column("retention_days", sa.SmallInteger, nullable=False),
        sa.Column("default_allowance_pct", sa.SmallInteger, nullable=False),
        sa.Column("card_handicap_meaning", sa.Enum('playing_handicap', 'course_handicap', 'handicap_index', name='card_handicap_meaning', native_enum=False, length=32, create_constraint=True), nullable=False),
        sa.Column("monthly_card_cap", sa.Integer, nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint("slug"),
        sa.CheckConstraint("retention_days IN (7, 30, 60, 90, 180, 365)", name="retention_days"),
        sa.CheckConstraint("default_allowance_pct BETWEEN 0 AND 100", name="default_allowance_pct"),
    )
    op.create_table(
        "memberships",
        sa.Column("id", sa.Uuid(), primary_key=True, nullable=False),
        sa.Column("club_id", sa.Uuid(), sa.ForeignKey("clubs.id"), nullable=False),
        sa.Column("user_id", sa.Uuid(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("role", sa.Enum('owner', 'admin', 'staff', name='role', native_enum=False, length=32, create_constraint=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("club_id", "user_id"),
    )
    op.create_index("ix_memberships_user_id", "memberships", ['user_id'])
    op.create_table(
        "invites",
        sa.Column("id", sa.Uuid(), primary_key=True, nullable=False),
        sa.Column("club_id", sa.Uuid(), sa.ForeignKey("clubs.id"), nullable=False),
        sa.Column("email", sa.Unicode(320), nullable=False),
        sa.Column("role", sa.Enum('owner', 'admin', 'staff', name='role', native_enum=False, length=32, create_constraint=True), nullable=False),
        sa.Column("token_hash", sa.Unicode(64), nullable=False),
        sa.Column("invited_by_user_id", sa.Uuid(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("accepted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("accepted_by_user_id", sa.Uuid(), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("token_hash"),
    )
    op.create_index("ix_invites_club_id_accepted_at_revoked_at", "invites", ['club_id', 'accepted_at', 'revoked_at'])
    op.create_table(
        "subscriptions",
        sa.Column("id", sa.Uuid(), primary_key=True, nullable=False),
        sa.Column("club_id", sa.Uuid(), sa.ForeignKey("clubs.id"), nullable=False),
        sa.Column("plan_code", sa.Enum('trial', 'starter', 'club', 'pro', 'premier', name='plan_code', native_enum=False, length=32, create_constraint=True), nullable=False),
        sa.Column("interval", sa.Enum('month', 'year', name='interval', native_enum=False, length=32, create_constraint=True), nullable=True),
        sa.Column("status", sa.Enum('trialing', 'active', 'past_due', 'canceled', 'unpaid', 'incomplete', 'incomplete_expired', 'trial_expired', name='status', native_enum=False, length=32, create_constraint=True), nullable=False),
        sa.Column("trial_started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("trial_ends_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("stripe_customer_id", sa.Unicode(64), nullable=True),
        sa.Column("stripe_subscription_id", sa.Unicode(64), nullable=True),
        sa.Column("stripe_price_lookup_key", sa.Unicode(80), nullable=True),
        sa.Column("current_period_start", sa.DateTime(timezone=True), nullable=True),
        sa.Column("current_period_end", sa.DateTime(timezone=True), nullable=True),
        sa.Column("cancel_at_period_end", sa.Boolean, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("club_id"),
    )
    op.create_index("uq_subscriptions_stripe_customer_id", "subscriptions", ['stripe_customer_id'], unique=True, sqlite_where=sa.text("stripe_customer_id IS NOT NULL"), mssql_where=sa.text("stripe_customer_id IS NOT NULL"))
    op.create_index("uq_subscriptions_stripe_subscription_id", "subscriptions", ['stripe_subscription_id'], unique=True, sqlite_where=sa.text("stripe_subscription_id IS NOT NULL"), mssql_where=sa.text("stripe_subscription_id IS NOT NULL"))
    op.create_table(
        "stripe_events",
        sa.Column("id", sa.Unicode(80), primary_key=True, nullable=False),
        sa.Column("type", sa.Unicode(80), nullable=False),
        sa.Column("club_id", sa.Uuid(), sa.ForeignKey("clubs.id"), nullable=True),
        sa.Column("received_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("processed_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_table(
        "courses",
        sa.Column("id", sa.Uuid(), primary_key=True, nullable=False),
        sa.Column("club_id", sa.Uuid(), sa.ForeignKey("clubs.id"), nullable=False),
        sa.Column("name", sa.Unicode(120), nullable=False),
        sa.Column("holes_count", sa.SmallInteger, nullable=False),
        sa.Column("archived_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("holes_count IN (9, 18)", name="holes_count"),
    )
    op.create_index("ix_courses_club_id_name", "courses", ['club_id', 'name'])
    op.create_table(
        "course_holes",
        sa.Column("id", sa.Uuid(), primary_key=True, nullable=False),
        sa.Column("club_id", sa.Uuid(), sa.ForeignKey("clubs.id"), nullable=False),
        sa.Column("course_id", sa.Uuid(), sa.ForeignKey("courses.id"), nullable=False),
        sa.Column("number", sa.SmallInteger, nullable=False),
        sa.Column("par", sa.SmallInteger, nullable=False),
        sa.Column("stroke_index", sa.SmallInteger, nullable=False),
        sa.UniqueConstraint("course_id", "number"),
        sa.CheckConstraint("par BETWEEN 3 AND 6", name="par"),
    )
    op.create_table(
        "tees",
        sa.Column("id", sa.Uuid(), primary_key=True, nullable=False),
        sa.Column("club_id", sa.Uuid(), sa.ForeignKey("clubs.id"), nullable=False),
        sa.Column("course_id", sa.Uuid(), sa.ForeignKey("courses.id"), nullable=False),
        sa.Column("name", sa.Unicode(60), nullable=False),
        sa.Column("colour", sa.Unicode(7), nullable=False),
        sa.Column("gender", sa.Enum('male', 'female', 'any', name='gender', native_enum=False, length=32, create_constraint=True), nullable=False),
        sa.Column("course_rating", sa.Numeric(4, 1), nullable=False),
        sa.Column("slope_rating", sa.SmallInteger, nullable=False),
        sa.Column("front9_course_rating", sa.Numeric(4, 1), nullable=True),
        sa.Column("front9_slope_rating", sa.SmallInteger, nullable=True),
        sa.Column("back9_course_rating", sa.Numeric(4, 1), nullable=True),
        sa.Column("back9_slope_rating", sa.SmallInteger, nullable=True),
        sa.Column("length_unit", sa.Enum('yards', 'metres', name='length_unit', native_enum=False, length=32, create_constraint=True), nullable=False),
        sa.Column("sort_order", sa.SmallInteger, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("course_id", "name"),
        sa.CheckConstraint("slope_rating BETWEEN 55 AND 155", name="slope_rating"),
    )
    op.create_index("ix_tees_club_id_course_id_sort_order", "tees", ['club_id', 'course_id', 'sort_order'])
    op.create_table(
        "tee_holes",
        sa.Column("id", sa.Uuid(), primary_key=True, nullable=False),
        sa.Column("club_id", sa.Uuid(), sa.ForeignKey("clubs.id"), nullable=False),
        sa.Column("tee_id", sa.Uuid(), sa.ForeignKey("tees.id"), nullable=False),
        sa.Column("number", sa.SmallInteger, nullable=False),
        sa.Column("length", sa.SmallInteger, nullable=False),
        sa.Column("par_override", sa.SmallInteger, nullable=True),
        sa.Column("stroke_index_override", sa.SmallInteger, nullable=True),
        sa.UniqueConstraint("tee_id", "number"),
    )
    op.create_table(
        "upload_intents",
        sa.Column("id", sa.Uuid(), primary_key=True, nullable=False),
        sa.Column("club_id", sa.Uuid(), sa.ForeignKey("clubs.id"), nullable=False),
        sa.Column("purpose", sa.Enum('scan', 'template_reference', name='purpose', native_enum=False, length=32, create_constraint=True), nullable=False),
        sa.Column("course_id", sa.Uuid(), sa.ForeignKey("courses.id"), nullable=True),
        sa.Column("blob_path", sa.Unicode(400), nullable=False),
        sa.Column("content_type", sa.Unicode(40), nullable=False),
        sa.Column("size_bytes", sa.Integer, nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("consumed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_by_user_id", sa.Uuid(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("blob_path"),
    )
    op.create_index("ix_upload_intents_club_id_consumed_at_created_at", "upload_intents", ['club_id', 'consumed_at', 'created_at'])
    op.create_table(
        "competitions",
        sa.Column("id", sa.Uuid(), primary_key=True, nullable=False),
        sa.Column("club_id", sa.Uuid(), sa.ForeignKey("clubs.id"), nullable=False),
        sa.Column("name", sa.Unicode(120), nullable=False),
        sa.Column("played_on", sa.Date, nullable=False),
        sa.Column("course_id", sa.Uuid(), sa.ForeignKey("courses.id"), nullable=False),
        sa.Column("format", sa.Enum('stroke', 'stableford', 'par_bogey', name='format', native_enum=False, length=32, create_constraint=True), nullable=False),
        sa.Column("scoring_basis", sa.Enum('net', 'gross', name='scoring_basis', native_enum=False, length=32, create_constraint=True), nullable=False),
        sa.Column("allowance_pct", sa.SmallInteger, nullable=False),
        sa.Column("holes", sa.SmallInteger, nullable=False),
        sa.Column("nine", sa.Enum('front', 'back', name='nine', native_enum=False, length=32, create_constraint=True), nullable=True),
        sa.Column("pcc", sa.SmallInteger, nullable=False),
        sa.Column("status", sa.Enum('open', 'closed', 'published', name='status', native_enum=False, length=32, create_constraint=True), nullable=False),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_by_user_id", sa.Uuid(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("pcc BETWEEN -1 AND 3", name="pcc"),
    )
    op.create_index("ix_competitions_club_id_played_on", "competitions", ['club_id', 'played_on'])
    op.create_index("ix_competitions_club_id_status", "competitions", ['club_id', 'status'])
    op.create_table(
        "competition_tees",
        sa.Column("id", sa.Uuid(), primary_key=True, nullable=False),
        sa.Column("club_id", sa.Uuid(), sa.ForeignKey("clubs.id"), nullable=False),
        sa.Column("competition_id", sa.Uuid(), sa.ForeignKey("competitions.id"), nullable=False),
        sa.Column("tee_id", sa.Uuid(), sa.ForeignKey("tees.id"), nullable=False),
        sa.Column("sort_order", sa.SmallInteger, nullable=False),
        sa.UniqueConstraint("competition_id", "tee_id"),
    )
    op.create_table(
        "competition_divisions",
        sa.Column("id", sa.Uuid(), primary_key=True, nullable=False),
        sa.Column("club_id", sa.Uuid(), sa.ForeignKey("clubs.id"), nullable=False),
        sa.Column("competition_id", sa.Uuid(), sa.ForeignKey("competitions.id"), nullable=False),
        sa.Column("name", sa.Unicode(60), nullable=False),
        sa.Column("min_handicap_index", sa.Numeric(4, 1), nullable=False),
        sa.Column("max_handicap_index", sa.Numeric(4, 1), nullable=False),
        sa.Column("sort_order", sa.SmallInteger, nullable=False),
    )
    op.create_index("ix_competition_divisions_competition_id_sort_order", "competition_divisions", ['competition_id', 'sort_order'])
    op.create_table(
        "golfers",
        sa.Column("id", sa.Uuid(), primary_key=True, nullable=False),
        sa.Column("club_id", sa.Uuid(), sa.ForeignKey("clubs.id"), nullable=False),
        sa.Column("display_name", sa.Unicode(120), nullable=False),
        sa.Column("normalized_name", sa.Unicode(120), nullable=False),
        sa.Column("first_name", sa.Unicode(60), nullable=True),
        sa.Column("last_name", sa.Unicode(60), nullable=True),
        sa.Column("membership_number", sa.Unicode(40), nullable=True),
        sa.Column("gender", sa.Enum('male', 'female', 'unspecified', name='gender', native_enum=False, length=32, create_constraint=True), nullable=False),
        sa.Column("handicap_index", sa.Numeric(4, 1), nullable=True),
        sa.Column("home_club_name", sa.Unicode(120), nullable=True),
        sa.Column("email", sa.Unicode(320), nullable=True),
        sa.Column("active", sa.Boolean, nullable=False),
        sa.Column("erased_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("handicap_index BETWEEN -10.0 AND 54.0", name="handicap_index"),
    )
    op.create_index("ix_golfers_club_id_normalized_name", "golfers", ['club_id', 'normalized_name'])
    op.create_index("ix_golfers_club_id_active", "golfers", ['club_id', 'active'])
    op.create_index("uq_golfers_club_id_membership_number", "golfers", ['club_id', 'membership_number'], unique=True, sqlite_where=sa.text("membership_number IS NOT NULL"), mssql_where=sa.text("membership_number IS NOT NULL"))
    op.create_table(
        "golfer_aliases",
        sa.Column("id", sa.Uuid(), primary_key=True, nullable=False),
        sa.Column("club_id", sa.Uuid(), sa.ForeignKey("clubs.id"), nullable=False),
        sa.Column("golfer_id", sa.Uuid(), sa.ForeignKey("golfers.id"), nullable=False),
        sa.Column("alias", sa.Unicode(120), nullable=False),
        sa.Column("normalized_alias", sa.Unicode(120), nullable=False),
        sa.Column("source", sa.Enum('manual', 'learned', 'import', name='source', native_enum=False, length=32, create_constraint=True), nullable=False),
        sa.Column("created_by_user_id", sa.Uuid(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("golfer_id", "normalized_alias"),
    )
    op.create_index("ix_golfer_aliases_club_id_normalized_alias", "golfer_aliases", ['club_id', 'normalized_alias'])
    op.create_table(
        "handicap_history",
        sa.Column("id", sa.Uuid(), primary_key=True, nullable=False),
        sa.Column("club_id", sa.Uuid(), sa.ForeignKey("clubs.id"), nullable=False),
        sa.Column("golfer_id", sa.Uuid(), sa.ForeignKey("golfers.id"), nullable=False),
        sa.Column("handicap_index", sa.Numeric(4, 1), nullable=False),
        sa.Column("effective_date", sa.Date, nullable=False),
        sa.Column("source", sa.Enum('manual', 'import', 'card', name='source', native_enum=False, length=32, create_constraint=True), nullable=False),
        sa.Column("note", sa.Unicode(200), nullable=True),
        sa.Column("created_by_user_id", sa.Uuid(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_handicap_history_golfer_id_effective_date", "handicap_history", ['golfer_id', 'effective_date'])
    op.create_table(
        "templates",
        sa.Column("id", sa.Uuid(), primary_key=True, nullable=False),
        sa.Column("club_id", sa.Uuid(), sa.ForeignKey("clubs.id"), nullable=False),
        sa.Column("course_id", sa.Uuid(), sa.ForeignKey("courses.id"), nullable=False),
        sa.Column("version", sa.Integer, nullable=False),
        sa.Column("status", sa.Enum('draft', 'active', 'archived', name='status', native_enum=False, length=32, create_constraint=True), nullable=False),
        sa.Column("source", sa.Enum('manual', 'auto_layout', name='source', native_enum=False, length=32, create_constraint=True), nullable=False),
        sa.Column("reference_blob_path", sa.Unicode(400), nullable=False),
        sa.Column("reference_width", sa.Integer, nullable=False),
        sa.Column("reference_height", sa.Integer, nullable=False),
        sa.Column("definition", sa.JSON, nullable=False),
        sa.Column("created_by_user_id", sa.Uuid(), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("created_from_scan_id", sa.Uuid(), *_cyclic_fk(), nullable=True),
        sa.Column("activated_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("course_id", "version"),
    )
    op.create_index("uq_templates_course_id_active", "templates", ['course_id'], unique=True, sqlite_where=sa.text("status = 'active'"), mssql_where=sa.text("status = 'active'"))
    op.create_table(
        "scans",
        sa.Column("id", sa.Uuid(), primary_key=True, nullable=False),
        sa.Column("club_id", sa.Uuid(), sa.ForeignKey("clubs.id"), nullable=False),
        sa.Column("upload_id", sa.Uuid(), sa.ForeignKey("upload_intents.id"), nullable=False),
        sa.Column("status", sa.Enum('uploaded', 'processing', 'needs_review', 'auto_approved', 'approved', 'rejected', 'failed', name='status', native_enum=False, length=32, create_constraint=True), nullable=False),
        sa.Column("course_id", sa.Uuid(), sa.ForeignKey("courses.id"), nullable=True),
        sa.Column("tee_id", sa.Uuid(), sa.ForeignKey("tees.id"), nullable=True),
        sa.Column("template_id", sa.Uuid(), sa.ForeignKey("templates.id"), nullable=True),
        sa.Column("competition_id", sa.Uuid(), sa.ForeignKey("competitions.id"), nullable=True),
        sa.Column("played_on", sa.Date, nullable=True),
        sa.Column("score_mode_requested", sa.Unicode(20), nullable=False),
        sa.Column("score_mode", sa.Enum('gross', 'stableford_points', name='score_mode', native_enum=False, length=32, create_constraint=True), nullable=True),
        sa.Column("holes_played", sa.SmallInteger, nullable=True),
        sa.Column("nine", sa.Enum('front', 'back', name='nine', native_enum=False, length=32, create_constraint=True), nullable=True),
        sa.Column("blob_path", sa.Unicode(400), nullable=False),
        sa.Column("content_type", sa.Unicode(40), nullable=False),
        sa.Column("size_bytes", sa.Integer, nullable=True),
        sa.Column("image_width", sa.Integer, nullable=True),
        sa.Column("image_height", sa.Integer, nullable=True),
        sa.Column("sha256", sa.Unicode(64), nullable=True),
        sa.Column("phash", sa.Unicode(16), nullable=True),
        sa.Column("duplicate_of_scan_id", sa.Uuid(), sa.ForeignKey("scans.id"), nullable=True),
        sa.Column("quality", sa.JSON, nullable=True),
        sa.Column("homography", sa.JSON, nullable=True),
        sa.Column("warnings", sa.JSON, nullable=False),
        sa.Column("extraction_blob_path", sa.Unicode(400), nullable=True),
        sa.Column("ocr_model", sa.Unicode(80), nullable=True),
        sa.Column("vision_model", sa.Unicode(80), nullable=True),
        sa.Column("client_capture_id", sa.Uuid(), nullable=True),
        sa.Column("rejected_reason", sa.Enum('quality_blur', 'quality_glare', 'quality_no_card', 'illegible', 'duplicate', 'not_a_scorecard', 'other', name='rejected_reason', native_enum=False, length=32, create_constraint=True), nullable=True),
        sa.Column("rejected_note", sa.Unicode(500), nullable=True),
        sa.Column("error_code", sa.Unicode(64), nullable=True),
        sa.Column("error_detail", sa.Unicode(2000), nullable=True),
        sa.Column("attempt_count", sa.SmallInteger, nullable=False),
        sa.Column("uploaded_by_user_id", sa.Uuid(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("reviewed_by_user_id", sa.Uuid(), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("processing_started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("processing_finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("cells_total", sa.Integer, nullable=True),
        sa.Column("cells_corrected", sa.Integer, nullable=True),
        sa.Column("image_deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("upload_id"),
    )
    op.create_index("ix_scans_club_id_status_created_at", "scans", ['club_id', 'status', 'created_at'])
    op.create_index("ix_scans_club_id_competition_id", "scans", ['club_id', 'competition_id'])
    op.create_index("ix_scans_club_id_created_at", "scans", ['club_id', 'created_at'])
    op.create_index("ix_scans_club_id_phash", "scans", ['club_id', 'phash'])
    op.create_index("ix_scans_club_id_approved_at", "scans", ['club_id', 'approved_at'])
    op.create_index("ix_scans_club_id_sha256", "scans", ['club_id', 'sha256'])
    op.create_index("uq_scans_club_id_client_capture_id", "scans", ['club_id', 'client_capture_id'], unique=True, sqlite_where=sa.text("client_capture_id IS NOT NULL"), mssql_where=sa.text("client_capture_id IS NOT NULL"))
    if not _is_sqlite():
        op.create_foreign_key(_CYCLIC_FK, "templates", "scans", ["created_from_scan_id"], ["id"])
    op.create_table(
        "usage_events",
        sa.Column("id", sa.Uuid(), primary_key=True, nullable=False),
        sa.Column("club_id", sa.Uuid(), sa.ForeignKey("clubs.id"), nullable=False),
        sa.Column("scan_id", sa.Uuid(), sa.ForeignKey("scans.id"), nullable=True),
        sa.Column("kind", sa.Enum('scan', 'credit', 'grant', name='kind', native_enum=False, length=32, create_constraint=True), nullable=False),
        sa.Column("quantity", sa.Integer, nullable=False),
        sa.Column("period", sa.Unicode(7), nullable=False),
        sa.Column("plan_code", sa.Enum('trial', 'starter', 'club', 'pro', 'premier', name='plan_code', native_enum=False, length=32, create_constraint=True), nullable=False),
        sa.Column("is_overage", sa.Boolean, nullable=False),
        sa.Column("note", sa.Unicode(200), nullable=True),
        sa.Column("created_by_user_id", sa.Uuid(), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_usage_events_club_id_period", "usage_events", ['club_id', 'period'])
    op.create_index("uq_usage_events_scan_id_kind", "usage_events", ['scan_id', 'kind'], unique=True, sqlite_where=sa.text("scan_id IS NOT NULL"), mssql_where=sa.text("scan_id IS NOT NULL"))
    op.create_table(
        "usage_months",
        sa.Column("id", sa.Uuid(), primary_key=True, nullable=False),
        sa.Column("club_id", sa.Uuid(), sa.ForeignKey("clubs.id"), nullable=False),
        sa.Column("period", sa.Unicode(7), nullable=False),
        sa.Column("used_cards", sa.Integer, nullable=False),
        sa.Column("overage_cards", sa.Integer, nullable=False),
        sa.Column("overage_invoiced_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("stripe_invoice_id", sa.Unicode(64), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("club_id", "period"),
    )
    op.create_table(
        "scan_players",
        sa.Column("id", sa.Uuid(), primary_key=True, nullable=False),
        sa.Column("club_id", sa.Uuid(), sa.ForeignKey("clubs.id"), nullable=False),
        sa.Column("scan_id", sa.Uuid(), sa.ForeignKey("scans.id"), nullable=False),
        sa.Column("position", sa.SmallInteger, nullable=False),
        sa.Column("name_text", sa.Unicode(120), nullable=True),
        sa.Column("golfer_id", sa.Uuid(), sa.ForeignKey("golfers.id"), nullable=True),
        sa.Column("golfer_candidates", sa.JSON, nullable=False),
        sa.Column("auto_linked", sa.Boolean, nullable=False),
        sa.Column("tee_id", sa.Uuid(), sa.ForeignKey("tees.id"), nullable=True),
        sa.Column("status", sa.Enum('ok', 'no_return', 'disqualified', name='status', native_enum=False, length=32, create_constraint=True), nullable=False),
        sa.Column("handicap_index", sa.Numeric(4, 1), nullable=True),
        sa.Column("course_handicap", sa.SmallInteger, nullable=True),
        sa.Column("playing_handicap", sa.SmallInteger, nullable=True),
        sa.Column("handicap_source", sa.Enum('golfer_record', 'card', 'manual', 'none', name='handicap_source', native_enum=False, length=32, create_constraint=True), nullable=False),
        sa.Column("computed", sa.JSON, nullable=True),
        sa.Column("gross_total", sa.SmallInteger, nullable=True),
        sa.Column("net_total", sa.SmallInteger, nullable=True),
        sa.Column("points_total", sa.SmallInteger, nullable=True),
        sa.Column("par_bogey_total", sa.SmallInteger, nullable=True),
        sa.Column("adjusted_gross_score", sa.SmallInteger, nullable=True),
        sa.Column("score_differential", sa.Numeric(4, 1), nullable=True),
        sa.Column("reconciles", sa.Boolean, nullable=False),
        sa.Column("override_reason", sa.Unicode(200), nullable=True),
        sa.Column("marker_signed", sa.Boolean, nullable=True),
        sa.Column("player_signed", sa.Boolean, nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("scan_id", "position"),
    )
    op.create_index("ix_scan_players_club_id_golfer_id", "scan_players", ['club_id', 'golfer_id'])
    op.create_table(
        "scan_cells",
        sa.Column("id", sa.Uuid(), primary_key=True, nullable=False),
        sa.Column("club_id", sa.Uuid(), sa.ForeignKey("clubs.id"), nullable=False),
        sa.Column("scan_id", sa.Uuid(), sa.ForeignKey("scans.id"), nullable=False),
        sa.Column("player_position", sa.SmallInteger, nullable=True),
        sa.Column("kind", sa.Enum('name', 'hcp', 'score', 'points', 'out', 'in', 'total', 'net', 'points_out', 'points_in', 'points_total', 'date', 'marker_signature', 'player_signature', 'text', name='kind', native_enum=False, length=32, create_constraint=True), nullable=False),
        sa.Column("hole_number", sa.SmallInteger, nullable=True),
        sa.Column("field_key", sa.Unicode(60), nullable=True),
        sa.Column("cell_key", sa.Unicode(80), nullable=False),
        sa.Column("value", sa.Unicode(80), nullable=False),
        sa.Column("original_value", sa.Unicode(80), nullable=False),
        sa.Column("ocr_value", sa.Unicode(80), nullable=True),
        sa.Column("ocr_confidence", sa.Float, nullable=True),
        sa.Column("vision_value", sa.Unicode(80), nullable=True),
        sa.Column("confidence", sa.Float, nullable=False),
        sa.Column("band", sa.Enum('green', 'amber', 'red', name='band', native_enum=False, length=32, create_constraint=True), nullable=False),
        sa.Column("original_band", sa.Enum('green', 'amber', 'red', name='original_band', native_enum=False, length=32, create_constraint=True), nullable=False),
        sa.Column("signals", sa.JSON, nullable=False),
        sa.Column("polygon", sa.JSON, nullable=True),
        sa.Column("corrected", sa.Boolean, nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("scan_id", "cell_key", name="uq_scan_cells_key"),
    )
    op.create_index("ix_scan_cells_club_id_scan_id", "scan_cells", ['club_id', 'scan_id'])
    op.create_table(
        "corrections",
        sa.Column("id", sa.Uuid(), primary_key=True, nullable=False),
        sa.Column("club_id", sa.Uuid(), sa.ForeignKey("clubs.id"), nullable=False),
        sa.Column("scan_id", sa.Uuid(), sa.ForeignKey("scans.id"), nullable=False),
        sa.Column("cell_id", sa.Uuid(), sa.ForeignKey("scan_cells.id"), nullable=False),
        sa.Column("kind", sa.Enum('name', 'hcp', 'score', 'points', 'out', 'in', 'total', 'net', 'points_out', 'points_in', 'points_total', 'date', 'marker_signature', 'player_signature', 'text', name='kind', native_enum=False, length=32, create_constraint=True), nullable=False),
        sa.Column("hole_number", sa.SmallInteger, nullable=True),
        sa.Column("player_position", sa.SmallInteger, nullable=True),
        sa.Column("previous_value", sa.Unicode(80), nullable=False),
        sa.Column("new_value", sa.Unicode(80), nullable=False),
        sa.Column("original_value", sa.Unicode(80), nullable=False),
        sa.Column("original_confidence", sa.Float, nullable=False),
        sa.Column("original_band", sa.Enum('green', 'amber', 'red', name='original_band', native_enum=False, length=32, create_constraint=True), nullable=False),
        sa.Column("ocr_value", sa.Unicode(80), nullable=True),
        sa.Column("vision_value", sa.Unicode(80), nullable=True),
        sa.Column("template_id", sa.Uuid(), sa.ForeignKey("templates.id"), nullable=True),
        sa.Column("user_id", sa.Uuid(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_corrections_club_id_created_at", "corrections", ['club_id', 'created_at'])
    op.create_index("ix_corrections_scan_id", "corrections", ['scan_id'])
    op.create_table(
        "rounds",
        sa.Column("id", sa.Uuid(), primary_key=True, nullable=False),
        sa.Column("club_id", sa.Uuid(), sa.ForeignKey("clubs.id"), nullable=False),
        sa.Column("golfer_id", sa.Uuid(), sa.ForeignKey("golfers.id"), nullable=False),
        sa.Column("scan_id", sa.Uuid(), sa.ForeignKey("scans.id"), nullable=False),
        sa.Column("scan_player_id", sa.Uuid(), sa.ForeignKey("scan_players.id"), nullable=False),
        sa.Column("competition_id", sa.Uuid(), sa.ForeignKey("competitions.id"), nullable=True),
        sa.Column("course_id", sa.Uuid(), sa.ForeignKey("courses.id"), nullable=False),
        sa.Column("tee_id", sa.Uuid(), sa.ForeignKey("tees.id"), nullable=False),
        sa.Column("played_on", sa.Date, nullable=False),
        sa.Column("holes_played", sa.SmallInteger, nullable=False),
        sa.Column("nine", sa.Enum('front', 'back', name='nine', native_enum=False, length=32, create_constraint=True), nullable=True),
        sa.Column("status", sa.Enum('ok', 'no_return', 'disqualified', name='status', native_enum=False, length=32, create_constraint=True), nullable=False),
        sa.Column("handicap_index", sa.Numeric(4, 1), nullable=True),
        sa.Column("course_handicap", sa.SmallInteger, nullable=True),
        sa.Column("playing_handicap", sa.SmallInteger, nullable=True),
        sa.Column("allowance_pct", sa.SmallInteger, nullable=False),
        sa.Column("gross_total", sa.SmallInteger, nullable=True),
        sa.Column("net_total", sa.SmallInteger, nullable=True),
        sa.Column("stableford_points", sa.SmallInteger, nullable=True),
        sa.Column("par_bogey_total", sa.SmallInteger, nullable=True),
        sa.Column("adjusted_gross_score", sa.SmallInteger, nullable=True),
        sa.Column("score_differential", sa.Numeric(4, 1), nullable=True),
        sa.Column("pcc", sa.SmallInteger, nullable=False),
        sa.Column("hole_scores", sa.JSON, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("scan_player_id"),
    )
    op.create_index("ix_rounds_club_id_golfer_id_played_on", "rounds", ['club_id', 'golfer_id', 'played_on'])
    op.create_index("ix_rounds_club_id_competition_id", "rounds", ['club_id', 'competition_id'])
    op.create_index("ix_rounds_club_id_played_on", "rounds", ['club_id', 'played_on'])
    op.create_table(
        "webhook_endpoints",
        sa.Column("id", sa.Uuid(), primary_key=True, nullable=False),
        sa.Column("club_id", sa.Uuid(), sa.ForeignKey("clubs.id"), nullable=False),
        sa.Column("url", sa.Unicode(500), nullable=False),
        sa.Column("secret", sa.Unicode(80), nullable=False),
        sa.Column("events", sa.JSON, nullable=False),
        sa.Column("active", sa.Boolean, nullable=False),
        sa.Column("failure_count", sa.Integer, nullable=False),
        sa.Column("last_success_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_failure_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_webhook_endpoints_club_id_active", "webhook_endpoints", ['club_id', 'active'])
    op.create_table(
        "webhook_deliveries",
        sa.Column("id", sa.Uuid(), primary_key=True, nullable=False),
        sa.Column("club_id", sa.Uuid(), sa.ForeignKey("clubs.id"), nullable=False),
        sa.Column("endpoint_id", sa.Uuid(), sa.ForeignKey("webhook_endpoints.id"), nullable=False),
        sa.Column("event_type", sa.Enum('scan.approved', 'scan.rejected', 'competition.published', 'ping', name='event_type', native_enum=False, length=32, create_constraint=True), nullable=False),
        sa.Column("payload", sa.JSON, nullable=False),
        sa.Column("status", sa.Enum('pending', 'succeeded', 'failed', name='status', native_enum=False, length=32, create_constraint=True), nullable=False),
        sa.Column("attempts", sa.SmallInteger, nullable=False),
        sa.Column("last_status_code", sa.SmallInteger, nullable=True),
        sa.Column("last_error", sa.Unicode(500), nullable=True),
        sa.Column("next_attempt_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_webhook_deliveries_club_id_endpoint_id_created_at", "webhook_deliveries", ['club_id', 'endpoint_id', 'created_at'])
    op.create_table(
        "audit_log",
        sa.Column("id", sa.Uuid(), primary_key=True, nullable=False),
        sa.Column("club_id", sa.Uuid(), sa.ForeignKey("clubs.id"), nullable=True),
        sa.Column("user_id", sa.Uuid(), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("action", sa.Unicode(64), nullable=False),
        sa.Column("entity_type", sa.Unicode(40), nullable=False),
        sa.Column("entity_id", sa.Uuid(), nullable=True),
        sa.Column("data", sa.JSON, nullable=False),
        sa.Column("ip", sa.Unicode(45), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_audit_log_club_id_created_at", "audit_log", ['club_id', 'created_at'])
    op.create_index("ix_audit_log_club_id_entity_type_entity_id", "audit_log", ['club_id', 'entity_type', 'entity_id'])


def downgrade() -> None:
    if not _is_sqlite():
        op.drop_constraint(_CYCLIC_FK, "templates", type_="foreignkey")
    op.drop_table("audit_log")
    op.drop_table("webhook_deliveries")
    op.drop_table("webhook_endpoints")
    op.drop_table("rounds")
    op.drop_table("corrections")
    op.drop_table("scan_cells")
    op.drop_table("scan_players")
    op.drop_table("usage_months")
    op.drop_table("usage_events")
    op.drop_table("scans")
    op.drop_table("templates")
    op.drop_table("handicap_history")
    op.drop_table("golfer_aliases")
    op.drop_table("golfers")
    op.drop_table("competition_divisions")
    op.drop_table("competition_tees")
    op.drop_table("competitions")
    op.drop_table("upload_intents")
    op.drop_table("tee_holes")
    op.drop_table("tees")
    op.drop_table("course_holes")
    op.drop_table("courses")
    op.drop_table("stripe_events")
    op.drop_table("subscriptions")
    op.drop_table("invites")
    op.drop_table("memberships")
    op.drop_table("clubs")
    op.drop_table("users")

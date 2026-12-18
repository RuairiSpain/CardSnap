"""Platform dashboard rollups, club feedback, leaderboard share links (ADR-0027, ADR-0028, ADR-0029).

Revision ID: 0002_dashboard_feedback_leaderboards
Revises: 0001_initial
Create Date: 2026-12-18

Adds `feedback`, `platform_daily_stats`, `leaderboard_shares`, `users.is_platform_support` and the cross-tenant
indexes the dashboard needs (`scans.created_at`, `scans.approved_at`, `clubs.country`). Hand-checked for Azure SQL:
no cascades; the unique (day, club_id) index allows exactly one NULL-club marker row per day on SQL Server.
"""

# ruff: noqa: E501
from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0002_dashboard_feedback_leaderboards"
down_revision = "0001_initial"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("users") as batch:
        batch.add_column(sa.Column("is_platform_support", sa.Boolean, nullable=False, server_default=sa.false()))
    op.create_index("ix_clubs_country", "clubs", ["country"])
    op.create_index("ix_scans_created_at", "scans", ["created_at"])
    op.create_index("ix_scans_approved_at", "scans", ["approved_at"])

    op.create_table(
        "feedback",
        sa.Column("id", sa.Uuid(), primary_key=True, nullable=False),
        sa.Column("club_id", sa.Uuid(), sa.ForeignKey("clubs.id"), nullable=False),
        sa.Column("user_id", sa.Uuid(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("rating", sa.SmallInteger, nullable=False),
        sa.Column("nps", sa.SmallInteger, nullable=True),
        sa.Column("category", sa.Enum('bug', 'feature_request', 'accuracy', 'billing', 'other', name='category', native_enum=False, length=32, create_constraint=True), nullable=False),
        sa.Column("comment", sa.UnicodeText, nullable=True),
        sa.Column("route", sa.Unicode(80), nullable=True),
        sa.Column("app_version", sa.Unicode(40), nullable=True),
        sa.Column("locale", sa.Enum('en', 'es', 'fr', 'de', 'it', 'pt', 'nl', 'sv', name='locale', native_enum=False, length=32, create_constraint=True), nullable=True),
        sa.Column("status", sa.Enum('new', 'triaged', 'planned', 'done', 'wont_fix', name='status', native_enum=False, length=32, create_constraint=True), nullable=False),
        sa.Column("admin_note", sa.UnicodeText, nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("rating BETWEEN 1 AND 5", name="rating"),
        sa.CheckConstraint("nps IS NULL OR nps BETWEEN 0 AND 10", name="nps"),
    )
    op.create_index("ix_feedback_club_id_created_at", "feedback", ["club_id", "created_at"])
    op.create_index("ix_feedback_status_created_at", "feedback", ["status", "created_at"])
    op.create_index("ix_feedback_user_id_created_at", "feedback", ["user_id", "created_at"])

    op.create_table(
        "platform_daily_stats",
        sa.Column("id", sa.Uuid(), primary_key=True, nullable=False),
        sa.Column("day", sa.Date, nullable=False),
        sa.Column("club_id", sa.Uuid(), sa.ForeignKey("clubs.id"), nullable=True),
        sa.Column("scans_created", sa.Integer, nullable=False),
        sa.Column("scans_approved", sa.Integer, nullable=False),
        sa.Column("scans_auto_approved", sa.Integer, nullable=False),
        sa.Column("cells_total", sa.Integer, nullable=False),
        sa.Column("cells_corrected", sa.Integer, nullable=False),
        sa.Column("confidence_sum", sa.Float, nullable=False),
        sa.Column("feedback_count", sa.Integer, nullable=False),
        sa.Column("rating_sum", sa.Integer, nullable=False),
        sa.Column("ratings_satisfied", sa.Integer, nullable=False),
        sa.Column("nps_count", sa.Integer, nullable=False),
        sa.Column("nps_promoters", sa.Integer, nullable=False),
        sa.Column("nps_detractors", sa.Integer, nullable=False),
        sa.Column("computed_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_platform_daily_stats_day_club_id", "platform_daily_stats", ["day", "club_id"], unique=True)
    op.create_index("ix_platform_daily_stats_club_id_day", "platform_daily_stats", ["club_id", "day"])

    op.create_table(
        "leaderboard_shares",
        sa.Column("id", sa.Uuid(), primary_key=True, nullable=False),
        sa.Column("club_id", sa.Uuid(), sa.ForeignKey("clubs.id"), nullable=False),
        sa.Column("competition_id", sa.Uuid(), sa.ForeignKey("competitions.id"), nullable=False),
        sa.Column("token_hash", sa.Unicode(64), nullable=False),
        sa.Column("created_by_user_id", sa.Uuid(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_viewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("view_count", sa.Integer, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("token_hash"),
    )
    op.create_index("ix_leaderboard_shares_club_id_competition_id", "leaderboard_shares", ["club_id", "competition_id"])


def downgrade() -> None:
    op.drop_table("leaderboard_shares")
    op.drop_table("platform_daily_stats")
    op.drop_table("feedback")
    op.drop_index("ix_scans_approved_at", "scans")
    op.drop_index("ix_scans_created_at", "scans")
    op.drop_index("ix_clubs_country", "clubs")
    with op.batch_alter_table("users") as batch:
        # SQL Server refuses to drop a column that still has its server default constraint.
        batch.drop_column("is_platform_support", mssql_drop_default=True)

"""Durable transactional outbox for scan and webhook queue messages."""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0003_durable_outbox"
down_revision = "0002_dashboard_feedback_leaderboards"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "outbox_messages",
        sa.Column("id", sa.Uuid(), primary_key=True, nullable=False),
        sa.Column("club_id", sa.Uuid(), sa.ForeignKey("clubs.id"), nullable=False),
        sa.Column("kind", sa.Unicode(20), nullable=False),
        sa.Column("payload", sa.JSON, nullable=False),
        sa.Column("available_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("attempts", sa.SmallInteger, nullable=False),
        sa.Column("locked_until", sa.DateTime(timezone=True), nullable=True),
        sa.Column("claim_token", sa.Uuid(), nullable=True),
        sa.Column("dispatched_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_error", sa.Unicode(500), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("kind IN ('scan', 'webhook')", name="ck_outbox_messages_kind"),
    )
    op.create_index(
        "ix_outbox_messages_dispatch",
        "outbox_messages",
        ["dispatched_at", "available_at", "locked_until"],
    )


def downgrade() -> None:
    op.drop_index("ix_outbox_messages_dispatch", table_name="outbox_messages")
    op.drop_table("outbox_messages")

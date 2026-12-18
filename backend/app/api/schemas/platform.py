"""Request bodies for feedback, leaderboard shares and the platform dashboard (API.md §15-§17)."""

from __future__ import annotations

from datetime import datetime

from pydantic import Field

from app.api.schemas.common import Strict
from app.domain import feedback as feedback_rules
from app.domain.enums import FeedbackCategory, FeedbackStatus, Locale


class FeedbackCreate(Strict):
    rating: int = Field(ge=1, le=5)
    nps: int | None = Field(default=None, ge=0, le=10)
    category: FeedbackCategory
    # Measured after sanitising too (domain.feedback); the raw cap leaves room for CRLF line endings.
    comment: str | None = Field(default=None, max_length=feedback_rules.COMMENT_MAX * 2)
    route: str | None = Field(default=None, max_length=feedback_rules.ROUTE_MAX)
    app_version: str | None = Field(default=None, max_length=feedback_rules.APP_VERSION_MAX)
    locale: Locale | None = None


class FeedbackPatch(Strict):
    status: FeedbackStatus | None = None
    admin_note: str | None = Field(default=None, max_length=feedback_rules.ADMIN_NOTE_MAX)


class ShareCreate(Strict):
    expires_at: datetime | None = None

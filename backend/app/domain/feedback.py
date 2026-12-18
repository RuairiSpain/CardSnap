"""Club feedback rules (SPEC §3.13, ADR-0028): validation and plain-text sanitising. Stdlib only.

Comments are stored as plain text. Control characters (except newline and tab) are removed and the length is capped;
HTML is *not* stripped here because every renderer escapes it (Vue text interpolation, CSV quoting).
"""

from __future__ import annotations

import re
import unicodedata

from app.domain.enums import FeedbackStatus

COMMENT_MAX = 2000
ADMIN_NOTE_MAX = 2000
ROUTE_MAX = 80
APP_VERSION_MAX = 40
SATISFIED_MIN_RATING = 4
_ROUTE_RE = re.compile(r"^[A-Za-z0-9._:-]{1,80}$")
_VERSION_RE = re.compile(r"^[A-Za-z0-9.+_-]{1,40}$")
_BLANK_LINES = re.compile(r"\n{3,}")


class FeedbackError(ValueError):
    def __init__(self, field: str, message: str) -> None:
        super().__init__(message)
        self.field = field


def clean_text(value: str | None, limit: int) -> str | None:
    """Normalise (NFC), drop control characters, collapse runs of blank lines, trim; None when empty."""
    if value is None:
        return None
    text = unicodedata.normalize("NFC", value).replace("\r\n", "\n").replace("\r", "\n")
    text = "".join(ch for ch in text if ch in "\n\t" or unicodedata.category(ch)[0] != "C")
    text = _BLANK_LINES.sub("\n\n", text).strip()
    if len(text) > limit:
        raise FeedbackError("comment", f"must be at most {limit} characters")
    return text or None


def validate_rating(rating: int) -> int:
    if not 1 <= rating <= 5:
        raise FeedbackError("rating", "rating must be 1-5")
    return rating


def validate_nps(score: int | None) -> int | None:
    if score is not None and not 0 <= score <= 10:
        raise FeedbackError("nps", "nps must be 0-10")
    return score


def clean_route(value: str | None) -> str | None:
    """Only a route *name* (e.g. "competition-detail") is kept, never a path with ids or query strings."""
    if not value:
        return None
    return value if _ROUTE_RE.match(value) else None


def clean_app_version(value: str | None) -> str | None:
    if not value:
        return None
    return value if _VERSION_RE.match(value) else None


def is_satisfied(rating: int) -> bool:
    return rating >= SATISFIED_MIN_RATING


def transition_allowed(current: FeedbackStatus, new: FeedbackStatus) -> bool:
    """Triage may move freely between states, but closed items reopen only to `triaged` (not back to `new`)."""
    if new is FeedbackStatus.NEW:
        return current is FeedbackStatus.NEW
    return True

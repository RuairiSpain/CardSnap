"""Opaque base64url-JSON cursors (API.md §0.4). Stable ordering uses `id` as the tie-breaker."""

from __future__ import annotations

import base64
import json
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Generic, TypeVar

import sqlalchemy as sa
from sqlalchemy.orm import Session

from app.core.errors import AppError

T = TypeVar("T")
DEFAULT_LIMIT = 50
MAX_LIMIT = 200


@dataclass(frozen=True)
class Page(Generic[T]):
    items: list[T]
    next_cursor: str | None


def encode_cursor(offset: int) -> str:
    return base64.urlsafe_b64encode(json.dumps({"o": offset}).encode()).decode().rstrip("=")


def decode_cursor(cursor: str | None) -> int:
    if not cursor:
        return 0
    try:
        padded = cursor + "=" * (-len(cursor) % 4)
        offset = int(json.loads(base64.urlsafe_b64decode(padded.encode()))["o"])
    except (ValueError, KeyError, TypeError) as exc:
        raise AppError("bad_request", "Invalid cursor") from exc
    if offset < 0:
        raise AppError("bad_request", "Invalid cursor")
    return offset


def paginate(session: Session, stmt: sa.Select[tuple[T]], limit: int, cursor: str | None) -> Page[T]:
    offset = decode_cursor(cursor)
    rows: Sequence[T] = list(session.scalars(stmt.offset(offset).limit(limit + 1)))
    has_more = len(rows) > limit
    items = list(rows[:limit])
    return Page(items, encode_cursor(offset + limit) if has_more else None)

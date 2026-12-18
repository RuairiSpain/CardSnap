"""GDPR erasure helpers for JSON documents that embed golfer data (SPEC §3.11, FR-6.5). Stdlib only."""

from __future__ import annotations

from typing import Any

ERASED_NAME = "Erased golfer"
# Keys that carry personal data next to a "golfer_id" (or "id" inside a "golfer" object).
PERSONAL_KEYS: dict[str, Any] = {
    "display_name": ERASED_NAME,
    "golfer_display_name": ERASED_NAME,
    "name_text": None,
    "first_name": None,
    "last_name": None,
    "membership_number": None,
    "email": None,
    "home_club_name": None,
}


def scrub_golfer(document: Any, golfer_id: str) -> tuple[Any, bool]:
    """Return a copy of `document` with the personal fields of `golfer_id` replaced, and whether anything changed.

    A dict belongs to the golfer when its "golfer_id" equals the id, or when it is the value of a "golfer" key and its
    "id" equals the id (ScanPlayer/Round/Leaderboard/GolferExport shapes of API.md).
    """
    changed = False

    def walk(node: Any, is_golfer_object: bool = False) -> Any:
        nonlocal changed
        if isinstance(node, list):
            return [walk(item) for item in node]
        if not isinstance(node, dict):
            return node
        owner = str(node.get("golfer_id")) == golfer_id or (is_golfer_object and str(node.get("id")) == golfer_id)
        result: dict[str, Any] = {}
        for key, value in node.items():
            if owner and key in PERSONAL_KEYS:
                replacement = PERSONAL_KEYS[key]
                changed = changed or value != replacement
                result[key] = replacement
            else:
                result[key] = walk(value, key == "golfer")
        return result

    return walk(document), changed

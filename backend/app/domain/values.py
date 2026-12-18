"""Cell value normalisation, parsing and edit validation (SPEC §4.6, API.md §6.6)."""

from __future__ import annotations

import re
from decimal import Decimal

from app.domain.enums import NUMERIC_KINDS, CellKind

PICKUP_TOKENS: frozenset[str] = frozenset({"", "NR", "-", "X"})
_DASHES = {"\u2014": "-", "\u2013": "-", "_": "-"}
_LETTER_DIGITS = {"O": "0", "L": "1", "I": "1", "S": "5"}
_NUMERIC_EDIT_RE = re.compile(r"^(|\d{1,3}|NR|nr|-|X|x)$")
_HCP_EDIT_RE = re.compile(r"^(\+?\d{1,2}(\.\d)?)?$")
_HCP_RE = re.compile(r"^([+-]?)(\d{1,2})(?:\.(\d))?$")
TEXT_MAX_LEN = 80


def _map_dashes(s: str) -> str:
    for src, dst in _DASHES.items():
        s = s.replace(src, dst)
    return s


def _map_letters(token: str, extra_allowed: str = "") -> str:
    """Map O/l/I/S to digits only when the token is otherwise made of digits."""
    has_digit = any(ch.isdigit() for ch in token)
    if not has_digit:
        return token
    if all(ch.isdigit() or ch in _LETTER_DIGITS or ch in extra_allowed for ch in token):
        return "".join(_LETTER_DIGITS.get(ch, ch) for ch in token)
    return token


def normalize_value(raw: str | None, kind: CellKind) -> str | None:
    """Normalise an OCR or vision value for comparison and storage."""
    if raw is None:
        return None
    if kind is CellKind.HCP:
        return normalize_hcp(raw)
    if kind not in NUMERIC_KINDS:
        return " ".join(raw.split())
    s = _map_dashes(raw.strip().upper()).replace(" ", "")
    if s in PICKUP_TOKENS:
        return s
    s = _map_letters(s, extra_allowed=".").replace(".", "")
    if s.isdigit():
        return str(int(s))
    return s


def normalize_hcp(raw: str) -> str:
    """Card notation: plus handicaps keep a leading '+', integers drop a '.0'."""
    s = _map_dashes(raw.strip().upper()).replace(" ", "").replace(",", ".")
    if s in PICKUP_TOKENS:
        return ""
    s = _map_letters(s, extra_allowed=".+-")
    match = _HCP_RE.match(s)
    if not match:
        return s
    sign, whole, tenth = match.groups()
    body = str(int(whole)) if not tenth or tenth == "0" else f"{int(whole)}.{tenth}"
    return f"+{body}" if sign and body != "0" else body


def is_pickup(value: str | None) -> bool:
    return value is not None and value.strip().upper() in PICKUP_TOKENS


def parse_int(value: str | None) -> int | None:
    if value is None:
        return None
    s = value.strip()
    return int(s) if s.isdigit() else None


def parse_hcp(value: str | None) -> Decimal | None:
    """'+2.3' -> Decimal('-2.3'); '12' -> Decimal('12'); invalid/blank -> None."""
    if value is None:
        return None
    match = _HCP_RE.match(normalize_hcp(value))
    if not match:
        return None
    sign, whole, tenth = match.groups()
    number = Decimal(f"{whole}.{tenth or 0}")
    return -number if sign else number


def format_hcp(value: Decimal) -> str:
    """Inverse of parse_hcp: Decimal('-2.3') -> '+2.3'."""
    text = normalize_hcp(f"{abs(value):.1f}")
    return f"+{text}" if value < 0 else text


def is_valid_edit(kind: CellKind, value: str) -> bool:
    if kind is CellKind.HCP:
        return bool(_HCP_EDIT_RE.match(value))
    if kind in NUMERIC_KINDS:
        return bool(_NUMERIC_EDIT_RE.match(value))
    return len(value) <= TEXT_MAX_LEN

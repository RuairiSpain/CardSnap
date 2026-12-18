"""Duplicate card detection by SHA-256 and 64-bit dHash Hamming distance (SPEC X2)."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass


def hamming(a_hex: str, b_hex: str) -> int:
    return (int(a_hex, 16) ^ int(b_hex, 16)).bit_count()


@dataclass(frozen=True)
class Fingerprint:
    scan_id: str
    phash: str | None
    sha256: str | None


def find_duplicate(target: Fingerprint, candidates: Sequence[Fingerprint], max_distance: int) -> str | None:
    """An equal SHA wins; otherwise the nearest dHash within `max_distance`."""
    others = [c for c in candidates if c.scan_id != target.scan_id]
    if target.sha256:
        for c in others:
            if c.sha256 == target.sha256:
                return c.scan_id
    if not target.phash:
        return None
    best: tuple[int, str] | None = None
    for c in others:
        if not c.phash:
            continue
        distance = hamming(target.phash, c.phash)
        if distance <= max_distance and (best is None or distance < best[0]):
            best = (distance, c.scan_id)
    return best[1] if best else None

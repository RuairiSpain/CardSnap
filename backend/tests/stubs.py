"""Test doubles for ports that need native libraries (OpenCV) or the network."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, field

from app.domain.template_geometry import IDENTITY
from app.services.ports import Alignment, DeskewResult, Point, QualityReport


@dataclass
class StubAligner:
    blur: float = 200.0
    glare: float = 0.001
    card_found: bool = True
    inliers: int | None = 300
    deskew_ok: bool = True
    ink: float = 0.2
    decode_error: bool = False
    phashes: dict[bytes, str] = field(default_factory=dict)
    align_calls: int = 0

    def assess_quality(self, image: bytes) -> QualityReport:
        if self.decode_error:
            raise ValueError("image_decode_failed")
        quad: tuple[Point, ...] | None = ((0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0)) if self.card_found else None
        return QualityReport(self.blur, self.glare, quad, 2000, 1250)

    def deskew_card(self, image: bytes) -> DeskewResult | None:
        return DeskewResult(b"REF:" + image, 2000, 1250) if self.deskew_ok else None

    def align(self, photo: bytes, reference: bytes) -> Alignment | None:
        self.align_calls += 1
        if self.inliers is None:
            return None
        return Alignment(homography=IDENTITY, inliers=self.inliers, aligned_image=photo)

    def phash(self, image: bytes) -> str:
        return self.phashes.get(image) or hashlib.sha256(image).hexdigest()[:16]

    def ink_ratio(self, image: bytes, polygon: list[Point]) -> float:
        return self.ink


class RecordingSender:
    def __init__(self, status: int = 200, error: Exception | None = None) -> None:
        self.status = status
        self.error = error
        self.calls: list[tuple[str, bytes, dict[str, str]]] = []

    def post(self, url: str, body: bytes, headers: dict[str, str], timeout_s: float) -> int:
        self.calls.append((url, body, headers))
        if self.error is not None:
            raise self.error
        return self.status


def public_resolver(host: str, port: int, **_: object) -> list[tuple[object, ...]]:
    return [(2, 1, 6, "", ("93.184.216.34", port))]

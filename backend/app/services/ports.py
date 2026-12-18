"""Ports (hexagonal architecture): Protocols implemented by adapters, plus their data classes (ARCHITECTURE §2.1)."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any, Protocol

from app.domain.layout_inference import LayoutCell, LayoutTable

Point = tuple[float, float]

__all__ = ["LayoutCell", "LayoutTable"]


# --- data classes ---------------------------------------------------------------------------------


@dataclass(frozen=True)
class ScanJob:
    scan_id: str
    club_id: str
    reason: str
    enqueued_at: str

    def to_dict(self) -> dict[str, str]:
        return {"scan_id": self.scan_id, "club_id": self.club_id, "reason": self.reason, "enqueued_at": self.enqueued_at}

    @classmethod
    def make(cls, scan_id: object, club_id: object, reason: str, now: datetime) -> ScanJob:
        return cls(str(scan_id), str(club_id), reason, now.astimezone(UTC).isoformat().replace("+00:00", "Z"))


@dataclass(frozen=True)
class WebhookJob:
    delivery_id: str
    club_id: str

    def to_dict(self) -> dict[str, str]:
        return {"delivery_id": self.delivery_id, "club_id": self.club_id}


@dataclass(frozen=True)
class OcrWord:
    text: str
    polygon: tuple[Point, ...]
    confidence: float


@dataclass(frozen=True)
class OcrResult:
    words: tuple[OcrWord, ...]
    model: str = ""


@dataclass(frozen=True)
class LayoutResult:
    tables: tuple[LayoutTable, ...]
    model: str = ""


@dataclass(frozen=True)
class VisionHole:
    hole: int
    score: str | None
    points: str | None


@dataclass(frozen=True)
class VisionPlayer:
    position: int
    name: str
    handicap: str | None
    holes: tuple[VisionHole, ...]
    out: str | None = None
    in_: str | None = None
    total: str | None = None
    points_out: str | None = None
    points_in: str | None = None
    points_total: str | None = None
    signature_present: bool | None = None


@dataclass(frozen=True)
class VisionResult:
    players: tuple[VisionPlayer, ...]
    marker_signature_present: bool | None = None
    date: str | None = None
    competition_name: str | None = None
    model: str = ""
    logprobs: Mapping[str, float] = field(default_factory=dict)


@dataclass(frozen=True)
class QualityReport:
    blur_score: float
    glare_ratio: float
    card_quad: tuple[Point, ...] | None
    width: int
    height: int


@dataclass(frozen=True)
class DeskewResult:
    image: bytes
    width: int
    height: int


@dataclass(frozen=True)
class Alignment:
    homography: tuple[tuple[float, float, float], ...]
    inliers: int
    aligned_image: bytes


@dataclass(frozen=True)
class BillingEvent:
    id: str
    type: str
    data: Mapping[str, Any]


@dataclass(frozen=True)
class StripeSubscriptionInfo:
    id: str
    customer_id: str
    status: str
    lookup_key: str | None
    current_period_start: int | None
    current_period_end: int | None
    cancel_at_period_end: bool
    club_id: str | None


@dataclass(frozen=True)
class Identity:
    subject: str
    email: str
    name: str
    platform_admin: bool = False


# --- errors raised by adapters -------------------------------------------------------------------


class AdapterError(Exception):
    """Transient failure of an external service; `code` becomes scans.error_code after the last attempt."""

    code = "internal_error"


class OcrUnavailableError(AdapterError):
    code = "ocr_unavailable"


class VisionUnavailableError(AdapterError):
    code = "vision_unavailable"


class AlignmentError(AdapterError):
    code = "alignment_error"


class ImageMissingError(AdapterError):
    code = "image_missing"


class BlobNotFoundError(ImageMissingError):
    pass


class BillingSignatureError(Exception):
    pass


class BillingNotConfiguredError(Exception):
    pass


# --- protocols ------------------------------------------------------------------------------------


class BlobStore(Protocol):
    def create_upload_url(self, path: str, content_type: str, expires_in: timedelta) -> str: ...
    def create_read_url(self, path: str, expires_in: timedelta) -> str: ...
    def get_bytes(self, path: str) -> bytes: ...
    def put_bytes(self, path: str, data: bytes, content_type: str) -> None: ...
    def exists(self, path: str) -> tuple[bool, int]: ...
    def delete(self, path: str) -> None: ...


class JobQueue(Protocol):
    def enqueue_scan(self, job: ScanJob) -> None: ...
    def enqueue_webhook(self, job: WebhookJob, delay: timedelta | None = None) -> None: ...


class OcrEngine(Protocol):
    # `source_path` is the blob path of the original upload; only the fakes use it (sidecar files).
    def read(self, image: bytes, source_path: str | None = None) -> OcrResult: ...
    def layout(self, image: bytes, source_path: str | None = None) -> LayoutResult: ...


class VisionReader(Protocol):
    def read_card(
        self, image: bytes, template_summary: str, players_hint: int | None, source_path: str | None = None
    ) -> VisionResult | None: ...


class ImageAligner(Protocol):
    def assess_quality(self, image: bytes) -> QualityReport: ...
    def deskew_card(self, image: bytes) -> DeskewResult | None: ...
    def align(self, photo: bytes, reference: bytes) -> Alignment | None: ...
    def phash(self, image: bytes) -> str: ...
    def ink_ratio(self, image: bytes, polygon: list[Point]) -> float: ...


class Billing(Protocol):
    def create_checkout_session(
        self,
        *,
        club_id: str,
        customer_id: str | None,
        email: str,
        lookup_key: str,
        currency: str,
        success_url: str,
        cancel_url: str,
    ) -> str: ...
    def create_portal_session(self, *, customer_id: str, return_url: str) -> str: ...
    def parse_webhook(self, payload: bytes, signature: str) -> BillingEvent: ...
    def get_subscription(self, subscription_id: str) -> StripeSubscriptionInfo: ...
    def invoice_overage(
        self, *, customer_id: str, lookup_key: str, quantity: int, period: str, idempotency_key: str
    ) -> str: ...


class Authenticator(Protocol):
    def authenticate(self, headers: Mapping[str, str]) -> Identity: ...


class EmailSender(Protocol):
    def send(self, to: str, subject: str, html: str, text: str) -> None: ...


class WebhookSender(Protocol):
    def post(self, url: str, body: bytes, headers: dict[str, str], timeout_s: float) -> int: ...

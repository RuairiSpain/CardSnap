"""Direct-to-blob upload intents (API.md §4, ADR-0014) and server-side image validation (ADR-0025)."""

from __future__ import annotations

import uuid
from datetime import timedelta
from typing import Any

from app.core.clock import ensure_utc, iso
from app.core.errors import AppError
from app.core.image_safety import ImageRejectedError, sanitize_image
from app.db.models import UploadIntent
from app.domain.enums import Role, UploadPurpose, role_at_least
from app.services.base import Service
from app.services.course_service import CourseService
from app.services.usage_service import UsageService

MAX_UPLOAD_BYTES = 10_485_760
UPLOAD_MAX_AGE = timedelta(hours=24)
_EXT = {"image/jpeg": "jpg", "image/png": "png"}


class UploadService(Service):
    def create(self, purpose: UploadPurpose, content_type: str, size_bytes: int, course_id: uuid.UUID | None) -> dict[str, Any]:
        if purpose is UploadPurpose.TEMPLATE_REFERENCE:
            if not role_at_least(self.actor.role, Role.ADMIN):
                raise AppError("forbidden_role", "Template uploads require admin")
            if course_id is None:
                raise AppError("validation_error", details={"errors": [{"loc": ["body", "course_id"], "type": "missing"}]})
        if course_id is not None:
            self.other(CourseService).get(course_id)
        if purpose is UploadPurpose.SCAN:
            self.other(UsageService).check()
        now = self.now()
        upload_id = uuid.uuid4()
        ext = _EXT[content_type]
        if purpose is UploadPurpose.SCAN:
            path = f"{self.settings.blob_container_scans}/{self.club_id}/{now:%Y}/{now:%m}/{upload_id}.{ext}"
        else:
            path = f"{self.settings.blob_container_templates}/{self.club_id}/{course_id}/uploads/{upload_id}.{ext}"
        ttl = self.container.upload_ttl
        self.repo(UploadIntent).add(
            UploadIntent(
                id=upload_id,
                purpose=purpose,
                course_id=course_id,
                blob_path=path,
                content_type=content_type,
                size_bytes=size_bytes,
                expires_at=now + ttl,
                created_by_user_id=self.actor.user_id,
            )
        )
        self.session.flush()
        return {
            "upload_id": str(upload_id),
            "upload_url": self.container.blobs.create_upload_url(path, content_type, ttl),
            "method": "PUT",
            "headers": {"x-ms-blob-type": "BlockBlob", "Content-Type": content_type},
            "blob_path": path,
            "expires_at": iso(now + ttl),
        }

    def consume(self, upload_id: uuid.UUID, purpose: UploadPurpose) -> tuple[UploadIntent, int]:
        """Validate an intent for use by a scan or template; returns the intent and the actual blob size."""
        intent = self.repo(UploadIntent).get(upload_id)
        if intent is None or intent.purpose is not purpose:
            raise AppError("upload_not_found")
        if intent.consumed_at is not None:
            raise AppError("upload_already_used")
        if ensure_utc(intent.created_at) + UPLOAD_MAX_AGE < self.now():
            raise AppError("upload_expired")
        found, size = self.container.blobs.exists(intent.blob_path)
        if not found or size <= 0:
            raise AppError("upload_blob_missing")
        if size > MAX_UPLOAD_BYTES:
            raise AppError("validation_error", "Uploaded blob exceeds 10 MB", {"errors": [{"loc": ["blob"], "type": "too_large"}]})
        return intent, size

    def mark_consumed(self, intent: UploadIntent) -> None:
        intent.consumed_at = self.now()

    def read_image(self, blob_path: str, declared_type: str) -> bytes:
        """Download an uploaded image and, with UPLOAD_IMAGE_VALIDATION=strict, validate and re-encode it (magic bytes,
        polyglots, pixel budget, EXIF/GPS strip). The sanitised bytes replace the stored blob, so no original upload
        with metadata survives. Raises ImageRejectedError (the caller maps it to its own error/rejection)."""
        data = self.container.blobs.get_bytes(blob_path)
        if self.settings.upload_image_validation != "strict":
            return data
        clean = sanitize_image(data, declared_type, max_bytes=MAX_UPLOAD_BYTES, max_pixels=self.settings.max_image_pixels)
        if clean.data != data:
            # Same path and declared type: a PNG stays PNG, a JPEG stays JPEG (sanitize_image only converts
            # WebP/HEIC, which the declared-type check has already refused for these intents).
            self.container.blobs.put_bytes(blob_path, clean.data, clean.content_type)
        return clean.data

    def read_template_image(self, intent: UploadIntent) -> bytes:
        try:
            return self.read_image(intent.blob_path, intent.content_type)
        except ImageRejectedError as exc:
            raise AppError(
                "template_reference_invalid", "The uploaded file is not an acceptable image", {"reason": exc.reason}
            ) from exc

"""Versioned scorecard templates (API.md §8, SPEC FR-3)."""

from __future__ import annotations

import uuid
from typing import Any

from app.core.errors import AppError
from app.db.models import Correction, Scan, Template
from app.domain.enums import ScanStatus, TemplateSource, TemplateStatus, UploadPurpose, WarningCode
from app.domain.template_geometry import validate_definition
from app.services.auto_layout import AutoLayoutService
from app.services.base import Service
from app.services.course_service import CourseService
from app.services.upload_service import UploadService
from app.services.views import template_view

EMPTY_DEFINITION: dict[str, Any] = {"schema_version": 1, "fields": [], "grids": []}


def check_definition(definition: dict[str, Any]) -> None:
    issues = validate_definition(definition)
    if issues:
        raise AppError("template_definition_invalid", details={"errors": [i.to_dict() for i in issues]})


class TemplateService(Service):
    def get(self, template_id: uuid.UUID) -> Template:
        return self.repo(Template).require(template_id, "template")

    def view(self, template: Template, *, definition: bool = True) -> dict[str, Any]:
        return template_view(template, self.container.blobs, self.now(), self.container.read_ttl, definition=definition)

    def list(self, course_id: uuid.UUID) -> list[dict[str, Any]]:
        self.other(CourseService).get(course_id)
        templates = self.repo(Template).list(Template.course_id == course_id, order_by=[Template.version.desc()])
        return [self.view(t, definition=False) for t in templates]

    def _next_version(self, course_id: uuid.UUID) -> int:
        versions = [t.version for t in self.repo(Template).list(Template.course_id == course_id)]
        return max(versions, default=0) + 1

    def create_from_image(
        self,
        course_id: uuid.UUID,
        image: bytes,
        *,
        source: TemplateSource,
        definition: dict[str, Any] | None,
        created_from_scan_id: uuid.UUID | None = None,
    ) -> Template:
        """De-skew the blank card, store the reference image and create a draft version."""
        deskewed = self.container.aligner.deskew_card(image)
        if deskewed is None:
            raise AppError("template_reference_invalid", "No card found in the image")
        template_id = uuid.uuid4()
        path = f"{self.settings.blob_container_templates}/{self.club_id}/{course_id}/{template_id}/reference.jpg"
        self.container.blobs.put_bytes(path, deskewed.image, "image/jpeg")
        template = self.repo(Template).add(
            Template(
                id=template_id,
                course_id=course_id,
                version=self._next_version(course_id),
                status=TemplateStatus.DRAFT,
                source=source,
                reference_blob_path=path,
                reference_width=deskewed.width,
                reference_height=deskewed.height,
                definition=definition or dict(EMPTY_DEFINITION),
                created_by_user_id=self.actor.user_id,
                created_from_scan_id=created_from_scan_id,
            )
        )
        self.session.flush()
        self.audit("template.created", "template", template.id, {"course_id": str(course_id), "source": source.value})
        return template

    def create(self, course_id: uuid.UUID, upload_id: uuid.UUID, definition: dict[str, Any] | None) -> Template:
        self.other(CourseService).get(course_id)
        if definition is not None:
            check_definition(definition)
        uploads = self.other(UploadService)
        intent, _ = uploads.consume(upload_id, UploadPurpose.TEMPLATE_REFERENCE)
        if intent.course_id != course_id:
            raise AppError("upload_not_found")
        image = uploads.read_template_image(intent)
        template = self.create_from_image(course_id, image, source=TemplateSource.MANUAL, definition=definition)
        uploads.mark_consumed(intent)
        return template

    def auto_layout(self, course_id: uuid.UUID, upload_id: uuid.UUID) -> Template:
        self.other(CourseService).get(course_id)
        uploads = self.other(UploadService)
        intent, _ = uploads.consume(upload_id, UploadPurpose.TEMPLATE_REFERENCE)
        if intent.course_id != course_id:
            raise AppError("upload_not_found")
        image = uploads.read_template_image(intent)
        deskewed = self.container.aligner.deskew_card(image)
        source_image = deskewed.image if deskewed is not None else image
        definition = self.other(AutoLayoutService).infer(source_image, course_id, source_path=intent.blob_path)
        template = self.create_from_image(course_id, image, source=TemplateSource.AUTO_LAYOUT, definition=definition)
        uploads.mark_consumed(intent)
        return template

    def _draft(self, template_id: uuid.UUID) -> Template:
        template = self.get(template_id)
        if template.status is not TemplateStatus.DRAFT:
            raise AppError("template_not_draft")
        return template

    def update(self, template_id: uuid.UUID, definition: dict[str, Any]) -> Template:
        template = self._draft(template_id)
        check_definition(definition)
        template.definition = definition
        self.audit("template.updated", "template", template.id, {"version": template.version})
        self.session.flush()
        return template

    def activate(self, template_id: uuid.UUID) -> Template:
        template = self._draft(template_id)
        check_definition(template.definition)
        if not template.definition.get("grids"):
            raise AppError("template_definition_invalid", details={"errors": [{"code": "too_few_holes", "path": "grids"}]})
        current = self.other(CourseService).active_template(template.course_id)
        if current is not None:
            current.status = TemplateStatus.ARCHIVED
            self.session.flush()
        template.status = TemplateStatus.ACTIVE
        template.activated_at = self.now()
        self.session.flush()
        self.audit("template.activated", "template", template.id, {"version": template.version})
        self._requeue_pending_scans(template)
        return template

    def _requeue_pending_scans(self, template: Template) -> None:
        scans = self.repo(Scan).list(
            Scan.course_id == template.course_id,
            Scan.status == ScanStatus.NEEDS_REVIEW,
            Scan.template_id == template.id,
        )
        for scan in scans:
            if not any(w.get("code") == WarningCode.TEMPLATE_DRAFT_PENDING for w in scan.warnings or []):
                continue
            scan.status = ScanStatus.PROCESSING
            self.enqueue_scan(scan.id, "template_activated")
        self.session.flush()

    def clone(self, template_id: uuid.UUID) -> Template:
        source = self.get(template_id)
        clone = self.repo(Template).add(
            Template(
                id=uuid.uuid4(),
                course_id=source.course_id,
                version=self._next_version(source.course_id),
                status=TemplateStatus.DRAFT,
                source=TemplateSource.MANUAL,
                reference_blob_path=source.reference_blob_path,
                reference_width=source.reference_width,
                reference_height=source.reference_height,
                definition=dict(source.definition),
                created_by_user_id=self.actor.user_id,
            )
        )
        self.session.flush()
        self.audit("template.created", "template", clone.id, {"cloned_from": str(source.id)})
        return clone

    def delete(self, template_id: uuid.UUID) -> None:
        template = self._draft(template_id)
        if self.repo(Scan).count(Scan.template_id == template.id) or self.repo(Correction).count(
            Correction.template_id == template.id
        ):
            raise AppError("template_in_use")
        shared = self.repo(Template).count(
            Template.reference_blob_path == template.reference_blob_path, Template.id != template.id
        )
        if not shared:
            self.container.blobs.delete(template.reference_blob_path)
        self.audit("template.deleted", "template", template.id, {"version": template.version})
        self.repo(Template).delete(template)
        self.session.flush()


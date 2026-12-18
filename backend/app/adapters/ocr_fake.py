"""Fake OCR: returns `<image path>.ocr.json` / `.layout.json` sidecars, or nothing (ARCHITECTURE §5.4)."""

from __future__ import annotations

import json

from app.adapters.sidecars import layout_from_dict, ocr_from_dict
from app.services.ports import BlobStore, LayoutResult, OcrResult


class FakeOcrEngine:
    def __init__(self, blobs: BlobStore) -> None:
        self.blobs = blobs

    def _sidecar(self, source_path: str | None, suffix: str) -> dict[str, object] | None:
        if not source_path:
            return None
        path = f"{source_path}{suffix}"
        found, _ = self.blobs.exists(path)
        if not found:
            return None
        data: dict[str, object] = json.loads(self.blobs.get_bytes(path))
        return data

    def read(self, image: bytes, source_path: str | None = None) -> OcrResult:
        data = self._sidecar(source_path, ".ocr.json")
        return ocr_from_dict(data) if data is not None else OcrResult(words=(), model="fake")

    def layout(self, image: bytes, source_path: str | None = None) -> LayoutResult:
        data = self._sidecar(source_path, ".layout.json")
        return layout_from_dict(data) if data is not None else LayoutResult(tables=(), model="fake")

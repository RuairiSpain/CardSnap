"""Azure AI Document Intelligence: prebuilt-read words and prebuilt-layout tables (ADR-0007)."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from azure.core.exceptions import AzureError

from app.domain.layout_inference import LayoutCell, LayoutTable
from app.domain.template_geometry import polygon_bbox
from app.services.ports import LayoutResult, OcrResult, OcrUnavailableError, OcrWord, Point


def _normalize(polygon: Sequence[float] | None, width: float, height: float) -> tuple[Point, ...]:
    values = list(polygon or [])
    return tuple((values[i] / width, values[i + 1] / height) for i in range(0, len(values) - 1, 2))


class AzureOcrEngine:
    def __init__(self, client: Any, read_model: str, layout_model: str) -> None:
        self.client = client
        self.read_model = read_model
        self.layout_model = layout_model

    @classmethod
    def from_settings(cls, endpoint: str, key: str, read_model: str, layout_model: str) -> AzureOcrEngine:
        from azure.ai.documentintelligence import DocumentIntelligenceClient

        credential: Any
        if key:
            from azure.core.credentials import AzureKeyCredential

            credential = AzureKeyCredential(key)
        else:
            from azure.identity import DefaultAzureCredential

            credential = DefaultAzureCredential()
        return cls(DocumentIntelligenceClient(endpoint=endpoint, credential=credential), read_model, layout_model)

    def _analyze(self, model: str, image: bytes) -> Any:
        try:
            poller = self.client.begin_analyze_document(model, body=image, content_type="application/octet-stream")
            return poller.result()
        except AzureError as exc:
            raise OcrUnavailableError(str(exc)) from exc

    def read(self, image: bytes, source_path: str | None = None) -> OcrResult:
        result = self._analyze(self.read_model, image)
        words: list[OcrWord] = []
        for page in (result.pages or [])[:1]:
            width, height = float(page.width or 1), float(page.height or 1)
            for word in page.words or []:
                words.append(OcrWord(word.content, _normalize(word.polygon, width, height), float(word.confidence or 0.0)))
        version = getattr(result, "api_version", None)
        return OcrResult(words=tuple(words), model=f"{self.read_model}@{version}" if version else self.read_model)

    def layout(self, image: bytes, source_path: str | None = None) -> LayoutResult:
        result = self._analyze(self.layout_model, image)
        pages = result.pages or []
        width = float(pages[0].width or 1) if pages else 1.0
        height = float(pages[0].height or 1) if pages else 1.0
        tables: list[LayoutTable] = []
        for table in result.tables or []:
            cells: list[LayoutCell] = []
            for cell in table.cells:
                regions = cell.bounding_regions or []
                if not regions:
                    continue
                points = _normalize(regions[0].polygon, width, height)
                if len(points) < 2:
                    continue
                cells.append(LayoutCell(cell.row_index, cell.column_index, cell.content or "", polygon_bbox(points)))
            tables.append(LayoutTable(table.row_count, table.column_count, tuple(cells)))
        return LayoutResult(tables=tuple(tables), model=self.layout_model)

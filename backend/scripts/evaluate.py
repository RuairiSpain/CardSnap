"""Cell-accuracy evaluation on labelled cards (manual run, real adapters; IMPLEMENTATION_PLAN §3.4).

Layout: tests/fixtures/eval/<name>.jpg + <name>.labels.json with {"course_template": "<template definition path>",
"cells": {"<cell_key>": "<true value>"}}. Uses the configured OCR/vision backends (set OCR_BACKEND=azure and
VISION_BACKEND=azure_openai for a real evaluation). Release gate: cell accuracy >= 98.5% after merge.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.core.container import get_container  # noqa: E402
from app.domain import merge, template_geometry  # noqa: E402
from app.domain.values import normalize_value  # noqa: E402
from app.services.pipeline import ocr_values, vision_values  # noqa: E402

EVAL_DIR = Path(__file__).resolve().parent.parent / "tests" / "fixtures" / "eval"
GATE = 0.985


def evaluate_card(image_path: Path) -> tuple[int, int]:
    container = get_container()
    labels = json.loads(image_path.with_suffix(".labels.json").read_text())
    definition = json.loads((EVAL_DIR / labels["course_template"]).read_text())
    image = image_path.read_bytes()
    specs = template_geometry.cell_specs(definition)
    ocr = container.ocr.read(image)
    vision = container.vision.read_card(image, template_geometry.summarize(definition), None)
    ocr_map, vision_map = ocr_values(ocr, specs), vision_values(vision)
    total = correct = 0
    for spec in specs:
        truth = labels["cells"].get(spec.key)
        if truth is None:
            continue
        raw = merge.RawCell(
            normalize_value(ocr_map.get(spec.key, ("", None))[0], spec.kind),
            normalize_value(vision_map.get(spec.key), spec.kind),
            ocr_map.get(spec.key, ("", None))[1],
        )
        value = merge.merge_value(raw, lambda _v: 1.0, lambda _v: 0.5)
        total += 1
        correct += int(value == normalize_value(truth, spec.kind))
    return correct, total


def main() -> int:
    cards = sorted(EVAL_DIR.glob("*.jpg"))
    if not cards:
        print(f"no labelled cards in {EVAL_DIR}")
        return 1
    correct = total = 0
    for card in cards:
        c, t = evaluate_card(card)
        correct, total = correct + c, total + t
        print(f"{card.name}: {c}/{t}")
    accuracy = correct / total if total else 0.0
    print(f"cell accuracy {accuracy:.4f} (gate {GATE})")
    return 0 if accuracy >= GATE else 2


if __name__ == "__main__":
    raise SystemExit(main())

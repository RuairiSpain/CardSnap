"""Guards around the vision LLM (docs/SECURITY.md "LLM / prompt injection", ADR-0025). Stdlib only.

Card images and the OCR text are untrusted *data*: handwriting can say "ignore previous instructions". The model is
called with a fixed system prompt, a strict JSON schema (`response_format=json_schema, strict=true`), temperature 0
and no tools, and its output is only ever used as candidate cell values: every string is cleaned and clipped here and
then parsed by the domain value parser; nothing from the model becomes a URL, a file path, SQL, HTML or a command.
"""

from __future__ import annotations

import unicodedata
from typing import Any

MAX_NAME = 80
MAX_VALUE = 12
MAX_META = 120
MAX_PROMPT_CONTEXT = 4000


def clean_text(value: Any, max_length: int) -> str:
    """str(), drop control/format characters (incl. bidi overrides and zero-width), collapse whitespace, clip."""
    raw = str(value).translate({ord("\n"): " ", ord("\r"): " ", ord("\t"): " "})
    text = "".join(ch for ch in raw if unicodedata.category(ch) not in ("Cc", "Cf", "Cs", "Co"))
    return " ".join(text.split())[:max_length]


def clean_optional(value: Any, max_length: int) -> str | None:
    return None if value is None else clean_text(value, max_length)


def bounded_int(value: Any, low: int, high: int) -> int:
    if isinstance(value, bool):
        raise ValueError("boolean is not an integer")
    number = int(value)
    if not low <= number <= high:
        raise ValueError(f"{number} outside {low}..{high}")
    return number


def prompt_context(text: str) -> str:
    """Server-built context (template summary) placed in the user turn: cleaned per line, no code fences, clipped."""
    lines = [clean_text(line, 200).replace("```", "") for line in text.splitlines()]
    return "\n".join(line for line in lines if line)[:MAX_PROMPT_CONTEXT]

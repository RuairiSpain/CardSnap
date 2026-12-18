"""CSV output: UTF-8 with BOM, comma separator, CRLF line ends, '.' decimals (API.md §10.6)."""

from __future__ import annotations

import csv
import io
import re
from collections.abc import Iterable, Sequence
from decimal import Decimal
from typing import Any


def _cell(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, Decimal):
        return format(value, "f")
    text = str(value)
    # Neutralise spreadsheet formula injection (OWASP): =, +, -, @, tab and CR at the start of a cell. Plain signed
    # numbers such as a plus handicap ("-2.3") stay numeric.
    return "'" + text if text[:1] in _FORMULA_PREFIXES and not _NUMBER.match(text) else text


_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")
_NUMBER = re.compile(r"^[+-]?\d+(\.\d+)?$")


def render_csv(header: Sequence[str], rows: Iterable[Sequence[Any]]) -> bytes:
    buffer = io.StringIO()
    writer = csv.writer(buffer, delimiter=",", lineterminator="\r\n")
    writer.writerow(header)
    for row in rows:
        writer.writerow([_cell(v) for v in row])
    return "\ufeff".encode() + buffer.getvalue().encode("utf-8")

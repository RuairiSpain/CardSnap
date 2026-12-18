"""Safe download file names and Content-Disposition headers (header injection / path tricks). Stdlib only."""

from __future__ import annotations

import re
import unicodedata
from urllib.parse import quote

MAX_FILENAME_LENGTH = 120
_UNSAFE = re.compile(r"[^A-Za-z0-9._-]+")


def safe_filename(name: str, default: str = "download") -> str:
    """ASCII-only, no path separators, control characters, quotes or leading dots; bounded length."""
    ascii_name = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode()
    cleaned = _UNSAFE.sub("_", ascii_name).strip("._")[:MAX_FILENAME_LENGTH].strip("._")
    return cleaned or default


def content_disposition(name: str, *, inline: bool = False, default: str = "download") -> str:
    """`attachment; filename="<ascii>"; filename*=UTF-8''<pct-encoded>` (RFC 6266 / RFC 5987)."""
    fallback = safe_filename(name, default)
    readable = "".join(ch for ch in unicodedata.normalize("NFC", name) if unicodedata.category(ch)[0] != "C")
    readable = readable.replace("/", "_").replace("\\", "_")[:MAX_FILENAME_LENGTH] or fallback
    kind = "inline" if inline else "attachment"
    return f"{kind}; filename=\"{fallback}\"; filename*=UTF-8''{quote(readable, safe='')}"

"""Filesystem BlobStore emulating SAS URLs with HMAC-signed `/_local-blob` links (ADR-0014)."""

from __future__ import annotations

import hashlib
import hmac
import time
from collections.abc import Callable
from datetime import timedelta
from pathlib import Path
from urllib.parse import quote, urlencode

from app.services.ports import BlobNotFoundError

_CT_SUFFIX = ".__content_type"


class LocalBlobStore:
    def __init__(self, root: str, signing_key: str, public_base_url: str, clock: Callable[[], float] | None = None) -> None:
        self.root = Path(root).resolve()
        self._key = signing_key.encode()
        self._base = public_base_url.rstrip("/")
        self._now = clock or time.time

    def _file(self, path: str) -> Path:
        target = (self.root / path).resolve()
        if target != self.root and self.root not in target.parents:
            raise ValueError("blob path escapes the storage root")
        return target

    def sign(self, path: str, permission: str, expires_at: int) -> str:
        message = f"{permission}:{path}:{expires_at}".encode()
        return hmac.new(self._key, message, hashlib.sha256).hexdigest()

    def verify(self, path: str, permission: str, sig: str, exp: int) -> bool:
        if exp < int(self._now()):
            return False
        return hmac.compare_digest(self.sign(path, permission, exp), sig)

    def _url(self, path: str, permission: str, expires_in: timedelta) -> str:
        exp = int(self._now() + expires_in.total_seconds())
        query = urlencode({"sig": self.sign(path, permission, exp), "exp": exp})
        return f"{self._base}/api/v1/_local-blob/{quote(path)}?{query}"

    def create_upload_url(self, path: str, content_type: str, expires_in: timedelta) -> str:
        return self._url(path, "w", expires_in)

    def create_read_url(self, path: str, expires_in: timedelta) -> str:
        return self._url(path, "r", expires_in)

    def get_bytes(self, path: str) -> bytes:
        target = self._file(path)
        if not target.is_file():
            raise BlobNotFoundError(path)
        return target.read_bytes()

    def get_content_type(self, path: str) -> str:
        meta = self._file(path + _CT_SUFFIX)
        return meta.read_text() if meta.is_file() else "application/octet-stream"

    def put_bytes(self, path: str, data: bytes, content_type: str) -> None:
        target = self._file(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        self._file(path + _CT_SUFFIX).write_text(content_type)

    def exists(self, path: str) -> tuple[bool, int]:
        target = self._file(path)
        if not target.is_file():
            return False, 0
        return True, target.stat().st_size

    def delete(self, path: str) -> None:
        self._file(path).unlink(missing_ok=True)
        self._file(path + _CT_SUFFIX).unlink(missing_ok=True)

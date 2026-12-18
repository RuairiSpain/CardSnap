"""In-memory BlobStore for tests."""

from __future__ import annotations

from datetime import timedelta
from urllib.parse import quote

from app.services.ports import BlobNotFoundError


class MemoryBlobStore:
    def __init__(self) -> None:
        self.blobs: dict[str, tuple[bytes, str]] = {}

    def create_upload_url(self, path: str, content_type: str, expires_in: timedelta) -> str:
        return f"memory://upload/{quote(path)}?ttl={int(expires_in.total_seconds())}"

    def create_read_url(self, path: str, expires_in: timedelta) -> str:
        return f"memory://read/{quote(path)}?ttl={int(expires_in.total_seconds())}"

    def get_bytes(self, path: str) -> bytes:
        if path not in self.blobs:
            raise BlobNotFoundError(path)
        return self.blobs[path][0]

    def get_content_type(self, path: str) -> str:
        if path not in self.blobs:
            raise BlobNotFoundError(path)
        return self.blobs[path][1]

    def put_bytes(self, path: str, data: bytes, content_type: str) -> None:
        self.blobs[path] = (data, content_type)

    def exists(self, path: str) -> tuple[bool, int]:
        if path not in self.blobs:
            return False, 0
        return True, len(self.blobs[path][0])

    def delete(self, path: str) -> None:
        self.blobs.pop(path, None)

"""Azure Blob Storage with user-delegation SAS signed by the managed identity (ADR-0014)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

from azure.core.exceptions import ResourceNotFoundError
from azure.storage.blob import (
    BlobSasPermissions,
    BlobServiceClient,
    ContentSettings,
    generate_blob_sas,
)

from app.services.ports import BlobNotFoundError

_KEY_LIFETIME = timedelta(hours=1)
_KEY_REFRESH_MARGIN = timedelta(minutes=20)


def split_path(path: str) -> tuple[str, str]:
    """'scans/<club>/2026/05/x.jpg' -> ('scans', '<club>/2026/05/x.jpg')."""
    container, _, name = path.partition("/")
    if not container or not name:
        raise ValueError(f"invalid blob path: {path}")
    return container, name


class AzureBlobStore:
    def __init__(self, service: BlobServiceClient, account_key: str | None = None) -> None:
        self.service = service
        self.account_name: str = service.account_name or ""
        self._account_key = account_key
        self._delegation_key: Any = None
        self._delegation_expiry: datetime | None = None

    @classmethod
    def from_settings(cls, account_name: str, connection_string: str) -> AzureBlobStore:
        if connection_string:
            service = BlobServiceClient.from_connection_string(connection_string)
            key = getattr(service.credential, "account_key", None)
            return cls(service, account_key=key)
        from azure.identity import DefaultAzureCredential

        url = f"https://{account_name}.blob.core.windows.net"
        return cls(BlobServiceClient(account_url=url, credential=DefaultAzureCredential()))

    def _user_delegation_key(self, now: datetime) -> Any:
        if self._delegation_key is None or self._delegation_expiry is None or now >= self._delegation_expiry - _KEY_REFRESH_MARGIN:
            expiry = now + _KEY_LIFETIME
            self._delegation_key = self.service.get_user_delegation_key(now - timedelta(minutes=5), expiry)
            self._delegation_expiry = expiry
        return self._delegation_key

    def _sas_url(self, path: str, permission: BlobSasPermissions, expires_in: timedelta) -> str:
        container, name = split_path(path)
        now = datetime.now(UTC)
        common: dict[str, Any] = {
            "account_name": self.account_name,
            "container_name": container,
            "blob_name": name,
            "permission": permission,
            "expiry": now + expires_in,
            "start": now - timedelta(minutes=5),
        }
        if self._account_key:
            # Connection-string mode is for Azurite only (plain http on localhost).
            token = generate_blob_sas(account_key=self._account_key, **common)
        else:
            token = generate_blob_sas(user_delegation_key=self._user_delegation_key(now), protocol="https", **common)
        blob = self.service.get_blob_client(container, name)
        return f"{blob.url}?{token}"

    def create_upload_url(self, path: str, content_type: str, expires_in: timedelta) -> str:
        """Write-only SAS for exactly one blob: `create` only (no `write`), so the blob can be uploaded once but never
        overwritten, read, listed or deleted with it; https only; user-delegation key (no account keys); short expiry.
        Content type and size cannot be enforced by a SAS, so the API re-checks both server-side (UploadService.consume
        and app.core.image_safety) before anything reads the image."""
        return self._sas_url(path, BlobSasPermissions(create=True), expires_in)

    def create_read_url(self, path: str, expires_in: timedelta) -> str:
        return self._sas_url(path, BlobSasPermissions(read=True), expires_in)

    def _client(self, path: str) -> Any:
        container, name = split_path(path)
        return self.service.get_blob_client(container, name)

    def get_bytes(self, path: str) -> bytes:
        try:
            return bytes(self._client(path).download_blob().readall())
        except ResourceNotFoundError as exc:
            raise BlobNotFoundError(path) from exc

    def put_bytes(self, path: str, data: bytes, content_type: str) -> None:
        self._client(path).upload_blob(data, overwrite=True, content_settings=ContentSettings(content_type=content_type))

    def exists(self, path: str) -> tuple[bool, int]:
        try:
            props = self._client(path).get_blob_properties()
        except ResourceNotFoundError:
            return False, 0
        return True, int(props.size)

    def delete(self, path: str) -> None:
        try:
            self._client(path).delete_blob(delete_snapshots="include")
        except ResourceNotFoundError:
            return

"""Authenticated encryption of small secrets at rest (webhook signing secrets), ADR-0025.

AES-256-GCM with a 96-bit random nonce and associated data that binds a ciphertext to its row (club + endpoint id),
so a sealed value copied to another row does not decrypt. Keys come from WEBHOOK_SECRET_KEYS, a Key Vault reference in
Azure, formatted `kid:base64key[,kid:base64key...]`; the first key encrypts, every listed key decrypts (rotation:
prepend a new key, rotate secrets, then drop the old key).

Sealed format (fits the 80-character `webhook_endpoints.secret` column for 24-byte secrets):
    e1.<kid>.<base64url(nonce || ciphertext || tag)>

`cryptography` is a declared runtime dependency (requirements.txt); the import is guarded so stdlib-only tooling can
import this module, and using a box without it fails closed.
"""

from __future__ import annotations

import base64
import binascii
import hashlib
import os
import re
from collections.abc import Mapping

try:
    from cryptography.exceptions import InvalidTag
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
except ImportError:  # the runtime pins cryptography; see the module docstring
    AESGCM = None  # type: ignore[assignment,misc]
    InvalidTag = ValueError  # type: ignore[assignment,misc]

PREFIX = "e1"
NONCE_BYTES = 12
_KID = re.compile(r"^[a-z0-9]{1,6}$")
# Deterministic key for APP_ENV=local/ci only (runtime_guard rejects an empty WEBHOOK_SECRET_KEYS in Azure).
DEV_KEYRING = "dev:" + base64.b64encode(hashlib.sha256(b"cardsnap-local-dev-webhook-key").digest()).decode()


class SecretBoxError(Exception):
    """The keyring is invalid, or a sealed value is malformed, uses an unknown key or fails authentication."""


def _b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).decode().rstrip("=")


def _unb64url(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def parse_keyring(raw: str) -> tuple[str, dict[str, bytes]]:
    """Parse `kid:base64key,...` into (active kid, {kid: 32-byte key})."""
    keys: dict[str, bytes] = {}
    active = ""
    for item in (part.strip() for part in raw.split(",")):
        if not item:
            continue
        kid, sep, encoded = item.partition(":")
        kid = kid.strip()
        if not sep or not _KID.match(kid):
            raise SecretBoxError("key ids must be 1-6 lowercase letters/digits, as kid:base64key")
        try:
            key = base64.b64decode(encoded.strip(), validate=True)
        except (binascii.Error, ValueError) as exc:
            raise SecretBoxError(f"key {kid} is not valid base64") from exc
        if len(key) != 32:
            raise SecretBoxError(f"key {kid} must be 32 bytes (AES-256)")
        if kid in keys:
            raise SecretBoxError(f"duplicate key id {kid}")
        keys[kid] = key
        active = active or kid
    if not keys:
        raise SecretBoxError("no encryption keys configured")
    return active, keys


class SecretBox:
    def __init__(self, keys: Mapping[str, bytes], active: str) -> None:
        if AESGCM is None:
            raise SecretBoxError("the cryptography package is required for secret encryption")
        if active not in keys:
            raise SecretBoxError("active key id is not in the keyring")
        self._ciphers = {kid: AESGCM(key) for kid, key in keys.items()}
        self.active = active

    @classmethod
    def from_config(cls, raw: str) -> SecretBox:
        active, keys = parse_keyring(raw)
        return cls(keys, active)

    def seal(self, plaintext: bytes, aad: bytes) -> str:
        nonce = os.urandom(NONCE_BYTES)
        sealed = self._ciphers[self.active].encrypt(nonce, plaintext, aad)
        return f"{PREFIX}.{self.active}.{_b64url(nonce + sealed)}"

    def open(self, token: str, aad: bytes) -> bytes:
        prefix, _, rest = token.partition(".")
        kid, _, body = rest.partition(".")
        if prefix != PREFIX or not body:
            raise SecretBoxError("not a sealed value")
        cipher = self._ciphers.get(kid)
        if cipher is None:
            raise SecretBoxError(f"unknown key id {kid}")
        try:
            raw = _unb64url(body)
        except (binascii.Error, ValueError) as exc:
            raise SecretBoxError("malformed sealed value") from exc
        if len(raw) <= NONCE_BYTES + 16:
            raise SecretBoxError("malformed sealed value")
        try:
            return bytes(cipher.decrypt(raw[:NONCE_BYTES], raw[NONCE_BYTES:], aad))
        except InvalidTag as exc:
            raise SecretBoxError("sealed value failed authentication") from exc

    def needs_rotation(self, token: str) -> bool:
        """True for values sealed with a key other than the active one."""
        return not token.startswith(f"{PREFIX}.{self.active}.")


def is_sealed(value: str) -> bool:
    return value.startswith(PREFIX + ".")

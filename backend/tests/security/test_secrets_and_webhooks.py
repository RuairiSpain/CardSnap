"""Webhook secrets at rest (app.core.secret_box), signing (app.core.webhook_signing) and SSRF rules (app.core.ssrf).

Stdlib + cryptography only: runs under pytest and tools/run_security_tests.py.
"""

from __future__ import annotations

import base64
import importlib.util
import inspect
import socket
import sys
import uuid

from app.core import secret_box as secret_box_module
from app.core.secret_box import DEV_KEYRING, SecretBox, SecretBoxError, is_sealed, parse_keyring
from app.core.ssrf import ALLOWED_PORTS, is_public_address, is_safe_webhook_url, resolve_public_target
from app.core.webhook_signing import (
    SECRET_PREFIX,
    new_secret,
    render_secret,
    secret_aad,
    secret_bytes,
    signature_header,
    verify_signature,
)
from tests.domain._helpers import raises

KEY_A = base64.b64encode(b"a" * 32).decode()
KEY_B = base64.b64encode(b"b" * 32).decode()


def _resolver(*addresses: str):  # type: ignore[no-untyped-def]
    def resolve(host: str, port: int, **_: object) -> list[tuple[object, ...]]:
        return [(socket.AF_INET6 if ":" in a else socket.AF_INET, socket.SOCK_STREAM, 6, "", (a, port)) for a in addresses]

    return resolve


# --- secret box ---------------------------------------------------------------------------------


def test_keyring_parsing() -> None:
    active, keys = parse_keyring(f" k2:{KEY_B} , k1:{KEY_A},")
    assert active == "k2" and set(keys) == {"k1", "k2"} and keys["k1"] == b"a" * 32
    for raw in ("", " , ", f"K1:{KEY_A}", f"toolongid:{KEY_A}", "k1", "k1:not base64!", f"k1:{base64.b64encode(b'x' * 16).decode()}", f"k1:{KEY_A},k1:{KEY_B}"):
        raises(SecretBoxError, parse_keyring, raw)
    assert parse_keyring(DEV_KEYRING)[0] == "dev"


def test_seal_round_trip_binding_and_rotation() -> None:
    box = SecretBox.from_config(f"k1:{KEY_A}")
    secret = new_secret()
    raw = secret_bytes(secret)
    assert len(raw) == 24 and secret.startswith(SECRET_PREFIX) and render_secret(raw) == secret
    club, endpoint = uuid.uuid4(), uuid.uuid4()
    sealed = box.seal(raw, secret_aad(club, endpoint))
    assert is_sealed(sealed) and not is_sealed(secret) and len(sealed) <= 80  # fits webhook_endpoints.secret
    assert secret not in sealed and box.seal(raw, b"x") != box.seal(raw, b"x")  # random nonce
    assert box.open(sealed, secret_aad(club, endpoint)) == raw
    # Bound to its row: the same ciphertext under another endpoint/club id does not decrypt.
    raises(SecretBoxError, box.open, sealed, secret_aad(club, uuid.uuid4()))
    tampered = sealed[:-2] + ("A" if sealed[-2] != "A" else "B") + sealed[-1]
    raises(SecretBoxError, box.open, tampered, secret_aad(club, endpoint))
    for bad in ("whsec_plain", "e1.k9." + sealed.split(".", 2)[2], "e1.k1.", "e1.k1.@@@@", "e1.k1.AAAA", "e1.k1.A"):
        raises(SecretBoxError, box.open, bad, b"")
    # Rotation: a new active key still opens values sealed with the old one.
    rotated = SecretBox.from_config(f"k2:{KEY_B},k1:{KEY_A}")
    assert rotated.open(sealed, secret_aad(club, endpoint)) == raw and rotated.needs_rotation(sealed)
    assert not rotated.needs_rotation(rotated.seal(raw, b""))
    raises(SecretBoxError, SecretBox, {"k1": b"a" * 32}, "k2")


def test_secret_box_fails_closed_without_cryptography() -> None:
    # Load a private copy of the module with the cryptography import blocked (the guarded-import branch).
    blocked = {name: sys.modules.get(name) for name in ("cryptography.exceptions", "cryptography.hazmat.primitives.ciphers.aead")}
    spec = importlib.util.spec_from_file_location("_secret_box_without_crypto", inspect.getfile(secret_box_module))
    assert spec is not None and spec.loader is not None
    copy = importlib.util.module_from_spec(spec)
    try:
        for name in blocked:
            sys.modules[name] = None  # type: ignore[assignment]
        spec.loader.exec_module(copy)
    finally:
        for name, module in blocked.items():
            if module is None:
                sys.modules.pop(name, None)
            else:
                sys.modules[name] = module
    assert copy.AESGCM is None
    raises(copy.SecretBoxError, copy.SecretBox.from_config, f"k1:{KEY_A}")
    saved = secret_box_module.AESGCM
    secret_box_module.AESGCM = None  # type: ignore[assignment]
    try:
        raises(SecretBoxError, SecretBox.from_config, f"k1:{KEY_A}")
    finally:
        secret_box_module.AESGCM = saved  # type: ignore[assignment]


# --- signatures -----------------------------------------------------------------------------------


def test_signature_and_replay_window() -> None:
    secret, body, now = new_secret(), b'{"id":"d1"}', 1_800_000_000
    header = signature_header(secret, now, body)
    assert header.startswith(f"t={now},v1=") and verify_signature(secret, header, body, now)
    assert verify_signature(secret, header, body, now + 300) and not verify_signature(secret, header, body, now + 301)
    assert not verify_signature(secret, header, body, now - 301)  # replayed / clock skew
    assert not verify_signature(secret, header, body + b" ", now)  # body tampered
    assert not verify_signature(new_secret(), header, body, now)  # wrong secret
    assert not verify_signature(secret, "v1=abc", body, now) and not verify_signature(secret, "t=x,v1=abc", body, now)
    rotated = f"{header},v1={'0' * 64}"
    assert verify_signature(secret, rotated, body, now)  # any matching v1 (secret rotation overlap)


# --- SSRF ---------------------------------------------------------------------------------------------


def test_ssrf_blocks_metadata_and_platform_endpoints() -> None:
    for address in ("168.63.129.16", "169.254.169.254", "100.100.100.200", "fd00:ec2::254", "::ffff:169.254.169.254", "::ffff:168.63.129.16"):
        assert not is_public_address(address), address
        assert not is_safe_webhook_url("https://hooks.example.com/", _resolver(address)), address
    assert is_public_address("168.63.129.17") and is_public_address("2606:4700:4700::1111")


def test_ssrf_url_rules() -> None:
    public = _resolver("93.184.216.34")
    assert ALLOWED_PORTS == {443, 8443}
    assert is_safe_webhook_url("https://hooks.example.com/x", public)
    assert is_safe_webhook_url("https://hooks.example.com:8443/x", public)
    for url in (
        "https://hooks.example.com:8080/x",  # non-standard port
        "https://hooks.example.com:22/",
        "https://localhost/",
        "https://metadata.google.internal/",
        "https://printer.local/",
        "https://intranet/",  # single-label host
        "https://hooks.example.com/" + "a" * 500,  # too long
        "https://hooks.example.com/a b",  # whitespace / control characters
        "https://hooks.example.com/\x00",
        "ftp://hooks.example.com/",
    ):
        assert not is_safe_webhook_url(url, public), url
    target = resolve_public_target("https://[2606:4700:4700::1111]/x", _resolver("2606:4700:4700::1111"))
    assert target is not None and target.address == "2606:4700:4700::1111"

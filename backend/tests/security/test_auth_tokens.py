"""JWT validation (app.adapters.auth_entra) and the JWKS cache (app.core.jwks), ADR-0025.

Stdlib + PyJWT/cryptography only: runs under pytest and tools/run_security_tests.py.
"""

from __future__ import annotations

import base64
import io
import json
import time
import urllib.request
from typing import Any

import jwt
from cryptography.hazmat.primitives.asymmetric import ec, rsa

from app.adapters.auth_entra import MAX_TOKEN_BYTES, EntraAuthenticator
from app.core import jwks as jwks_module
from app.core.errors import AppError
from app.core.jwks import JwksCache, JwksError, fetch_jwks
from tests.domain._helpers import raises

ISSUER = "https://tenant.ciamlogin.com/tid/v2.0"
AUDIENCE = "api-client-id"
_PRIVATE = rsa.generate_private_key(public_exponent=65537, key_size=2048)
_OTHER = rsa.generate_private_key(public_exponent=65537, key_size=2048)


def _jwk(private: Any, kid: str, **extra: Any) -> dict[str, Any]:
    data = json.loads(jwt.algorithms.RSAAlgorithm.to_jwk(private.public_key()))
    data.update({"kid": kid, "use": "sig", **extra})
    return data


class _Clock:
    def __init__(self, now: float = 1000.0) -> None:
        self.now = now

    def __call__(self) -> float:
        return self.now


class _Fetcher:
    def __init__(self, *documents: Any) -> None:
        self.documents = list(documents)
        self.calls = 0

    def __call__(self, url: str, timeout: float) -> dict[str, Any]:
        self.calls += 1
        doc = self.documents[min(self.calls, len(self.documents)) - 1]
        if isinstance(doc, Exception):
            raise doc
        return doc


def _auth(clock: Any = time.time, **kwargs: Any) -> EntraAuthenticator:
    keys = JwksCache("https://jwks.test/keys", fetcher=_Fetcher({"keys": [_jwk(_PRIVATE, "k1")]}))
    return EntraAuthenticator(
        ISSUER, [AUDIENCE, "api://api"], "https://jwks.test/keys", "access_as_user", keys, platform_admin_role="CardSnap.PlatformAdmin", clock=clock, **kwargs
    )


def _claims(**overrides: Any) -> dict[str, Any]:
    now = int(time.time())
    claims = {
        "iss": ISSUER,
        "aud": AUDIENCE,
        "sub": "sub-1",
        "oid": "oid-1",
        "exp": now + 600,
        "nbf": now - 5,
        "iat": now - 5,
        "scp": "access_as_user",
        "email": "Ana@Club.ES",
    }
    claims.update(overrides)
    return {k: v for k, v in claims.items() if v is not None}


def _token(private: Any = _PRIVATE, algorithm: str = "RS256", headers: dict[str, Any] | None = None, **claims: Any) -> str:
    return jwt.encode(_claims(**claims), private, algorithm=algorithm, headers={"kid": "k1", **(headers or {})})


def _code(auth: EntraAuthenticator, token: str) -> str:
    return str(getattr(raises(AppError, auth.authenticate, {"Authorization": f"Bearer {token}"}), "code", ""))


def _unsigned(header: dict[str, Any], claims: dict[str, Any]) -> str:
    enc = lambda d: base64.urlsafe_b64encode(json.dumps(d).encode()).decode().rstrip("=")  # noqa: E731
    return f"{enc(header)}.{enc(claims)}."


def test_valid_token_and_platform_role() -> None:
    auth = _auth()
    ident = auth.authenticate({"Authorization": f"Bearer {_token()}"})
    assert (ident.subject, ident.email, ident.platform_admin) == ("oid-1", "ana@club.es", False)
    admin = auth.authenticate({"Authorization": f"Bearer {_token(roles=['CardSnap.PlatformAdmin'], aud='api://api')}"})
    assert admin.platform_admin
    assert not auth.authenticate({"Authorization": f"Bearer {_token(roles='CardSnap.PlatformAdmin')}"}).platform_admin
    no_role = EntraAuthenticator(ISSUER, AUDIENCE, "", "", auth._jwks)
    assert not no_role.authenticate({"Authorization": f"Bearer {_token(roles=['CardSnap.PlatformAdmin'])}"}).platform_admin
    assert auth.authenticate({"Authorization": f"Bearer {_token(headers={'typ': 'at+jwt'})}"}).subject == "oid-1"


def test_algorithm_allow_list_rejects_none_and_hmac() -> None:
    auth = _auth()
    none_token = _unsigned({"alg": "none", "kid": "k1"}, _claims())
    assert _code(auth, none_token) == "token_invalid"
    # Classic confusion attack: HS256 signed with the RSA public key as the shared secret.
    hs = jwt.encode(_claims(), "x" * 64, algorithm="HS256", headers={"kid": "k1"})
    assert _code(auth, hs) == "token_invalid"
    es = jwt.encode(_claims(), ec.generate_private_key(ec.SECP256R1()), algorithm="ES256", headers={"kid": "k1"})
    assert _code(auth, es) == "token_invalid"
    assert _code(auth, _token(algorithm="PS256")) == "token_invalid"


def test_header_rules() -> None:
    auth = _auth()
    for headers in ({"jku": "https://evil/keys"}, {"jwk": {"kty": "RSA"}}, {"x5u": "https://evil"}, {"typ": "JWE"}):
        assert _code(auth, _token(headers=headers)) == "token_invalid", headers
    no_kid = jwt.encode(_claims(), _PRIVATE, algorithm="RS256")
    assert _code(auth, no_kid) == "token_invalid"
    assert _code(auth, _token(headers={"kid": "unknown"})) == "token_invalid"
    assert _code(auth, "not.a.jwt") == "token_invalid"
    assert _code(auth, "only-two.parts") == "token_invalid"
    assert _code(auth, "a." + "b" * MAX_TOKEN_BYTES + ".c") == "token_invalid"


def test_signature_and_claims() -> None:
    auth = _auth()
    now = int(time.time())
    assert _code(auth, _token(private=_OTHER)) == "token_invalid"  # right kid, wrong key
    assert _code(auth, _token(exp=now - 3600)) == "token_expired"
    assert auth.authenticate({"Authorization": f"Bearer {_token(exp=now - 10)}"}).subject == "oid-1"  # within leeway
    cases = [
        {"iss": "https://evil/v2.0"},
        {"iss": ISSUER + "/"},
        {"aud": "other"},
        {"aud": AUDIENCE + "-suffix"},
        {"nbf": now + 3600},
        {"iat": now + 3600},
        {"iat": now - 100, "exp": now + 25 * 3600},
        {"iat": "yesterday"},
        {"exp": None},
        {"nbf": None},
        {"iat": None},
        {"sub": None},
        {"oid": None},
        {"oid": 42},
        {"scp": "other"},
        {"email": None},
        {"email": "no-at-sign"},
        {"email": "a@" + "b" * 400},
    ]
    for claims in cases:
        assert _code(auth, _token(**claims)) == "token_invalid", claims
    alt = auth.authenticate({"Authorization": f"Bearer {_token(email=None, emails=['x@y.z'])}"})
    assert alt.email == "x@y.z" and alt.name == "x"


def test_bearer_parsing_and_configuration() -> None:
    auth = _auth()
    for headers in ({}, {"Authorization": "Basic abc"}, {"Authorization": "Bearer   "}):
        assert getattr(raises(AppError, auth.authenticate, headers), "code", "") == "unauthenticated"
    unconfigured = EntraAuthenticator("", "", "https://jwks.test/keys", "", auth._jwks)
    assert _code(unconfigured, _token()) == "token_invalid"
    assert isinstance(EntraAuthenticator(ISSUER, AUDIENCE, "https://jwks.test/keys", "")._jwks, JwksCache)
    skewed = _auth(clock=_Clock(time.time() - 3600))
    assert _code(skewed, _token()) == "token_invalid"  # iat in the (server's) future
    # PyJWT already refuses non-numeric times; the extra lifetime check fails closed on its own as well.
    raises(AppError, auth._check_times, {"iat": "x", "exp": 1})


def test_jwks_cache_rotation_throttle_and_stale_grace() -> None:
    clock = _Clock(1000.0)
    k1, k2 = _jwk(_PRIVATE, "k1"), _jwk(_OTHER, "k2")
    fetcher = _Fetcher({"keys": [k1]}, {"keys": [k1, k2]}, OSError("down"), {"keys": [k2]})
    cache = JwksCache("https://jwks.test", fetcher=fetcher, ttl=100, min_refresh_interval=30, stale_grace=40, clock=clock)
    assert cache.get("k1").key_id == "k1" and fetcher.calls == 1
    assert cache.get("k1") and fetcher.calls == 1  # cached
    raises(JwksError, cache.get, "k2")  # unknown kid, but refetch is throttled (no fetch amplification)
    assert fetcher.calls == 1
    clock.now = 1031.0
    assert cache.get("k2").key_id == "k2" and fetcher.calls == 2  # key rotation: refetch on unknown kid
    clock.now = 1161.0  # expired; the refresh fails but cached keys are within ttl + stale grace
    assert cache.get("k1").key_id == "k1" and fetcher.calls == 3
    clock.now = 1166.0  # throttled, still within grace
    assert cache.get("k1").key_id == "k1" and fetcher.calls == 3
    raises(JwksError, cache.get, "k9")
    clock.now = 1175.0  # beyond ttl + grace while throttled: fail closed
    raises(JwksError, cache.get, "k1")
    clock.now = 1192.0
    assert cache.get("k2").key_id == "k2" and fetcher.calls == 4
    raises(JwksError, cache.get, "k1")  # k1 was rotated out (and the refetch is throttled)
    clock.now = 1400.0  # expired again, refresh fails, outside grace: no stale keys are served
    fetcher.documents.append(OSError("down again"))
    raises(JwksError, cache.get, "k2")


def test_jwks_parsing_and_failures() -> None:
    good = _jwk(_PRIVATE, "k1")
    keys = JwksCache._parse(
        {
            "keys": [
                good,
                {**good, "kid": "enc", "use": "enc"},
                {"kty": "EC", "kid": "ec"},
                {**good, "kid": ""},
                {"kty": "RSA", "kid": "broken", "n": "!!", "e": "AQAB"},
                "not-a-dict",
            ]
        }
    )
    assert list(keys) == ["k1"]
    assert JwksCache._parse({"keys": "nope"}) == {}
    empty = JwksCache("https://jwks.test", fetcher=_Fetcher({"keys": []}))
    raises(JwksError, empty.get, "k1")
    failing = JwksCache("https://jwks.test", fetcher=_Fetcher(ValueError("bad json")))
    raises(JwksError, failing.get, "k1")


class _Response(io.BytesIO):
    def __enter__(self) -> _Response:
        return self

    def __exit__(self, *args: object) -> None:
        self.close()


def test_fetch_jwks_https_timeout_and_size() -> None:
    raises(JwksError, fetch_jwks, "http://jwks.test/keys", 1.0)
    seen: list[Any] = []
    original = urllib.request.urlopen

    def fake(body: bytes):  # type: ignore[no-untyped-def]
        def urlopen(request: Any, timeout: float) -> _Response:
            seen.append((request.full_url, timeout))
            return _Response(body)

        return urlopen

    try:
        jwks_module.urllib.request.urlopen = fake(b'{"keys": []}')  # type: ignore[assignment]
        assert fetch_jwks("https://jwks.test/keys", 2.5) == {"keys": []} and seen == [("https://jwks.test/keys", 2.5)]
        jwks_module.urllib.request.urlopen = fake(b"[]")  # type: ignore[assignment]
        raises(JwksError, fetch_jwks, "https://jwks.test/keys", 1.0)
        jwks_module.urllib.request.urlopen = fake(b" " * (jwks_module.MAX_JWKS_BYTES + 1))  # type: ignore[assignment]
        raises(JwksError, fetch_jwks, "https://jwks.test/keys", 1.0)
    finally:
        jwks_module.urllib.request.urlopen = original  # type: ignore[assignment]

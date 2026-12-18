"""Entra External ID access-token validation (ARCHITECTURE §6, ADR-0006, ADR-0025).

Strict by design; any deviation is a 401 `token_invalid` (`token_expired` for an expired token):
- header: `alg` must be RS256 (an allow-list, so `none`, HS256/384/512 and ES*/PS* are refused before any key
  lookup), `kid` required, `typ` (if present) must be JWT, and key-carrying headers (`jku`, `jwk`, `x5u`, `x5c`) are
  refused so a token can never point the validator at an attacker's key;
- signature: verified with the key whose `kid` matches in the cached JWKS (`app.core.jwks`, rotation aware);
- claims: `iss` exact match, `aud` in the configured list, `exp`/`nbf`/`iat`/`sub` required, times checked with a
  small leeway, `iat` not in the future, token lifetime at most 24 h, `oid` required, delegated scope required;
- size: tokens over 16 KB are refused before parsing.
The platform-admin flag comes from the Entra app-role claim (`roles`), which only tenant admins can assign.
"""

from __future__ import annotations

import time
from collections.abc import Callable, Mapping
from typing import Any, Protocol

import jwt

from app.core.errors import AppError
from app.core.jwks import JwksCache, JwksError
from app.services.ports import Identity

ALLOWED_ALGORITHMS = ("RS256",)
LEEWAY_SECONDS = 30
MAX_TOKEN_LIFETIME_SECONDS = 24 * 3600
MAX_TOKEN_BYTES = 16 * 1024
REQUIRED_CLAIMS = ("exp", "nbf", "iat", "iss", "aud", "sub")
_FORBIDDEN_HEADERS = ("jku", "jwk", "x5u", "x5c")
_ALLOWED_TYP = (None, "JWT", "at+jwt")


class KeySource(Protocol):
    def get(self, kid: str) -> Any: ...


def _invalid(message: str = "Token invalid") -> AppError:
    return AppError("token_invalid", message)


class EntraAuthenticator:
    def __init__(
        self,
        issuer: str,
        audience: str | list[str],
        jwks_url: str,
        required_scope: str,
        jwk_client: KeySource | None = None,
        *,
        platform_admin_role: str = "",
        leeway: int = LEEWAY_SECONDS,
        jwks_timeout: float = 5.0,
        clock: Callable[[], float] = time.time,
    ) -> None:
        audiences = [audience] if isinstance(audience, str) else list(audience)
        self.issuer = issuer
        self.audiences = [a.strip() for a in audiences if a and a.strip()]
        self.required_scope = required_scope
        self.platform_admin_role = platform_admin_role
        self.leeway = leeway
        self._clock = clock
        self._jwks: KeySource = jwk_client or JwksCache(jwks_url, timeout=jwks_timeout)

    @staticmethod
    def _bearer(headers: Mapping[str, str]) -> str:
        for key, value in headers.items():
            if key.lower() == "authorization":
                scheme, _, token = value.partition(" ")
                if scheme.lower() == "bearer" and token.strip():
                    return token.strip()
        raise AppError("unauthenticated", "Bearer token required")

    def _signing_key(self, token: str) -> Any:
        if len(token) > MAX_TOKEN_BYTES or token.count(".") != 2:
            raise _invalid()
        try:
            header = jwt.get_unverified_header(token)
        except jwt.InvalidTokenError as exc:
            raise _invalid() from exc
        if header.get("alg") not in ALLOWED_ALGORITHMS:
            raise _invalid("Token algorithm not allowed")
        if any(name in header for name in _FORBIDDEN_HEADERS):
            raise _invalid("Token header not allowed")
        if header.get("typ") not in _ALLOWED_TYP:
            raise _invalid("Token type not allowed")
        kid = header.get("kid")
        if not isinstance(kid, str) or not kid:
            raise _invalid("Token key id missing")
        try:
            return self._jwks.get(kid).key
        except JwksError as exc:
            raise _invalid("Token signing key unknown") from exc

    def decode(self, token: str) -> dict[str, Any]:
        if not self.issuer or not self.audiences:
            raise _invalid("Token validation is not configured")
        key = self._signing_key(token)
        try:
            claims: dict[str, Any] = jwt.decode(
                token,
                key,
                algorithms=list(ALLOWED_ALGORITHMS),
                audience=self.audiences,
                issuer=self.issuer,
                leeway=self.leeway,
                options={"require": list(REQUIRED_CLAIMS), "verify_signature": True},
            )
        except jwt.ExpiredSignatureError as exc:
            raise AppError("token_expired", "Token expired") from exc
        except jwt.InvalidTokenError as exc:
            raise _invalid() from exc
        self._check_times(claims)
        return claims

    def _check_times(self, claims: Mapping[str, Any]) -> None:
        now = self._clock()
        try:
            iat, exp = float(claims["iat"]), float(claims["exp"])
        except (TypeError, ValueError) as exc:
            raise _invalid() from exc
        if iat > now + self.leeway:
            raise _invalid("Token issued in the future")
        if exp - iat > MAX_TOKEN_LIFETIME_SECONDS:
            raise _invalid("Token lifetime too long")

    def authenticate(self, headers: Mapping[str, str]) -> Identity:
        claims = self.decode(self._bearer(headers))
        scopes = str(claims.get("scp", "")).split()
        if self.required_scope and self.required_scope not in scopes:
            raise _invalid("Required scope missing")
        subject = claims.get("oid")
        if not isinstance(subject, str) or not subject:
            raise _invalid("oid claim missing")
        emails = claims.get("emails")
        email = claims.get("email") or (emails[0] if isinstance(emails, list) and emails else None) or claims.get(
            "preferred_username"
        )
        if not isinstance(email, str) or "@" not in email or len(email) > 320:
            raise _invalid("email claim missing")
        email = email.strip().lower()
        name = str(claims.get("name") or email.split("@", 1)[0])
        roles = claims.get("roles")
        is_admin = bool(self.platform_admin_role) and isinstance(roles, list) and self.platform_admin_role in roles
        return Identity(subject=subject, email=email, name=name[:120], platform_admin=is_admin)

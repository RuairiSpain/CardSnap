"""Dev header authentication (AUTH_MODE=dev; only allowed when APP_ENV is local or ci)."""

from __future__ import annotations

from collections.abc import Mapping

from app.core.errors import AppError
from app.services.ports import Identity


def _header(headers: Mapping[str, str], name: str) -> str:
    for key, value in headers.items():
        if key.lower() == name:
            return value.strip()
    return ""


class DevAuthenticator:
    def authenticate(self, headers: Mapping[str, str]) -> Identity:
        email = _header(headers, "x-dev-user").lower()
        if not email or "@" not in email:
            raise AppError("unauthenticated", "X-Dev-User header with an email is required")
        admin = _header(headers, "x-dev-platform-admin").lower() == "true"
        return Identity(subject=f"dev:{email}", email=email, name=email.split("@", 1)[0], platform_admin=admin)

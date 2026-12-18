"""Authentication context and role checks (ARCHITECTURE §6)."""

from __future__ import annotations

import uuid
from dataclasses import dataclass

from app.core.errors import AppError
from app.db.models import Club, User
from app.domain.enums import Role, role_at_least


@dataclass(frozen=True)
class AuthContext:
    user: User
    club: Club
    role: Role
    is_platform_admin: bool
    via_platform_admin: bool = False
    ip: str | None = None

    @property
    def club_id(self) -> uuid.UUID:
        return self.club.id

    @property
    def user_id(self) -> uuid.UUID:
        return self.user.id

    def require(self, minimum: Role) -> None:
        if not role_at_least(self.role, minimum):
            raise AppError("forbidden_role", f"Requires role {minimum.value}")

    def has(self, minimum: Role) -> bool:
        return role_at_least(self.role, minimum)

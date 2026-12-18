from __future__ import annotations

import uuid
from typing import Literal
from zoneinfo import available_timezones

from pydantic import Field, field_validator

from app.api.schemas.common import EMAIL_PATTERN, Strict
from app.domain.enums import CardHandicapMeaning, Locale, Role, Units


def _check_timezone(value: str) -> str:
    if value not in available_timezones():
        raise ValueError("unknown IANA timezone")
    return value


class MePatch(Strict):
    display_name: str | None = Field(default=None, min_length=1, max_length=120)
    locale: Locale | None = None


class ClubCreate(Strict):
    name: str = Field(min_length=1, max_length=120)
    country: str = Field(pattern=r"^[A-Za-z]{2}$")
    timezone: str = Field(max_length=64)
    units: Units = Units.YARDS
    default_locale: Locale = Locale.EN

    @field_validator("timezone")
    @classmethod
    def check_timezone(cls, value: str) -> str:
        return _check_timezone(value)


class ClubSettingsPatch(Strict):
    default_locale: Locale | None = None
    units: Units | None = None
    auto_approve_enabled: bool | None = None
    retention_days: Literal[7, 30, 60, 90, 180, 365] | None = None
    default_allowance_pct: int | None = Field(default=None, ge=0, le=100)
    card_handicap_meaning: CardHandicapMeaning | None = None
    monthly_card_cap: int | None = Field(default=None, ge=0)


class ClubPatch(Strict):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    country: str | None = Field(default=None, pattern=r"^[A-Za-z]{2}$")
    timezone: str | None = Field(default=None, max_length=64)
    settings: ClubSettingsPatch | None = None

    @field_validator("timezone")
    @classmethod
    def check_timezone(cls, value: str | None) -> str | None:
        return _check_timezone(value) if value is not None else None


class MemberPatch(Strict):
    role: Role


class InviteCreate(Strict):
    email: str = Field(max_length=320, pattern=EMAIL_PATTERN)
    role: Role = Role.STAFF


class InviteAccept(Strict):
    token: str = Field(min_length=10, max_length=200)


class UploadCreate(Strict):
    purpose: Literal["scan", "template_reference"]
    content_type: Literal["image/jpeg", "image/png"]
    size_bytes: int = Field(ge=1, le=10_485_760)
    course_id: uuid.UUID | None = None

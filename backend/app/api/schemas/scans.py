from __future__ import annotations

import uuid
from datetime import date
from typing import Literal

from pydantic import Field

from app.api.schemas.common import EMAIL_PATTERN, HandicapIndex, Strict
from app.domain.enums import (
    BillingInterval,
    CompetitionFormat,
    Currency,
    Gender,
    Nine,
    PlayerStatus,
    ScoreMode,
    ScoreModeRequest,
    ScoringBasis,
    WebhookEventType,
)


class ScanCreate(Strict):
    upload_id: uuid.UUID
    course_id: uuid.UUID | None = None
    tee_id: uuid.UUID | None = None
    competition_id: uuid.UUID | None = None
    played_on: date | None = None
    score_mode: ScoreModeRequest = ScoreModeRequest.AUTO
    client_capture_id: uuid.UUID | None = None


class ScanPatch(Strict):
    course_id: uuid.UUID | None = None
    tee_id: uuid.UUID | None = None
    competition_id: uuid.UUID | None = None
    played_on: date | None = None
    score_mode: ScoreMode | None = None
    holes_played: Literal[9, 18] | None = None
    nine: Nine | None = None


class CellEdit(Strict):
    cell_id: uuid.UUID
    value: str = Field(max_length=80)


class CellsPatch(Strict):
    edits: list[CellEdit] = Field(min_length=1, max_length=200)


class PlayerPatch(Strict):
    golfer_id: uuid.UUID | None = None
    tee_id: uuid.UUID | None = None
    handicap_index: HandicapIndex | None = None
    status: PlayerStatus | None = None
    override_reason: str | None = Field(default=None, max_length=200)


class Override(Strict):
    position: int = Field(ge=1, le=4)
    reason: str = Field(min_length=1, max_length=200)


class ApproveRequest(Strict):
    overrides: list[Override] = Field(default_factory=list, max_length=4)


class RejectRequest(Strict):
    reason: Literal["illegible", "duplicate", "not_a_scorecard", "other"]
    note: str | None = Field(default=None, max_length=500)


class GolferCreate(Strict):
    display_name: str = Field(min_length=1, max_length=120)
    first_name: str | None = Field(default=None, max_length=60)
    last_name: str | None = Field(default=None, max_length=60)
    membership_number: str | None = Field(default=None, min_length=1, max_length=40)
    gender: Gender | None = None
    handicap_index: HandicapIndex | None = None
    home_club_name: str | None = Field(default=None, max_length=120)
    email: str | None = Field(default=None, max_length=320, pattern=EMAIL_PATTERN)


class GolferPatch(Strict):
    display_name: str | None = Field(default=None, min_length=1, max_length=120)
    first_name: str | None = Field(default=None, max_length=60)
    last_name: str | None = Field(default=None, max_length=60)
    membership_number: str | None = Field(default=None, min_length=1, max_length=40)
    gender: Gender | None = None
    home_club_name: str | None = Field(default=None, max_length=120)
    email: str | None = Field(default=None, max_length=320, pattern=EMAIL_PATTERN)
    active: bool | None = None


class AliasCreate(Strict):
    alias: str = Field(min_length=1, max_length=120)


class HistoryCreate(Strict):
    handicap_index: HandicapIndex
    effective_date: date
    note: str | None = Field(default=None, max_length=200)


class EraseRequest(Strict):
    confirm: Literal["ERASE"]


class DivisionWrite(Strict):
    id: uuid.UUID | None = None
    name: str = Field(min_length=1, max_length=60)
    min_handicap_index: HandicapIndex
    max_handicap_index: HandicapIndex
    sort_order: int = Field(default=0, ge=0, le=100)


class CompetitionCreate(Strict):
    name: str = Field(min_length=1, max_length=120)
    played_on: date
    course_id: uuid.UUID
    tee_ids: list[uuid.UUID] = Field(min_length=1, max_length=10)
    format: CompetitionFormat
    scoring_basis: ScoringBasis = ScoringBasis.NET
    allowance_pct: int | None = Field(default=None, ge=0, le=100)
    holes: Literal[9, 18] | None = None
    nine: Nine | None = None
    pcc: int = Field(default=0, ge=-1, le=3)
    divisions: list[DivisionWrite] | None = Field(default=None, max_length=10)


class CompetitionPatch(Strict):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    played_on: date | None = None
    course_id: uuid.UUID | None = None
    tee_ids: list[uuid.UUID] | None = Field(default=None, min_length=1, max_length=10)
    format: CompetitionFormat | None = None
    scoring_basis: ScoringBasis | None = None
    allowance_pct: int | None = Field(default=None, ge=0, le=100)
    holes: Literal[9, 18] | None = None
    nine: Nine | None = None
    pcc: int | None = Field(default=None, ge=-1, le=3)
    divisions: list[DivisionWrite] | None = Field(default=None, max_length=10)


class CheckoutRequest(Strict):
    plan_code: Literal["starter", "club", "pro", "premier"]
    interval: BillingInterval
    currency: Currency


class WebhookCreate(Strict):
    url: str = Field(min_length=8, max_length=500)
    events: list[WebhookEventType] = Field(min_length=1, max_length=4)


class WebhookPatch(Strict):
    url: str | None = Field(default=None, min_length=8, max_length=500)
    events: list[WebhookEventType] | None = Field(default=None, min_length=1, max_length=4)
    active: bool | None = None


class ExtendTrial(Strict):
    days: int = Field(ge=1, le=90)


class GrantCards(Strict):
    cards: int = Field(ge=1, le=100_000)
    reason: str = Field(min_length=1, max_length=200)

"""Response models of the main resources (API.md §1-§10), mirroring `app/services/views.py`.

They document the responses in the generated OpenAPI (`responses=` on the routes) and are enforced by the contract
tests in `tests/api/test_response_models.py` (`extra="forbid"`, so a renamed or added key fails CI). The routes keep
returning the presenter dicts, so a model drift can never turn into a production 500.
"""

from __future__ import annotations

from typing import Any, Generic, Literal, TypeVar

from pydantic import BaseModel, ConfigDict

from app.domain.enums import (
    AliasSource,
    BillingInterval,
    CardHandicapMeaning,
    CompetitionFormat,
    CompetitionStatus,
    ConfidenceBand,
    Currency,
    Gender,
    Locale,
    Nine,
    PlanCode,
    PlayerStatus,
    Role,
    ScanStatus,
    ScoringBasis,
    SubscriptionStatus,
    TeeGender,
    Units,
    WebhookEventType,
)

T = TypeVar("T")


class Out(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Items(Out, Generic[T]):
    items: list[T]


class Page(Out, Generic[T]):
    items: list[T]
    next_cursor: str | None


# --- §1 meta / §10 usage ------------------------------------------------------------------------


class PriceOut(Out):
    month: int
    year: int
    overage_per_card: int


class PlanOut(Out):
    code: PlanCode
    included_cards: int
    trial_months: int | None
    max_members: int | None
    max_courses: int | None
    overage_allowed: bool
    webhooks_enabled: bool
    prices: dict[Currency, PriceOut]


class UsageSummaryOut(Out):
    period: str
    used_cards: int
    included_cards: int
    overage_cards: int
    remaining_included: int
    cap_cards: int
    overage_unit_amount: int | None
    currency: Currency | None


class BillingOut(Out):
    plan_code: PlanCode
    interval: BillingInterval | None
    currency: Currency | None
    subscription_status: SubscriptionStatus
    current_period_end: str | None
    cancel_at_period_end: bool
    trial_ends_at: str | None
    plan: PlanOut
    usage: UsageSummaryOut
    can_manage: bool


# --- §2 me / clubs ------------------------------------------------------------------------------


class MembershipOut(Out):
    club_id: str
    club_name: str
    role: Role


class MeOut(Out):
    id: str
    email: str
    display_name: str
    locale: Locale | None
    is_platform_admin: bool
    platform_role: Literal["admin", "support"] | None = None
    memberships: list[MembershipOut]


class ClubSettingsOut(Out):
    default_locale: Locale
    units: Units
    currency: Currency | None
    auto_approve_enabled: bool
    retention_days: int
    default_allowance_pct: int
    card_handicap_meaning: CardHandicapMeaning
    monthly_card_cap: int | None


class ClubOut(Out):
    id: str
    name: str
    slug: str
    country: str
    timezone: str
    settings: ClubSettingsOut
    plan_code: PlanCode
    subscription_status: SubscriptionStatus
    created_at: str


class ClubSummaryOut(Out):
    id: str
    name: str
    role: Role
    plan_code: PlanCode
    subscription_status: SubscriptionStatus


# --- §3 team ------------------------------------------------------------------------------------


class MemberOut(Out):
    id: str
    user_id: str
    email: str
    display_name: str
    role: Role
    created_at: str


class InviteOut(Out):
    id: str
    email: str
    role: Role
    invited_by_user_id: str
    expires_at: str
    created_at: str


class InviteCreatedOut(Out):
    invite: InviteOut
    accept_url: str


# --- §5 courses ---------------------------------------------------------------------------------


class CourseHoleOut(Out):
    number: int
    par: int
    stroke_index: int


class TeeHoleOut(Out):
    number: int
    length: int
    par_override: int | None
    stroke_index_override: int | None
    par: int
    stroke_index: int


class TeeOut(Out):
    id: str
    course_id: str
    name: str
    colour: str
    gender: TeeGender
    course_rating: float
    slope_rating: int
    front9_course_rating: float | None
    front9_slope_rating: int | None
    back9_course_rating: float | None
    back9_slope_rating: int | None
    length_unit: Units
    par: int
    total_length: int
    sort_order: int
    holes: list[TeeHoleOut]


class CourseOut(Out):
    id: str
    name: str
    holes_count: int
    archived: bool
    holes: list[CourseHoleOut]
    tees: list[TeeOut]
    active_template_id: str | None
    created_at: str
    updated_at: str


# --- §6 scans -----------------------------------------------------------------------------------


class ScanSummaryOut(Out):
    id: str
    status: ScanStatus
    course_id: str | None
    course_name: str | None
    competition_id: str | None
    competition_name: str | None
    played_on: str | None
    player_count: int
    player_names: list[str]
    min_band: ConfidenceBand | None
    warning_codes: list[str]
    thumbnail_url: str | None
    uploaded_by_user_id: str
    created_at: str
    updated_at: str


# --- §7 golfers ---------------------------------------------------------------------------------


class AliasOut(Out):
    id: str
    alias: str
    source: AliasSource
    created_at: str


class GolferOut(Out):
    id: str
    display_name: str
    first_name: str | None
    last_name: str | None
    membership_number: str | None
    gender: Gender
    handicap_index: float | None
    home_club_name: str | None
    email: str | None
    active: bool
    erased: bool
    aliases: list[AliasOut]
    created_at: str
    updated_at: str


class RoundOut(Out):
    id: str
    golfer_id: str
    golfer_display_name: str
    scan_id: str
    competition_id: str | None
    course_id: str
    course_name: str
    tee_id: str
    tee_name: str
    played_on: str | None
    holes_played: int
    nine: Nine | None
    status: PlayerStatus
    handicap_index: float | None
    course_handicap: int | None
    playing_handicap: int | None
    allowance_pct: int
    gross_total: int | None
    net_total: int | None
    stableford_points: int | None
    par_bogey_total: int | None
    adjusted_gross_score: int | None
    score_differential: float | None
    pcc: int
    hole_scores: list[dict[str, Any]]
    created_at: str


# --- §9 competitions ----------------------------------------------------------------------------


class DivisionOut(Out):
    id: str
    name: str
    min_handicap_index: float
    max_handicap_index: float
    sort_order: int


class CompetitionOut(Out):
    id: str
    name: str
    played_on: str
    course_id: str
    tee_ids: list[str]
    format: CompetitionFormat
    scoring_basis: ScoringBasis
    allowance_pct: int
    holes: int
    nine: Nine | None
    pcc: int
    status: CompetitionStatus
    divisions: list[DivisionOut]
    entries_count: int
    pending_scans_count: int
    created_at: str
    updated_at: str
    published_at: str | None
    phase: Literal["current", "upcoming", "past"] | None = None


class CompetitionSummaryOut(Out):
    id: str
    name: str
    played_on: str
    format: CompetitionFormat
    status: CompetitionStatus
    entries_count: int


# --- §10.7 webhooks -----------------------------------------------------------------------------


class WebhookEndpointOut(Out):
    id: str
    url: str
    events: list[WebhookEventType]
    active: bool
    created_at: str
    last_success_at: str | None
    last_failure_at: str | None
    failure_count: int


class WebhookCreatedOut(Out):
    endpoint: WebhookEndpointOut
    secret: str


class ErrorBody(Out):
    code: str
    message: str
    details: dict[str, Any]
    request_id: str | None


class ErrorOut(Out):
    """Error envelope of API.md §0.5."""

    error: ErrorBody


def doc(model: type[BaseModel], status: int = 200) -> dict[int | str, dict[str, Any]]:
    """`responses=` mapping for a route: the success model plus the shared error envelope."""
    return {status: {"model": model}, "4XX": {"model": ErrorOut}}

"""Enum catalogue shared with the API contract (API.md §12). Stdlib only."""

from __future__ import annotations

from enum import StrEnum


class Role(StrEnum):
    OWNER = "owner"
    ADMIN = "admin"
    STAFF = "staff"


ROLE_RANK: dict[Role, int] = {Role.STAFF: 1, Role.ADMIN: 2, Role.OWNER: 3}


def role_at_least(role: Role, minimum: Role) -> bool:
    return ROLE_RANK[role] >= ROLE_RANK[minimum]


class Locale(StrEnum):
    EN = "en"
    ES = "es"
    FR = "fr"
    DE = "de"
    IT = "it"
    PT = "pt"
    NL = "nl"
    SV = "sv"


class Units(StrEnum):
    YARDS = "yards"
    METRES = "metres"


class Currency(StrEnum):
    EUR = "EUR"
    GBP = "GBP"
    USD = "USD"


class Gender(StrEnum):
    MALE = "male"
    FEMALE = "female"
    UNSPECIFIED = "unspecified"


class TeeGender(StrEnum):
    MALE = "male"
    FEMALE = "female"
    ANY = "any"


class PlanCode(StrEnum):
    TRIAL = "trial"
    STARTER = "starter"
    CLUB = "club"
    PRO = "pro"
    PREMIER = "premier"


class BillingInterval(StrEnum):
    MONTH = "month"
    YEAR = "year"


class SubscriptionStatus(StrEnum):
    TRIALING = "trialing"
    ACTIVE = "active"
    PAST_DUE = "past_due"
    CANCELED = "canceled"
    UNPAID = "unpaid"
    INCOMPLETE = "incomplete"
    INCOMPLETE_EXPIRED = "incomplete_expired"
    TRIAL_EXPIRED = "trial_expired"


class UploadPurpose(StrEnum):
    SCAN = "scan"
    TEMPLATE_REFERENCE = "template_reference"


class ScanStatus(StrEnum):
    UPLOADED = "uploaded"
    PROCESSING = "processing"
    NEEDS_REVIEW = "needs_review"
    AUTO_APPROVED = "auto_approved"
    APPROVED = "approved"
    REJECTED = "rejected"
    FAILED = "failed"


DONE_STATUSES: frozenset[ScanStatus] = frozenset({ScanStatus.APPROVED, ScanStatus.AUTO_APPROVED})


class ScoreMode(StrEnum):
    GROSS = "gross"
    STABLEFORD_POINTS = "stableford_points"


class ScoreModeRequest(StrEnum):
    AUTO = "auto"
    GROSS = "gross"
    STABLEFORD_POINTS = "stableford_points"


class RejectReason(StrEnum):
    QUALITY_BLUR = "quality_blur"
    QUALITY_GLARE = "quality_glare"
    QUALITY_NO_CARD = "quality_no_card"
    ILLEGIBLE = "illegible"
    DUPLICATE = "duplicate"
    NOT_A_SCORECARD = "not_a_scorecard"
    OTHER = "other"


QUALITY_REJECT_REASONS: frozenset[RejectReason] = frozenset(
    {RejectReason.QUALITY_BLUR, RejectReason.QUALITY_GLARE, RejectReason.QUALITY_NO_CARD}
)


class WarningCode(StrEnum):
    DUPLICATE_SUSPECTED = "duplicate_suspected"
    MARKER_SIGNATURE_MISSING = "marker_signature_missing"
    PLAYER_SIGNATURE_MISSING = "player_signature_missing"
    TEMPLATE_DRAFT_PENDING = "template_draft_pending"
    COURSE_UNKNOWN = "course_unknown"
    TEE_UNKNOWN = "tee_unknown"
    BLUR_MODERATE = "blur_moderate"
    GLARE_MODERATE = "glare_moderate"
    ALIGNMENT_WEAK = "alignment_weak"
    TOTALS_MISMATCH = "totals_mismatch"
    HANDICAP_MISSING = "handicap_missing"
    HANDICAP_MISMATCH = "handicap_mismatch"
    GOLFER_UNMATCHED = "golfer_unmatched"
    COMPETITION_CLOSED = "competition_closed"
    PLAYED_ON_MISSING = "played_on_missing"
    PLAYER_COUNT_MISMATCH = "player_count_mismatch"


# Warnings produced by the pipeline only (image based); the others are recomputed on every edit.
PIPELINE_WARNINGS: frozenset[WarningCode] = frozenset(
    {
        WarningCode.DUPLICATE_SUSPECTED,
        WarningCode.MARKER_SIGNATURE_MISSING,
        WarningCode.PLAYER_SIGNATURE_MISSING,
        WarningCode.TEMPLATE_DRAFT_PENDING,
        WarningCode.COURSE_UNKNOWN,
        WarningCode.BLUR_MODERATE,
        WarningCode.GLARE_MODERATE,
        WarningCode.ALIGNMENT_WEAK,
        WarningCode.PLAYER_COUNT_MISMATCH,
    }
)


class CellKind(StrEnum):
    NAME = "name"
    HCP = "hcp"
    SCORE = "score"
    POINTS = "points"
    OUT = "out"
    IN = "in"
    TOTAL = "total"
    NET = "net"
    POINTS_OUT = "points_out"
    POINTS_IN = "points_in"
    POINTS_TOTAL = "points_total"
    DATE = "date"
    MARKER_SIGNATURE = "marker_signature"
    PLAYER_SIGNATURE = "player_signature"
    TEXT = "text"


NUMERIC_KINDS: frozenset[CellKind] = frozenset(
    {
        CellKind.SCORE,
        CellKind.POINTS,
        CellKind.OUT,
        CellKind.IN,
        CellKind.TOTAL,
        CellKind.NET,
        CellKind.POINTS_OUT,
        CellKind.POINTS_IN,
        CellKind.POINTS_TOTAL,
    }
)
GROSS_TOTAL_KINDS: tuple[CellKind, CellKind, CellKind] = (CellKind.OUT, CellKind.IN, CellKind.TOTAL)
POINTS_TOTAL_KINDS: tuple[CellKind, CellKind, CellKind] = (CellKind.POINTS_OUT, CellKind.POINTS_IN, CellKind.POINTS_TOTAL)
SIGNATURE_KINDS: frozenset[CellKind] = frozenset({CellKind.MARKER_SIGNATURE, CellKind.PLAYER_SIGNATURE})


class ConfidenceBand(StrEnum):
    GREEN = "green"
    AMBER = "amber"
    RED = "red"


BAND_ORDER: dict[ConfidenceBand, int] = {ConfidenceBand.RED: 0, ConfidenceBand.AMBER: 1, ConfidenceBand.GREEN: 2}


class PlayerStatus(StrEnum):
    OK = "ok"
    NO_RETURN = "no_return"
    DISQUALIFIED = "disqualified"


RoundStatus = PlayerStatus


class HandicapSource(StrEnum):
    GOLFER_RECORD = "golfer_record"
    CARD = "card"
    MANUAL = "manual"
    NONE = "none"


class ReconciliationIssue(StrEnum):
    OUT_MISMATCH = "out_mismatch"
    IN_MISMATCH = "in_mismatch"
    TOTAL_MISMATCH = "total_mismatch"
    POINTS_OUT_MISMATCH = "points_out_mismatch"
    POINTS_IN_MISMATCH = "points_in_mismatch"
    POINTS_TOTAL_MISMATCH = "points_total_mismatch"


class CardHandicapMeaning(StrEnum):
    PLAYING_HANDICAP = "playing_handicap"
    COURSE_HANDICAP = "course_handicap"
    HANDICAP_INDEX = "handicap_index"


class TemplateStatus(StrEnum):
    DRAFT = "draft"
    ACTIVE = "active"
    ARCHIVED = "archived"


class TemplateSource(StrEnum):
    MANUAL = "manual"
    AUTO_LAYOUT = "auto_layout"


class GridOrientation(StrEnum):
    HOLES_ACROSS = "holes_across"
    HOLES_DOWN = "holes_down"


class FieldType(StrEnum):
    TEXT = "text"
    INT = "int"
    SIGNATURE = "signature"
    DATE = "date"


class CompetitionFormat(StrEnum):
    STROKE = "stroke"
    STABLEFORD = "stableford"
    PAR_BOGEY = "par_bogey"


class ScoringBasis(StrEnum):
    NET = "net"
    GROSS = "gross"


class CompetitionStatus(StrEnum):
    OPEN = "open"
    CLOSED = "closed"
    PUBLISHED = "published"


class Nine(StrEnum):
    FRONT = "front"
    BACK = "back"


class AliasSource(StrEnum):
    MANUAL = "manual"
    LEARNED = "learned"
    IMPORT = "import"


class HandicapHistorySource(StrEnum):
    MANUAL = "manual"
    IMPORT = "import"
    CARD = "card"


class WebhookEventType(StrEnum):
    SCAN_APPROVED = "scan.approved"
    SCAN_REJECTED = "scan.rejected"
    COMPETITION_PUBLISHED = "competition.published"
    PING = "ping"


class WebhookDeliveryStatus(StrEnum):
    PENDING = "pending"
    SUCCEEDED = "succeeded"
    FAILED = "failed"


class UsageEventKind(StrEnum):
    SCAN = "scan"
    CREDIT = "credit"
    GRANT = "grant"


RETENTION_DAYS: tuple[int, ...] = (7, 30, 60, 90, 180, 365)


# --- platform dashboard, feedback and leaderboards (ADR-0027..0029) ---------------------------


class PlatformRole(StrEnum):
    """Platform staff: `admin` may change data, `support` is read-only (server-side flags only)."""

    ADMIN = "admin"
    SUPPORT = "support"


class FeedbackCategory(StrEnum):
    BUG = "bug"
    FEATURE_REQUEST = "feature_request"
    ACCURACY = "accuracy"
    BILLING = "billing"
    OTHER = "other"


class FeedbackStatus(StrEnum):
    NEW = "new"
    TRIAGED = "triaged"
    PLANNED = "planned"
    DONE = "done"
    WONT_FIX = "wont_fix"


OPEN_FEEDBACK_STATUSES: frozenset[FeedbackStatus] = frozenset({FeedbackStatus.NEW, FeedbackStatus.TRIAGED, FeedbackStatus.PLANNED})


class LeaderboardType(StrEnum):
    SCRATCH = "scratch"
    HANDICAP = "handicap"


class CompetitionPhase(StrEnum):
    CURRENT = "current"
    UPCOMING = "upcoming"
    PAST = "past"


class Granularity(StrEnum):
    DAY = "day"
    WEEK = "week"
    MONTH = "month"

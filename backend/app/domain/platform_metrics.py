"""Pure KPI arithmetic for the platform owner dashboard (SPEC §3.12, ADR-0027). Stdlib only.

Money is in minor units (cents/pence). Cross-currency totals use indicative, fixed FX rates: they are good enough for
a gross-margin trend, never for accounting.
"""

from __future__ import annotations

from collections.abc import Iterator, Mapping
from dataclasses import dataclass, fields
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal
from enum import StrEnum

from app.domain import pricing
from app.domain.enums import BillingInterval, Currency, Granularity, PlanCode, SubscriptionStatus

# PRICING.md §2: AI + variable cost planning figure, €0.006 per card = 0.6 euro cents.
AI_COST_PER_CARD_EUR_CENTS = Decimal("0.6")
# Indicative conversion to EUR (ADR-0027); reviewed with the pricing table, not live rates.
EUR_PER_UNIT: dict[Currency, Decimal] = {Currency.EUR: Decimal("1"), Currency.GBP: Decimal("1.17"), Currency.USD: Decimal("0.92")}
PAID_STATUSES: frozenset[SubscriptionStatus] = frozenset({SubscriptionStatus.ACTIVE, SubscriptionStatus.PAST_DUE})
MAX_RANGE_DAYS = 731
DEFAULT_RANGE_DAYS = 30
ACTIVE_WINDOW_DAYS = 30


class Lifecycle(StrEnum):
    TRIAL = "trial"
    PAID = "paid"
    CHURNED = "churned"


def _round(value: Decimal) -> int:
    return int(value.quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def ratio(numerator: float, denominator: float, digits: int = 4) -> float | None:
    if not denominator:
        return None
    return round(numerator / denominator, digits)


def is_promoter(score: int) -> bool:
    return score >= 9


def is_detractor(score: int) -> bool:
    return score <= 6


def nps(promoters: int, detractors: int, responses: int) -> int | None:
    """Net Promoter Score in -100..100: % promoters (9-10) minus % detractors (0-6)."""
    if responses <= 0:
        return None
    return _round(Decimal(100 * (promoters - detractors)) / Decimal(responses))


def lifecycle(plan_code: PlanCode | None, status: SubscriptionStatus | None, deleted: bool) -> Lifecycle:
    if deleted or status in pricing.INACTIVE_STATUSES:
        return Lifecycle.CHURNED
    if plan_code is None or plan_code is PlanCode.TRIAL:
        return Lifecycle.TRIAL
    return Lifecycle.PAID


def mrr_minor(plan_code: PlanCode, interval: BillingInterval | None, currency: Currency | None) -> int:
    """Monthly recurring revenue of one subscription; annual prices are spread over 12 months."""
    plan = pricing.PLANS[plan_code]
    if currency is None or currency not in plan.prices:
        return 0
    price = plan.prices[currency]
    if interval is BillingInterval.YEAR:
        return _round(Decimal(price.year) / 12)
    return price.month


def to_eur_minor(amount_minor: int, currency: Currency) -> int:
    return _round(Decimal(amount_minor) * EUR_PER_UNIT[currency])


def ai_cost_eur_minor(cards: int) -> int:
    return _round(AI_COST_PER_CARD_EUR_CENTS * cards)


def gross_margin(revenue_minor: int, cost_minor: int) -> float | None:
    if revenue_minor <= 0:
        return None
    return round((revenue_minor - cost_minor) / revenue_minor, 4)


# --- dates ------------------------------------------------------------------------------------


def days(start: date, end: date) -> Iterator[date]:
    current = start
    while current <= end:
        yield current
        current += timedelta(days=1)


def resolve_range(date_from: date | None, date_to: date | None, today: date) -> tuple[date, date]:
    end = date_to or today
    start = date_from or end - timedelta(days=DEFAULT_RANGE_DAYS - 1)
    if start > end:
        raise ValueError("from must not be after to")
    if (end - start).days + 1 > MAX_RANGE_DAYS:
        raise ValueError(f"range must not exceed {MAX_RANGE_DAYS} days")
    return start, end


def bucket_start(day: date, granularity: Granularity) -> date:
    if granularity is Granularity.WEEK:
        return day - timedelta(days=day.weekday())
    if granularity is Granularity.MONTH:
        return day.replace(day=1)
    return day


def buckets(start: date, end: date, granularity: Granularity) -> list[date]:
    return sorted({bucket_start(d, granularity) for d in days(start, end)})


def series(values: Mapping[date, int], start: date, end: date, granularity: Granularity) -> list[tuple[date, int]]:
    """Sum daily values into contiguous buckets; empty buckets are 0 so charts have no gaps."""
    totals = dict.fromkeys(buckets(start, end, granularity), 0)
    for day, value in values.items():
        if start <= day <= end:
            totals[bucket_start(day, granularity)] += value
    return sorted(totals.items())


def card_windows(today: date) -> dict[str, tuple[date, date]]:
    """Fixed windows for the "cards scanned" KPI, all ending today (UTC)."""
    return {
        "today": (today, today),
        "last_7_days": (today - timedelta(days=6), today),
        "last_30_days": (today - timedelta(days=29), today),
        "month_to_date": (today.replace(day=1), today),
        "last_12_months": (today - timedelta(days=364), today),
    }


# --- daily statistics -------------------------------------------------------------------------


@dataclass
class DailyStats:
    """One club-day (or any sum of them): the shape of a `platform_daily_stats` row."""

    scans_created: int = 0
    scans_approved: int = 0
    scans_auto_approved: int = 0
    cells_total: int = 0
    cells_corrected: int = 0
    confidence_sum: float = 0.0
    feedback_count: int = 0
    rating_sum: int = 0
    ratings_satisfied: int = 0
    nps_count: int = 0
    nps_promoters: int = 0
    nps_detractors: int = 0

    def add(self, other: DailyStats) -> DailyStats:
        for f in fields(self):
            setattr(self, f.name, getattr(self, f.name) + getattr(other, f.name))
        return self

    @property
    def is_empty(self) -> bool:
        return all(not getattr(self, f.name) for f in fields(self))

    def as_row(self) -> dict[str, int | float]:
        return {f.name: getattr(self, f.name) for f in fields(self)}

    def quality(self) -> dict[str, float | int | None]:
        """Rates shown on every drill level."""
        return {
            "auto_approve_rate": ratio(self.scans_auto_approved, self.scans_approved),
            "avg_confidence": ratio(self.confidence_sum, self.cells_total),
            "correction_rate": ratio(self.cells_corrected, self.cells_total),
        }

    def satisfaction(self) -> dict[str, float | int | None]:
        return {
            "responses": self.feedback_count,
            "csat_avg": None if not self.feedback_count else round(self.rating_sum / self.feedback_count, 2),
            "csat_pct": ratio(self.ratings_satisfied, self.feedback_count),
            "nps": nps(self.nps_promoters, self.nps_detractors, self.nps_count),
            "nps_responses": self.nps_count,
        }


def total(stats: Mapping[object, DailyStats]) -> DailyStats:
    result = DailyStats()
    for value in stats.values():
        result.add(value)
    return result

"""Plans, limits and the registration decision table (PRICING.md, single source of truth)."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from app.domain.enums import BillingInterval, Currency, PlanCode, SubscriptionStatus

TRIAL_CARDS = 10  # product owner decision: 10 cards valid for 1 month (PRICING.md §1.1)
TRIAL_MONTHS = 1  # one calendar month from club creation (e.g. 31 Jan -> 28/29 Feb)
OVERAGE_CAP_MULTIPLIER = 3

INACTIVE_STATUSES: frozenset[SubscriptionStatus] = frozenset(
    {
        SubscriptionStatus.CANCELED,
        SubscriptionStatus.UNPAID,
        SubscriptionStatus.INCOMPLETE,
        SubscriptionStatus.INCOMPLETE_EXPIRED,
        SubscriptionStatus.TRIAL_EXPIRED,
    }
)


@dataclass(frozen=True)
class Price:
    month: int
    year: int
    overage_per_card: int

    def to_dict(self) -> dict[str, int]:
        return {"month": self.month, "year": self.year, "overage_per_card": self.overage_per_card}

    def amount(self, interval: BillingInterval) -> int:
        return self.month if interval is BillingInterval.MONTH else self.year


@dataclass(frozen=True)
class Plan:
    code: PlanCode
    included_cards: int
    max_members: int | None
    max_courses: int | None
    overage_allowed: bool
    webhooks_enabled: bool
    trial_months: int | None
    prices: Mapping[Currency, Price] = field(default_factory=dict)

    @property
    def is_trial(self) -> bool:
        return self.code is PlanCode.TRIAL

    def to_dict(self) -> dict[str, Any]:
        return {
            "code": self.code.value,
            "included_cards": self.included_cards,
            "trial_months": self.trial_months,
            "max_members": self.max_members,
            "max_courses": self.max_courses,
            "overage_allowed": self.overage_allowed,
            "webhooks_enabled": self.webhooks_enabled,
            "prices": {cur.value: price.to_dict() for cur, price in self.prices.items()},
        }


def _prices(eur: int, gbp: int, usd: int) -> dict[Currency, Price]:
    return {
        Currency.EUR: Price(eur, eur * 10, 5),
        Currency.GBP: Price(gbp, gbp * 10, 4),
        Currency.USD: Price(usd, usd * 10, 6),
    }


PLANS: dict[PlanCode, Plan] = {
    PlanCode.TRIAL: Plan(PlanCode.TRIAL, TRIAL_CARDS, 2, 1, False, False, TRIAL_MONTHS, {}),
    PlanCode.STARTER: Plan(PlanCode.STARTER, 250, 3, 1, True, False, None, _prices(1900, 1600, 2100)),
    PlanCode.CLUB: Plan(PlanCode.CLUB, 800, 10, 3, True, False, None, _prices(3900, 3300, 4300)),
    PlanCode.PRO: Plan(PlanCode.PRO, 2000, 25, 5, True, True, None, _prices(6900, 5900, 7500)),
    PlanCode.PREMIER: Plan(PlanCode.PREMIER, 5000, None, None, True, True, None, _prices(12900, 10900, 13900)),
}
PAID_PLANS: tuple[PlanCode, ...] = (PlanCode.STARTER, PlanCode.CLUB, PlanCode.PRO, PlanCode.PREMIER)


def add_months(start: datetime, months: int) -> datetime:
    """Same day-of-month and time `months` later, clamped to the month's last day (31 Jan + 1 -> 28/29 Feb)."""
    total = start.month - 1 + months
    year, month = start.year + total // 12, total % 12 + 1
    next_first = datetime(year + (month == 12), month % 12 + 1, 1)
    last_day = (next_first - datetime(year, month, 1)).days
    return start.replace(year=year, month=month, day=min(start.day, last_day))


def trial_end(started_at: datetime, plan: Plan | None = None) -> datetime:
    """End of the trial that started at `started_at` (exclusive): one calendar month later."""
    months = (plan or PLANS[PlanCode.TRIAL]).trial_months or TRIAL_MONTHS
    return add_months(started_at, months)


@dataclass(frozen=True)
class Decision:
    allowed: bool
    error_code: str | None
    is_overage: bool


def cap_cards(plan: Plan, monthly_card_cap: int | None) -> int:
    """Hard per-period limit: trial total, or min(club cap, 3 x included) on paid plans."""
    if not plan.overage_allowed:
        return plan.included_cards
    platform_cap = OVERAGE_CAP_MULTIPLIER * plan.included_cards
    return platform_cap if monthly_card_cap is None else min(monthly_card_cap, platform_cap)


def check_registration(
    plan: Plan,
    status: SubscriptionStatus,
    used_cards: int,
    trial_ends_at: datetime | None,
    now: datetime,
    monthly_card_cap: int | None,
) -> Decision:
    """Decision table of PRICING.md §6, evaluated in order."""
    if plan.is_trial:
        if trial_ends_at is not None and now > trial_ends_at:
            return Decision(False, "trial_expired", False)
        if used_cards >= plan.included_cards:
            return Decision(False, "trial_limit_reached", False)
    if status in INACTIVE_STATUSES:
        return Decision(False, "subscription_inactive", False)
    if plan.is_trial:
        return Decision(True, None, False)
    if used_cards >= cap_cards(plan, monthly_card_cap):
        return Decision(False, "monthly_cap_reached", False)
    if used_cards >= plan.included_cards:
        return Decision(True, None, True)
    return Decision(True, None, False)


def lookup_key(plan: PlanCode, interval: BillingInterval, currency: Currency) -> str:
    return f"cardsnap_{plan.value}_{interval.value}_{currency.value.lower()}"


def overage_lookup_key(currency: Currency) -> str:
    return f"cardsnap_overage_{currency.value.lower()}"


def parse_lookup_key(key: str | None) -> tuple[PlanCode, BillingInterval, Currency] | None:
    """Inverse of lookup_key; None for unknown keys."""
    parts = (key or "").split("_")
    if len(parts) != 4 or parts[0] != "cardsnap":
        return None
    try:
        plan = PlanCode(parts[1])
        interval = BillingInterval(parts[2])
        currency = Currency(parts[3].upper())
    except ValueError:
        return None
    if plan not in PAID_PLANS:
        return None
    return plan, interval, currency

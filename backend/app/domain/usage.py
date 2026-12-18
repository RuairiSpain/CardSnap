"""Usage periods and summaries (SPEC §4.9, ADR-0010)."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from app.domain.enums import Currency
from app.domain.pricing import Plan, cap_cards

TRIAL_PERIOD = "trial"


def period_of(dt: datetime) -> str:
    """UTC calendar month 'YYYY-MM'; naive datetimes are treated as UTC."""
    utc = dt.astimezone(UTC) if dt.tzinfo is not None else dt
    return f"{utc.year:04d}-{utc.month:02d}"


def previous_period(dt: datetime) -> str:
    utc = dt.astimezone(UTC) if dt.tzinfo is not None else dt
    year, month = (utc.year - 1, 12) if utc.month == 1 else (utc.year, utc.month - 1)
    return f"{year:04d}-{month:02d}"


def period_for(plan: Plan, dt: datetime) -> str:
    return TRIAL_PERIOD if plan.is_trial else period_of(dt)


@dataclass(frozen=True)
class UsageSummary:
    period: str
    used_cards: int
    included_cards: int
    overage_cards: int
    remaining_included: int
    cap_cards: int
    overage_unit_amount: int | None
    currency: Currency | None

    def to_dict(self) -> dict[str, Any]:
        return {
            "period": self.period,
            "used_cards": self.used_cards,
            "included_cards": self.included_cards,
            "overage_cards": self.overage_cards,
            "remaining_included": self.remaining_included,
            "cap_cards": self.cap_cards,
            "overage_unit_amount": self.overage_unit_amount,
            "currency": self.currency.value if self.currency else None,
        }


def summarize(
    period: str,
    events: Iterable[tuple[int, bool]],
    plan: Plan,
    currency: Currency | None,
    monthly_card_cap: int | None,
) -> UsageSummary:
    """Aggregate (quantity, is_overage) events of one period."""
    used = 0
    overage = 0
    for quantity, is_overage in events:
        used += quantity
        if is_overage:
            overage += quantity
    price = plan.prices.get(currency) if currency is not None else None
    return UsageSummary(
        period=period,
        used_cards=used,
        included_cards=plan.included_cards,
        overage_cards=max(0, overage),
        remaining_included=max(0, plan.included_cards - used),
        cap_cards=cap_cards(plan, monthly_card_cap),
        overage_unit_amount=price.overage_per_card if price is not None else None,
        currency=currency,
    )

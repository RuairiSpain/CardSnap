"""Usage metering per UTC calendar month (trial: lifetime) and plan checks (ADR-0010, PRICING §6).

Concurrency (ADR-0025): `check()` is an early, friendly 402; the authoritative limit is enforced by `reserve_card`,
a single conditional `UPDATE usage_months SET used_cards = used_cards + 1 ... WHERE used_cards < cap`. The database
serialises concurrent updates of the row, so two scans racing for the last card cannot both succeed. All other
counter changes (credits, grants) are relative `UPDATE ... SET x = x + n` statements as well, never read-modify-write.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

import sqlalchemy as sa
from sqlalchemy.exc import IntegrityError

from app.core.errors import AppError
from app.db.models import Club, Subscription, UsageEvent, UsageMonth
from app.domain import pricing, usage
from app.domain.enums import PlanCode, UsageEventKind
from app.domain.pricing import Decision, Plan
from app.domain.usage import UsageSummary
from app.services.base import Service


class UsageService(Service):
    def club(self) -> Club:
        club = self.session.get(Club, self.club_id)
        if club is None:
            raise AppError("club_not_found")
        return club

    def subscription(self) -> Subscription:
        sub = self.repo(Subscription).first()
        if sub is None:
            raise AppError("internal_error", "Club has no subscription row")
        return sub

    def plan(self, sub: Subscription | None = None) -> Plan:
        return pricing.PLANS[(sub or self.subscription()).plan_code]

    def current_period(self, plan: Plan, now: datetime | None = None) -> str:
        return usage.period_for(plan, now or self.now())

    def used_cards(self, period: str) -> int:
        return self.repo(UsageEvent).sum(UsageEvent.quantity, UsageEvent.period == period)

    def summary(self, period: str | None = None) -> UsageSummary:
        club = self.club()
        sub = self.subscription()
        plan = self.plan(sub)
        period = period or self.current_period(plan)
        rows = self.session.execute(
            sa.select(UsageEvent.quantity, UsageEvent.is_overage).where(
                UsageEvent.club_id == self.club_id, UsageEvent.period == period
            )
        ).all()
        return usage.summarize(period, [(int(q), bool(o)) for q, o in rows], plan, club.currency, club.monthly_card_cap)

    def check(self) -> tuple[Decision, Plan, Subscription, int]:
        """Evaluate the registration decision table; raise 402 with the documented details."""
        club = self.club()
        sub = self.subscription()
        plan = self.plan(sub)
        used = self.used_cards(self.current_period(plan))
        decision = pricing.check_registration(plan, sub.status, used, sub.trial_ends_at, self.now(), club.monthly_card_cap)
        if not decision.allowed:
            raise AppError(
                str(decision.error_code),
                details={
                    "plan_code": plan.code.value,
                    "included_cards": plan.included_cards,
                    "used_cards": used,
                    "upgrade_url": f"{self.settings.app_base_url}/c/{self.club_id}/billing",
                },
            )
        return decision, plan, sub, used

    def _ensure_month(self, period: str) -> None:
        """Create the period's counter row if needed; a concurrent creator wins harmlessly (savepoint + unique key)."""
        if self.repo(UsageMonth).first(UsageMonth.period == period) is not None:
            return
        try:
            with self.session.begin_nested():
                self.repo(UsageMonth).add(UsageMonth(period=period, used_cards=0, overage_cards=0))
                self.session.flush()
        except IntegrityError:
            pass

    def _month_where(self, period: str) -> tuple[sa.ColumnElement[bool], ...]:
        return (UsageMonth.club_id == self.club_id, UsageMonth.period == period)

    def _refresh_month(self, period: str) -> None:
        """Core UPDATEs bypass the identity map; expire a loaded row so later reads see the database value."""
        for obj in list(self.session.identity_map.values()):
            if isinstance(obj, UsageMonth) and obj.club_id == self.club_id and obj.period == period:
                self.session.expire(obj)

    def _bump_month(self, period: str, quantity: int, is_overage: bool) -> None:
        self._ensure_month(period)
        values: dict[str, Any] = {"used_cards": UsageMonth.used_cards + quantity}
        if is_overage:
            values["overage_cards"] = UsageMonth.overage_cards + quantity
        self.session.execute(
            sa.update(UsageMonth).where(*self._month_where(period)).values(**values).execution_options(synchronize_session=False)
        )
        self._refresh_month(period)

    def reserve_card(self, plan: Plan) -> Decision:
        """Take one card of the current period, serialised per club and period; returns the binding decision.

        The relative `UPDATE usage_months SET used_cards = used_cards + 1` row-locks the period's counter until the
        transaction ends, so concurrent registrations for the same club queue up here. Only then is the decision table
        re-evaluated (a statement started after the lock sees every committed usage event), and a refusal rolls the
        increment back with the request. Two scans racing for the last card therefore cannot both succeed.
        """
        period = self.current_period(plan)
        self._ensure_month(period)
        self.session.execute(
            sa.update(UsageMonth)
            .where(*self._month_where(period))
            .values(used_cards=UsageMonth.used_cards + 1)
            .execution_options(synchronize_session=False)
        )
        self._refresh_month(period)
        decision, _plan, _sub, _used = self.check()
        if decision.is_overage:
            self.session.execute(
                sa.update(UsageMonth)
                .where(*self._month_where(period))
                .values(overage_cards=UsageMonth.overage_cards + 1)
                .execution_options(synchronize_session=False)
            )
            self._refresh_month(period)
        return decision

    def record_scan(self, scan_id: uuid.UUID, decision: Decision, plan: Plan) -> UsageEvent:
        """Reserve the card under the period lock, then write the usage event with the binding decision
        (`decision` is the optimistic pre-check from `check()` and may be stale under concurrency)."""
        binding = self.reserve_card(plan)
        event = self.repo(UsageEvent).add(
            UsageEvent(
                scan_id=scan_id,
                kind=UsageEventKind.SCAN,
                quantity=1,
                period=self.current_period(plan),
                plan_code=plan.code,
                is_overage=binding.is_overage,
                created_by_user_id=self.actor.user_id,
            )
        )
        return event

    def credit(self, scan_id: uuid.UUID) -> UsageEvent | None:
        """-1 credit for a pipeline quality rejection, in the period of the original event (idempotent)."""
        events = self.repo(UsageEvent)
        if events.first(UsageEvent.scan_id == scan_id, UsageEvent.kind == UsageEventKind.CREDIT) is not None:
            return None
        original = events.first(UsageEvent.scan_id == scan_id, UsageEvent.kind == UsageEventKind.SCAN)
        if original is None:
            return None
        credit = events.add(
            UsageEvent(
                scan_id=scan_id,
                kind=UsageEventKind.CREDIT,
                quantity=-1,
                period=original.period,
                plan_code=original.plan_code,
                is_overage=original.is_overage,
            )
        )
        self._bump_month(original.period, -1, original.is_overage)
        return credit

    def grant(self, cards: int, reason: str) -> UsageSummary:
        plan = self.plan()
        period = self.current_period(plan)
        self.repo(UsageEvent).add(
            UsageEvent(
                kind=UsageEventKind.GRANT,
                quantity=-cards,
                period=period,
                plan_code=plan.code,
                is_overage=False,
                note=reason[:200],
                created_by_user_id=self.actor.user_id,
            )
        )
        self._bump_month(period, -cards, False)
        self.audit("cards.granted", "subscription", None, {"cards": cards, "reason": reason})
        self.session.flush()
        return self.summary(period)

    def history(self, months: int) -> list[dict[str, Any]]:
        rows = self.repo(UsageMonth).list(order_by=[UsageMonth.period.desc()])
        sub = self.subscription()
        items: list[dict[str, Any]] = []
        for row in rows[:months]:
            plan_code = PlanCode.TRIAL if row.period == usage.TRIAL_PERIOD else sub.plan_code
            items.append(
                {
                    "period": row.period,
                    "used_cards": row.used_cards,
                    "included_cards": pricing.PLANS[plan_code].included_cards,
                    "overage_cards": max(0, row.overage_cards),
                    "overage_invoiced": row.overage_invoiced_at is not None,
                }
            )
        return items

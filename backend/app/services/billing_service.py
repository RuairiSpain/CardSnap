"""Billing: plan view, Stripe Checkout/Portal, webhooks and the monthly overage invoices (API.md §10, PRICING §5)."""

from __future__ import annotations

import logging
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from typing import Any

import sqlalchemy as sa
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core import audit
from app.core.clock import ensure_utc, iso
from app.core.container import Container
from app.core.errors import AppError
from app.db.models import Club, StripeEvent, Subscription, UsageMonth
from app.db.repositories.platform import ClubRepository, StripeEventRepository
from app.domain import pricing, usage
from app.domain.enums import BillingInterval, Currency, PlanCode, Role, SubscriptionStatus
from app.services.base import Service
from app.services.ports import BillingNotConfiguredError, BillingSignatureError, StripeSubscriptionInfo
from app.services.usage_service import UsageService

logger = logging.getLogger(__name__)
_STATUS_MAP = {s.value: s for s in SubscriptionStatus}
_STATUS_MAP["paused"] = SubscriptionStatus.UNPAID
_SUBSCRIPTION_EVENTS = frozenset({"customer.subscription.created", "customer.subscription.updated", "customer.subscription.deleted"})
_INVOICE_EVENTS = frozenset({"invoice.paid", "invoice.payment_failed"})


@contextmanager
def billing_errors() -> Iterator[None]:
    try:
        yield
    except BillingNotConfiguredError as exc:
        raise AppError("billing_not_configured", str(exc)) from exc


def effective_status(sub: Subscription, now: datetime) -> SubscriptionStatus:
    if sub.plan_code is PlanCode.TRIAL and sub.trial_ends_at is not None and now > ensure_utc(sub.trial_ends_at):
        return SubscriptionStatus.TRIAL_EXPIRED
    return sub.status


def _ts(value: int | None) -> datetime | None:
    return datetime.fromtimestamp(value, UTC) if value else None


class BillingService(Service):
    def view(self) -> dict[str, Any]:
        usage_service = self.other(UsageService)
        club = usage_service.club()
        sub = usage_service.subscription()
        plan = pricing.PLANS[sub.plan_code]
        return {
            "plan_code": sub.plan_code.value,
            "interval": sub.interval.value if sub.interval else None,
            "currency": club.currency.value if club.currency else None,
            "subscription_status": effective_status(sub, self.now()).value,
            "current_period_end": iso(sub.current_period_end),
            "cancel_at_period_end": sub.cancel_at_period_end,
            "trial_ends_at": iso(sub.trial_ends_at) if plan.is_trial else None,
            "plan": plan.to_dict(),
            "usage": usage_service.summary().to_dict(),
            "can_manage": self.actor.role is Role.OWNER,
        }

    def checkout(self, plan_code: PlanCode, interval: BillingInterval, currency: Currency, email: str) -> dict[str, str]:
        usage_service = self.other(UsageService)
        club = usage_service.club()
        sub = usage_service.subscription()
        if sub.stripe_subscription_id and sub.status not in (SubscriptionStatus.CANCELED, SubscriptionStatus.INCOMPLETE_EXPIRED):
            raise AppError("subscription_exists")
        if club.currency is not None and club.currency is not currency:
            raise AppError("currency_locked", details={"currency": club.currency.value})
        base = f"{self.settings.app_base_url}/c/{club.id}/billing"
        with billing_errors():
            url = self.container.billing.create_checkout_session(
                club_id=str(club.id),
                customer_id=sub.stripe_customer_id,
                email=email,
                lookup_key=pricing.lookup_key(plan_code, interval, currency),
                currency=currency.value,
                success_url=f"{base}?checkout=success",
                cancel_url=f"{base}?checkout=cancel",
            )
        return {"url": url}

    def portal(self) -> dict[str, str]:
        sub = self.other(UsageService).subscription()
        if not sub.stripe_customer_id:
            raise AppError("no_customer")
        with billing_errors():
            url = self.container.billing.create_portal_session(
                customer_id=sub.stripe_customer_id, return_url=f"{self.settings.app_base_url}/c/{self.club_id}/billing"
            )
        return {"url": url}


# --- webhook (platform-level, not bound to one tenant) -----------------------------------------


def handle_stripe_webhook(session: Session, container: Container, payload: bytes, signature: str) -> None:
    try:
        with billing_errors():
            event = container.billing.parse_webhook(payload, signature)
    except BillingSignatureError as exc:
        raise AppError("stripe_signature_invalid") from exc
    events = StripeEventRepository(session)
    record = events.get(event.id)
    if record is not None and record.processed_at is not None:
        return
    if record is None:
        record = events.add(StripeEvent(id=event.id, type=event.type))
        try:
            # Insert-first idempotency: a concurrent delivery of the same event loses the primary-key race here.
            session.flush()
        except IntegrityError as exc:
            # The request's unit of work rolls back; 409 makes Stripe retry later, when the other delivery has either
            # committed (-> 200 above) or rolled back (-> processed by the retry).
            raise AppError("conflict", "Stripe event is being processed") from exc
    data = dict(event.data)
    subscription_id: str | None = None
    club_hint: str | None = None
    if event.type == "checkout.session.completed":
        subscription_id = data.get("subscription")
        club_hint = data.get("client_reference_id") or (data.get("metadata") or {}).get("club_id")
        _link_customer(session, club_hint, data.get("customer"), subscription_id)
    elif event.type in _SUBSCRIPTION_EVENTS:
        subscription_id = data.get("id")
    elif event.type in _INVOICE_EVENTS:
        subscription_id = data.get("subscription")
    if subscription_id:
        with billing_errors():
            info = container.billing.get_subscription(str(subscription_id))
        sub = sync_subscription(session, info, club_hint)
        record.club_id = sub.club_id if sub else None
    record.processed_at = container.clock.now()
    session.flush()


def _parse_uuid(value: str | None) -> uuid.UUID | None:
    try:
        return uuid.UUID(str(value)) if value else None
    except ValueError:
        return None


def _link_customer(session: Session, club_hint: str | None, customer_id: str | None, subscription_id: str | None) -> None:
    club_id = _parse_uuid(club_hint)
    if club_id is None:
        return
    sub = ClubRepository(session).subscription_of(club_id)
    if sub is None:
        return
    if customer_id:
        sub.stripe_customer_id = customer_id
    if subscription_id:
        sub.stripe_subscription_id = subscription_id
    session.flush()


def sync_subscription(session: Session, info: StripeSubscriptionInfo, club_hint: str | None = None) -> Subscription | None:
    """Mirror a (re-fetched) Stripe subscription into `subscriptions` (ADR-0011)."""
    clubs = ClubRepository(session)
    sub = clubs.subscription_by_stripe_id(info.id) or clubs.subscription_by_customer(info.customer_id)
    if sub is None:
        club_id = _parse_uuid(info.club_id) or _parse_uuid(club_hint)
        sub = clubs.subscription_of(club_id) if club_id else None
    if sub is None:
        logger.warning("stripe subscription %s does not match any club", info.id)
        return None
    parsed = pricing.parse_lookup_key(info.lookup_key)
    previous = (sub.plan_code.value, sub.status.value)
    if parsed is not None:
        plan, interval, currency = parsed
        sub.plan_code, sub.interval = plan, interval
        club = session.get(Club, sub.club_id)
        if club is not None and club.currency is None:
            club.currency = currency
    sub.stripe_subscription_id = info.id
    sub.stripe_customer_id = info.customer_id
    sub.stripe_price_lookup_key = info.lookup_key
    sub.status = _STATUS_MAP.get(info.status, SubscriptionStatus.UNPAID)
    sub.current_period_start = _ts(info.current_period_start)
    sub.current_period_end = _ts(info.current_period_end)
    sub.cancel_at_period_end = info.cancel_at_period_end
    audit.record(
        session,
        action="subscription.changed",
        entity_type="subscription",
        entity_id=sub.id,
        club_id=sub.club_id,
        user_id=None,
        data={"from": previous, "to": [sub.plan_code.value, sub.status.value]},
    )
    session.flush()
    return sub


# --- monthly overage timer -------------------------------------------------------------------


def run_monthly_overage(container: Container, now: datetime) -> list[str]:
    """Invoice last month's overage for every club once (idempotency key overage-{club}-{period})."""
    period = usage.previous_period(now)
    invoiced: list[str] = []
    with container.session() as session:
        months = list(
            session.scalars(
                sa.select(UsageMonth).where(
                    UsageMonth.period == period, UsageMonth.overage_cards > 0, UsageMonth.overage_invoiced_at.is_(None)
                )
            )
        )
        targets = [(m.id, m.club_id) for m in months]
    for month_id, club_id in targets:
        try:
            with container.session() as session:
                if _invoice_month(session, container, month_id, club_id, period, now):
                    invoiced.append(str(club_id))
        except Exception:  # noqa: BLE001 - one club must not block the others; the timer can be re-run
            logger.exception("overage invoicing failed for club %s", club_id)
    return invoiced


def _invoice_month(session: Session, container: Container, month_id: uuid.UUID, club_id: uuid.UUID, period: str, now: datetime) -> bool:
    month = session.get(UsageMonth, month_id)
    club = session.get(Club, club_id)
    sub = ClubRepository(session).subscription_of(club_id)
    if month is None or club is None or sub is None or not sub.stripe_customer_id or club.currency is None:
        return False
    invoice_id = container.billing.invoice_overage(
        customer_id=sub.stripe_customer_id,
        lookup_key=pricing.overage_lookup_key(club.currency),
        quantity=month.overage_cards,
        period=period,
        idempotency_key=f"overage-{club_id}-{period}",
    )
    month.stripe_invoice_id = invoice_id
    month.overage_invoiced_at = now
    session.flush()
    return True


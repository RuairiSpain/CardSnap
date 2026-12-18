"""Stripe Checkout, Customer Portal, webhooks and overage invoices (ADR-0011, PRICING §5)."""

from __future__ import annotations

from typing import Any

import stripe

from app.services.ports import (
    BillingEvent,
    BillingNotConfiguredError,
    BillingSignatureError,
    StripeSubscriptionInfo,
)


# Stripe signs `t=<unix>,v1=<hmac>`; events older/newer than this window are replays and rejected (ADR-0025).
WEBHOOK_TOLERANCE_SECONDS = 300


def _get(obj: Any, key: str, default: Any = None) -> Any:
    try:
        return obj[key]
    except (KeyError, TypeError, IndexError):
        return default


class StripeBilling:
    def __init__(self, secret_key: str, webhook_secret: str, tax_enabled: bool, client: Any = None) -> None:
        self.secret_key = secret_key
        self.webhook_secret = webhook_secret
        self.tax_enabled = tax_enabled
        self._client = client

    @property
    def client(self) -> Any:
        if not self.secret_key:
            raise BillingNotConfiguredError("STRIPE_SECRET_KEY is empty")
        if self._client is None:
            self._client = stripe.StripeClient(self.secret_key)
        return self._client

    def _price_id(self, lookup_key: str) -> str:
        prices = self.client.prices.list(params={"lookup_keys": [lookup_key], "active": True, "limit": 1})
        data = _get(prices, "data") or []
        if not data:
            raise BillingNotConfiguredError(f"no Stripe price with lookup key {lookup_key}")
        return str(data[0]["id"])

    def create_checkout_session(
        self,
        *,
        club_id: str,
        customer_id: str | None,
        email: str,
        lookup_key: str,
        currency: str,
        success_url: str,
        cancel_url: str,
    ) -> str:
        params: dict[str, Any] = {
            "mode": "subscription",
            "line_items": [{"price": self._price_id(lookup_key), "quantity": 1}],
            "client_reference_id": club_id,
            "metadata": {"club_id": club_id},
            "subscription_data": {"metadata": {"club_id": club_id}},
            "automatic_tax": {"enabled": self.tax_enabled},
            "allow_promotion_codes": True,
            "success_url": success_url,
            "cancel_url": cancel_url,
        }
        if customer_id:
            params["customer"] = customer_id
            params["customer_update"] = {"address": "auto"}
        else:
            params["customer_email"] = email
        session = self.client.checkout.sessions.create(params=params)
        return str(session["url"])

    def create_portal_session(self, *, customer_id: str, return_url: str) -> str:
        session = self.client.billing_portal.sessions.create(params={"customer": customer_id, "return_url": return_url})
        return str(session["url"])

    def parse_webhook(self, payload: bytes, signature: str) -> BillingEvent:
        if not self.webhook_secret:
            raise BillingNotConfiguredError("STRIPE_WEBHOOK_SECRET is empty")
        try:
            event = stripe.Webhook.construct_event(payload, signature, self.webhook_secret, tolerance=WEBHOOK_TOLERANCE_SECONDS)
        except (ValueError, stripe.SignatureVerificationError) as exc:
            raise BillingSignatureError(str(exc)) from exc
        obj = event["data"]["object"]
        data = obj.to_dict() if hasattr(obj, "to_dict") else dict(obj)
        return BillingEvent(id=str(event["id"]), type=str(event["type"]), data=data)

    def get_subscription(self, subscription_id: str) -> StripeSubscriptionInfo:
        sub = self.client.subscriptions.retrieve(subscription_id, params={"expand": ["items.data.price"]})
        items = _get(_get(sub, "items"), "data") or []
        item = items[0] if items else {}
        price = _get(item, "price") or {}
        metadata = _get(sub, "metadata") or {}
        return StripeSubscriptionInfo(
            id=str(sub["id"]),
            customer_id=str(sub["customer"]),
            status=str(sub["status"]),
            lookup_key=_get(price, "lookup_key"),
            current_period_start=_get(sub, "current_period_start") or _get(item, "current_period_start"),
            current_period_end=_get(sub, "current_period_end") or _get(item, "current_period_end"),
            cancel_at_period_end=bool(_get(sub, "cancel_at_period_end", False)),
            club_id=_get(metadata, "club_id"),
        )

    def invoice_overage(self, *, customer_id: str, lookup_key: str, quantity: int, period: str, idempotency_key: str) -> str:
        price_id = self._price_id(lookup_key)
        self.client.invoice_items.create(
            params={
                "customer": customer_id,
                "price": price_id,
                "quantity": quantity,
                "description": f"Overage cards {period}",
            },
            options={"idempotency_key": f"{idempotency_key}-item"},
        )
        invoice = self.client.invoices.create(
            params={"customer": customer_id, "auto_advance": True, "pending_invoice_items_behavior": "include"},
            options={"idempotency_key": idempotency_key},
        )
        finalized = self.client.invoices.finalize_invoice(invoice["id"], options={"idempotency_key": f"{idempotency_key}-finalize"})
        return str(finalized["id"])

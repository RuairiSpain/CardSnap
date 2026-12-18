"""In-memory billing used locally and in tests. Webhook signatures are `hex(hmac_sha256(secret, payload))`."""

from __future__ import annotations

import hashlib
import hmac
import json
from typing import Any

from app.services.ports import BillingEvent, BillingSignatureError, StripeSubscriptionInfo

FAKE_WEBHOOK_SECRET = "whsec_fake"


class FakeBilling:
    def __init__(self, app_base_url: str = "http://localhost:5173", webhook_secret: str = FAKE_WEBHOOK_SECRET) -> None:
        self.app_base_url = app_base_url.rstrip("/")
        self.webhook_secret = webhook_secret
        self.subscriptions: dict[str, StripeSubscriptionInfo] = {}
        self.checkouts: list[dict[str, Any]] = []
        self.invoices: list[dict[str, Any]] = []

    def sign(self, payload: bytes) -> str:
        return hmac.new(self.webhook_secret.encode(), payload, hashlib.sha256).hexdigest()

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
        self.checkouts.append({"club_id": club_id, "customer_id": customer_id, "lookup_key": lookup_key, "currency": currency})
        return f"{self.app_base_url}/fake-checkout?club={club_id}&price={lookup_key}"

    def create_portal_session(self, *, customer_id: str, return_url: str) -> str:
        return f"{self.app_base_url}/fake-portal?customer={customer_id}"

    def parse_webhook(self, payload: bytes, signature: str) -> BillingEvent:
        if not hmac.compare_digest(self.sign(payload), signature):
            raise BillingSignatureError("bad signature")
        event = json.loads(payload)
        return BillingEvent(id=str(event["id"]), type=str(event["type"]), data=event["data"]["object"])

    def get_subscription(self, subscription_id: str) -> StripeSubscriptionInfo:
        return self.subscriptions[subscription_id]

    def invoice_overage(self, *, customer_id: str, lookup_key: str, quantity: int, period: str, idempotency_key: str) -> str:
        for existing in self.invoices:
            if existing["idempotency_key"] == idempotency_key:
                return str(existing["id"])
        invoice_id = f"in_fake_{len(self.invoices) + 1}"
        self.invoices.append(
            {"id": invoice_id, "customer_id": customer_id, "lookup_key": lookup_key, "quantity": quantity, "period": period,
             "idempotency_key": idempotency_key}
        )
        return invoice_id

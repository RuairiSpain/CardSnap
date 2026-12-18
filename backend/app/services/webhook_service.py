"""Outbound webhooks: endpoints, HMAC-signed deliveries with back-off (API.md §10.7, ADR-0019, ADR-0025).

Signing secrets are shown once (create / rotate) and stored sealed with AES-256-GCM (app.core.secret_box), bound to
their club and endpoint id. Every delivery carries `X-CardSnap-Signature: t=<unix>,v1=<hex HMAC-SHA256>` over
`"<t>." + body`; receivers verify it with `verify_signature` semantics and reject timestamps outside a 5-minute
window (replay protection) and delivery ids they have already processed.
"""

from __future__ import annotations

import json
import logging
import uuid
from datetime import timedelta
from typing import Any

from app.core.clock import iso
from app.core.errors import AppError
from app.core.secret_box import SecretBoxError, is_sealed
from app.core.webhook_signing import new_secret, render_secret, secret_aad, secret_bytes, signature_header
from app.core.ssrf import is_safe_webhook_url
from app.db.models import WebhookDelivery, WebhookEndpoint
from app.domain import pricing
from app.domain.enums import WebhookDeliveryStatus, WebhookEventType
from app.services.base import Service
from app.services.pagination import Page, paginate
from app.services.usage_service import UsageService
from app.services.views import webhook_endpoint_view

logger = logging.getLogger(__name__)
BACKOFF: tuple[timedelta, ...] = (
    timedelta(minutes=1),
    timedelta(minutes=5),
    timedelta(minutes=30),
    timedelta(hours=2),
    timedelta(hours=12),
)
AUTO_DISABLE_AFTER = 20
TIMEOUT_SECONDS = 10.0


class WebhookService(Service):
    resolver: Any = None

    def _safe(self, url: str) -> bool:
        return is_safe_webhook_url(url, self.resolver) if self.resolver is not None else is_safe_webhook_url(url)

    def plan_allows(self) -> bool:
        return pricing.PLANS[self.other(UsageService).subscription().plan_code].webhooks_enabled

    def require_plan(self) -> None:
        if not self.plan_allows():
            raise AppError("plan_feature_unavailable", details={"feature": "webhooks"})

    def get(self, endpoint_id: uuid.UUID) -> WebhookEndpoint:
        return self.repo(WebhookEndpoint).require(endpoint_id, "webhook")

    def list(self) -> list[dict[str, Any]]:
        self.require_plan()
        endpoints = self.repo(WebhookEndpoint).list(order_by=[WebhookEndpoint.created_at, WebhookEndpoint.id])
        return [webhook_endpoint_view(e) for e in endpoints]

    def _validate_url(self, url: str) -> None:
        if not self._safe(url):
            raise AppError("webhook_url_invalid")

    def _seal(self, endpoint_id: uuid.UUID, secret: str) -> str:
        return self.container.secret_box.seal(secret_bytes(secret), secret_aad(self.club_id, endpoint_id))

    def signing_secret(self, endpoint: WebhookEndpoint) -> str:
        """The plaintext secret; legacy rows stored before ADR-0025 are plaintext until their next rotation."""
        if not is_sealed(endpoint.secret):
            logger.warning("webhook endpoint %s has a legacy plaintext secret; rotate it", endpoint.id)
            return endpoint.secret
        return render_secret(self.container.secret_box.open(endpoint.secret, secret_aad(endpoint.club_id, endpoint.id)))

    def create(self, url: str, events: list[WebhookEventType]) -> dict[str, Any]:
        self.require_plan()
        self._validate_url(url)
        secret = new_secret()
        endpoint_id = uuid.uuid4()
        endpoint = self.repo(WebhookEndpoint).add(
            WebhookEndpoint(
                id=endpoint_id,
                url=url,
                secret=self._seal(endpoint_id, secret),
                events=[e.value for e in events],
                active=True,
                failure_count=0,
            )
        )
        self.session.flush()
        self.audit("webhook.created", "webhook", endpoint.id, {"url": url, "events": endpoint.events})
        return {"endpoint": webhook_endpoint_view(endpoint), "secret": secret}

    def update(self, endpoint_id: uuid.UUID, data: dict[str, Any]) -> dict[str, Any]:
        self.require_plan()
        endpoint = self.get(endpoint_id)
        if data.get("url") is not None:
            self._validate_url(data["url"])
            endpoint.url = data["url"]
        if data.get("events") is not None:
            endpoint.events = [WebhookEventType(e).value for e in data["events"]]
        if data.get("active") is not None:
            endpoint.active = data["active"]
            if endpoint.active:
                endpoint.failure_count = 0
        self.audit("webhook.updated", "webhook", endpoint.id, {"url": endpoint.url, "active": endpoint.active})
        self.session.flush()
        return webhook_endpoint_view(endpoint)

    def delete(self, endpoint_id: uuid.UUID) -> None:
        self.require_plan()
        endpoint = self.get(endpoint_id)
        self.repo(WebhookDelivery).delete_where(WebhookDelivery.endpoint_id == endpoint.id)
        self.audit("webhook.deleted", "webhook", endpoint.id, {"url": endpoint.url})
        self.repo(WebhookEndpoint).delete(endpoint)
        self.session.flush()

    def rotate(self, endpoint_id: uuid.UUID) -> dict[str, str]:
        self.require_plan()
        endpoint = self.get(endpoint_id)
        secret = new_secret()
        endpoint.secret = self._seal(endpoint.id, secret)
        self.audit("webhook.updated", "webhook", endpoint.id, {"rotated": True})
        self.session.flush()
        return {"secret": secret}

    def test(self, endpoint_id: uuid.UUID) -> dict[str, str]:
        self.require_plan()
        endpoint = self.get(endpoint_id)
        delivery = self._create_delivery(endpoint, WebhookEventType.PING, {"message": "ping"})
        return {"delivery_id": str(delivery.id)}

    def deliveries(self, endpoint_id: uuid.UUID, limit: int, cursor: str | None) -> Page[WebhookDelivery]:
        self.require_plan()
        endpoint = self.get(endpoint_id)
        stmt = (
            self.repo(WebhookDelivery)
            .where(WebhookDelivery.endpoint_id == endpoint.id)
            .order_by(WebhookDelivery.created_at.desc(), WebhookDelivery.id)
        )
        return paginate(self.session, stmt, limit, cursor)

    # --- emission & delivery --------------------------------------------------------------------

    def _create_delivery(self, endpoint: WebhookEndpoint, event: WebhookEventType, data: dict[str, Any]) -> WebhookDelivery:
        delivery_id = uuid.uuid4()
        payload = {
            "id": str(delivery_id),
            "type": event.value,
            "created_at": iso(self.now()),
            "club_id": str(self.club_id),
            "data": data,
        }
        delivery = self.repo(WebhookDelivery).add(
            WebhookDelivery(
                id=delivery_id,
                endpoint_id=endpoint.id,
                event_type=event,
                payload=payload,
                status=WebhookDeliveryStatus.PENDING,
                attempts=0,
                next_attempt_at=self.now(),
            )
        )
        self.session.flush()
        self.enqueue_webhook(delivery.id)
        return delivery

    def emit(self, event: WebhookEventType, data: dict[str, Any]) -> list[WebhookDelivery]:
        """Create one delivery per active endpoint subscribed to the event (no-op without the plan feature)."""
        if not self.plan_allows():
            return []
        endpoints = self.repo(WebhookEndpoint).list(WebhookEndpoint.active.is_(True))
        return [self._create_delivery(e, event, data) for e in endpoints if event.value in (e.events or [])]

    def deliver(self, delivery_id: uuid.UUID) -> None:
        delivery = self.repo(WebhookDelivery).get(delivery_id)
        if delivery is None or delivery.status is not WebhookDeliveryStatus.PENDING:
            return
        endpoint = self.repo(WebhookEndpoint).get(delivery.endpoint_id)
        if endpoint is None or not endpoint.active:
            delivery.status = WebhookDeliveryStatus.FAILED
            delivery.last_error = "endpoint inactive"
            delivery.next_attempt_at = None
            self.session.flush()
            return
        body = json.dumps(delivery.payload, separators=(",", ":"), sort_keys=True).encode()
        timestamp = int(self.now().timestamp())
        delivery.attempts += 1
        status_code: int | None = None
        error: str | None = None
        try:
            secret = self.signing_secret(endpoint)
        except SecretBoxError:
            logger.error("webhook endpoint %s secret cannot be decrypted (key missing or rotated out)", endpoint.id)
            secret = ""
            error = "signing secret unavailable; rotate the secret"
        headers = {
            "Content-Type": "application/json",
            "User-Agent": "CardSnap-Webhooks/1",
            "X-CardSnap-Event": delivery.event_type.value,
            "X-CardSnap-Delivery": str(delivery.id),
            "X-CardSnap-Timestamp": str(timestamp),
            "X-CardSnap-Signature": signature_header(secret, timestamp, body),
        }
        if error is None and not self._safe(endpoint.url):
            error = "destination not allowed"
        if error is None:
            try:
                status_code = self.container.webhook_sender.post(endpoint.url, body, headers, TIMEOUT_SECONDS)
            except Exception as exc:  # noqa: BLE001 - any transport error is a failed attempt
                error = f"{type(exc).__name__}: {exc}"[:500]
        delivery.last_status_code = status_code
        if status_code is not None and 200 <= status_code < 300:
            delivery.status = WebhookDeliveryStatus.SUCCEEDED
            delivery.next_attempt_at = None
            delivery.last_error = None
            endpoint.failure_count = 0
            endpoint.last_success_at = self.now()
        else:
            self._failed_attempt(delivery, endpoint, error or f"HTTP {status_code}")
        self.session.flush()

    def _failed_attempt(self, delivery: WebhookDelivery, endpoint: WebhookEndpoint, error: str) -> None:
        delivery.last_error = error[:500]
        endpoint.failure_count += 1
        endpoint.last_failure_at = self.now()
        if endpoint.failure_count >= AUTO_DISABLE_AFTER:
            endpoint.active = False
            logger.warning("webhook endpoint %s auto-disabled after %s failures", endpoint.id, endpoint.failure_count)
        retry_index = delivery.attempts - 1
        if retry_index < len(BACKOFF) and endpoint.active:
            delay = BACKOFF[retry_index]
            delivery.next_attempt_at = self.now() + delay
            self.enqueue_webhook(delivery.id, delay)
        else:
            delivery.status = WebhookDeliveryStatus.FAILED
            delivery.next_attempt_at = None

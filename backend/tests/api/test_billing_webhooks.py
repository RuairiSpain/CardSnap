"""Billing, Stripe webhook, usage, exports and outbound webhooks (API.md §10)."""

from __future__ import annotations

import hashlib
import hmac
import json
from datetime import timedelta

import sqlalchemy as sa

from app.db.models import OutboxMessage
from app.services.ports import StripeSubscriptionInfo
from tests.api.test_scans import setup_card_course
from tests.conftest import STAFF, Api, truth_card


def _stripe_event(api: Api, event_type: str, obj: dict) -> int:  # type: ignore[type-arg]
    payload = json.dumps({"id": f"evt_{event_type}_{obj.get('id', '')}", "type": event_type, "data": {"object": obj}}).encode()
    res = api.client.post("/api/v1/billing/webhook", content=payload, headers={"Stripe-Signature": api.container.billing.sign(payload)})  # type: ignore[attr-defined]
    return res.status_code


def test_billing_view_checkout_portal(api: Api) -> None:
    api.create_club()
    api.add_member(STAFF, "staff")
    view = api.client.get("/api/v1/billing", headers=api.h(STAFF)).json()
    assert view["plan_code"] == "trial" and view["can_manage"] is False and view["trial_ends_at"] is not None
    assert api.client.post("/api/v1/billing/checkout-session", json={"plan_code": "pro", "interval": "month", "currency": "EUR"}, headers=api.h(STAFF)).status_code == 403
    checkout = api.client.post("/api/v1/billing/checkout-session", json={"plan_code": "pro", "interval": "year", "currency": "GBP"}, headers=api.h())
    assert checkout.status_code == 200 and "cardsnap_pro_year_gbp" in checkout.json()["url"]
    assert api.client.post("/api/v1/billing/portal-session", headers=api.h()).json()["error"]["code"] == "no_customer"
    bad = api.client.post("/api/v1/billing/checkout-session", json={"plan_code": "trial", "interval": "month", "currency": "EUR"}, headers=api.h())
    assert bad.status_code == 422
    api.upgrade("pro")
    view = api.client.get("/api/v1/billing", headers=api.h()).json()
    assert view["plan_code"] == "pro" and view["currency"] == "EUR" and view["subscription_status"] == "active" and view["can_manage"]
    assert view["usage"]["included_cards"] == 2000 and view["usage"]["overage_unit_amount"] == 5
    again = api.client.post("/api/v1/billing/checkout-session", json={"plan_code": "club", "interval": "month", "currency": "EUR"}, headers=api.h())
    assert again.json()["error"]["code"] == "subscription_exists"
    portal = api.client.post("/api/v1/billing/portal-session", headers=api.h()).json()
    assert portal["url"].startswith("https://app.test/fake-portal")


def test_stripe_webhook_events(api: Api) -> None:
    api.create_club()
    api.upgrade("starter")
    billing = api.container.billing
    sub_id = next(iter(billing.subscriptions))  # type: ignore[attr-defined]
    old = billing.subscriptions[sub_id]  # type: ignore[attr-defined]
    billing.subscriptions[sub_id] = StripeSubscriptionInfo(  # type: ignore[attr-defined]
        old.id, old.customer_id, "past_due", "cardsnap_club_year_eur", 1, 2, True, None
    )
    assert _stripe_event(api, "invoice.payment_failed", {"id": "in_1", "subscription": sub_id}) == 200
    view = api.client.get("/api/v1/billing", headers=api.h()).json()
    assert view["plan_code"] == "club" and view["interval"] == "year" and view["subscription_status"] == "past_due"
    assert view["cancel_at_period_end"] is True
    billing.subscriptions[sub_id] = StripeSubscriptionInfo(old.id, old.customer_id, "canceled", None, None, None, False, None)  # type: ignore[attr-defined]
    assert _stripe_event(api, "customer.subscription.deleted", {"id": sub_id}) == 200
    assert _stripe_event(api, "customer.subscription.deleted", {"id": sub_id}) == 200  # idempotent
    assert api.client.get("/api/v1/billing", headers=api.h()).json()["subscription_status"] == "canceled"
    assert api.client.post("/api/v1/uploads", json={"purpose": "scan", "content_type": "image/jpeg", "size_bytes": 5}, headers=api.h()).json()["error"]["code"] == "subscription_inactive"
    assert _stripe_event(api, "customer.created", {"id": "cus_x"}) == 200
    billing.subscriptions["sub_orphan"] = StripeSubscriptionInfo("sub_orphan", "cus_orphan", "active", None, None, None, False, None)  # type: ignore[attr-defined]
    assert _stripe_event(api, "customer.subscription.updated", {"id": "sub_orphan"}) == 200
    bad = api.client.post("/api/v1/billing/webhook", content=b"{}", headers={"Stripe-Signature": "nope"})
    assert bad.status_code == 400 and bad.json()["error"]["code"] == "stripe_signature_invalid"
    assert _stripe_event(api, "checkout.session.completed", {"client_reference_id": "not-a-uuid"}) == 200


def test_usage_history_and_rounds_export(api: Api) -> None:
    course_id, tee_id, _john, _ana = setup_card_course(api)
    scan_id = api.scan(truth=truth_card([("John Smith", ["4"] * 9, "36")]), course_id=course_id, tee_id=tee_id).json()["id"]
    api.client.post(f"/api/v1/scans/{scan_id}/approve", json={}, headers=api.h())
    history = api.client.get("/api/v1/usage/history", headers=api.h()).json()["items"]
    assert history == [{"period": "trial", "used_cards": 1, "included_cards": 10, "overage_cards": 0, "overage_invoiced": False}]
    csv = api.client.get("/api/v1/exports/rounds.csv", params={"from": "2026-01-01", "to": "2026-12-31"}, headers=api.h())
    lines = csv.content.decode("utf-8-sig").split("\r\n")
    assert lines[0].startswith("round_id,played_on,golfer_display_name") and lines[0].endswith(",h17,h18")
    assert ",John Smith,1043,Championship,White,9,ok," in lines[1]


def test_outbound_webhooks(api: Api, sender, clock) -> None:  # type: ignore[no-untyped-def]
    course_id, tee_id, _john, _ana = setup_card_course(api)
    trial = api.client.get("/api/v1/webhooks", headers=api.h())
    assert trial.status_code == 402 and trial.json()["error"]["code"] == "plan_feature_unavailable"
    api.upgrade("pro")
    insecure = api.client.post("/api/v1/webhooks", json={"url": "http://example.com/hook", "events": ["scan.approved"]}, headers=api.h())
    assert insecure.json()["error"]["code"] == "webhook_url_invalid"
    created = api.client.post("/api/v1/webhooks", json={"url": "https://example.com/hook", "events": ["scan.approved", "ping"]}, headers=api.h()).json()
    endpoint, secret = created["endpoint"], created["secret"]
    assert secret.startswith("whsec_") and endpoint["active"] is True
    test = api.client.post(f"/api/v1/webhooks/{endpoint['id']}/test", headers=api.h())
    assert test.status_code == 202
    _url, body, headers = sender.calls[-1]
    timestamp, v1 = (part.split("=", 1)[1] for part in headers["X-CardSnap-Signature"].split(","))
    assert v1 == hmac.new(secret.encode(), f"{timestamp}.".encode() + body, hashlib.sha256).hexdigest()
    assert headers["X-CardSnap-Event"] == "ping" and json.loads(body)["type"] == "ping"
    scan_id = api.scan(truth=truth_card([("John Smith", ["4"] * 9, "36")]), course_id=course_id, tee_id=tee_id).json()["id"]
    api.client.post(f"/api/v1/scans/{scan_id}/approve", json={}, headers=api.h())
    approved = json.loads(sender.calls[-1][1])
    assert approved["type"] == "scan.approved" and approved["data"]["scan_id"] == scan_id and len(approved["data"]["rounds"]) == 1
    deliveries = api.client.get(f"/api/v1/webhooks/{endpoint['id']}/deliveries", headers=api.h()).json()["items"]
    assert {d["status"] for d in deliveries} == {"succeeded"} and len(deliveries) == 2
    sender.status = 500
    clock.set(clock.now() + timedelta(minutes=1))
    api.client.post(f"/api/v1/webhooks/{endpoint['id']}/test", headers=api.h())
    failed = api.client.get(f"/api/v1/webhooks/{endpoint['id']}/deliveries", headers=api.h()).json()["items"][0]
    assert failed["status"] == "pending" and failed["attempts"] == 1 and failed["last_status_code"] == 500 and failed["next_attempt_at"]
    with api.container.session() as session:
        retry = session.scalars(sa.select(OutboxMessage).where(OutboxMessage.dispatched_at.is_(None))).one()
        assert retry.kind == "webhook" and retry.payload["delivery_id"] == failed["id"]
        assert retry.available_at > clock.now()
    listed = api.client.get("/api/v1/webhooks", headers=api.h()).json()["items"][0]
    assert listed["failure_count"] == 1 and "secret" not in listed
    rotated = api.client.post(f"/api/v1/webhooks/{endpoint['id']}/rotate-secret", headers=api.h()).json()
    assert rotated["secret"] != secret
    patched = api.client.patch(
        f"/api/v1/webhooks/{endpoint['id']}", json={"active": False, "events": ["scan.rejected"], "url": "https://example.org/x"}, headers=api.h()
    ).json()
    assert patched["active"] is False and patched["events"] == ["scan.rejected"] and patched["url"] == "https://example.org/x"
    reactivated = api.client.patch(f"/api/v1/webhooks/{endpoint['id']}", json={"active": True}, headers=api.h()).json()
    assert reactivated["failure_count"] == 0
    assert api.client.delete(f"/api/v1/webhooks/{endpoint['id']}", headers=api.h()).status_code == 204
    assert api.client.get(f"/api/v1/webhooks/{endpoint['id']}/deliveries", headers=api.h()).status_code == 404

"""Adapter tests that need only the stdlib (+ PyJWT/cryptography); also runnable via tools/run_domain_tests.py --extra."""

from __future__ import annotations

import json
import shutil
import time
from datetime import timedelta
from pathlib import Path
from typing import Any

import jwt
from cryptography.hazmat.primitives.asymmetric import rsa

from app.adapters.auth_dev import DevAuthenticator
from app.adapters.auth_entra import EntraAuthenticator
from app.adapters.billing_fake import FakeBilling
from app.adapters.blob_local import LocalBlobStore
from app.adapters.blob_memory import MemoryBlobStore
from app.adapters.email_console import ConsoleEmailSender
from app.adapters.ocr_fake import FakeOcrEngine
from app.adapters.queue_inline import InlineJobQueue
from app.adapters.sidecars import layout_from_dict, ocr_from_dict, vision_from_dict
from app.adapters.vision_fake import FakeVisionReader
from app.core.errors import AppError
from app.core.jwks import JwksCache, JwksError
from app.services.ports import BillingSignatureError, BlobNotFoundError, ScanJob, StripeSubscriptionInfo, WebhookJob
from tests.domain._helpers import raises

SCRATCH = Path(__file__).resolve().parent / ".scratch"


def test_dev_authenticator() -> None:
    auth = DevAuthenticator()
    ident = auth.authenticate({"X-Dev-User": " Ana@Club.ES ", "x-dev-platform-admin": "TRUE"})
    assert ident.subject == "dev:ana@club.es" and ident.name == "ana" and ident.platform_admin
    assert not auth.authenticate({"x-dev-user": "b@c.d"}).platform_admin
    err = raises(AppError, auth.authenticate, {"X-Dev-User": "nobody"})
    assert getattr(err, "code", "") == "unauthenticated"
    raises(AppError, auth.authenticate, {})


class _Key:
    def __init__(self, key: Any) -> None:
        self.key = key


class _Jwks:
    def __init__(self, public_key: Any) -> None:
        self.public_key = public_key

    def get(self, kid: str) -> _Key:
        if kid != "k1":
            raise JwksError("unknown kid")
        return _Key(self.public_key)


def _entra() -> tuple[EntraAuthenticator, Any]:
    private = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    auth = EntraAuthenticator("https://issuer.test/v2.0", "api-aud", "https://jwks.test", "access_as_user", jwk_client=_Jwks(private.public_key()))
    return auth, private


def _token(private: Any, kid: str = "k1", **claims: Any) -> str:
    now = int(time.time())
    base = {"iss": "https://issuer.test/v2.0", "aud": "api-aud", "exp": now + 600, "nbf": now - 10, "iat": now - 10,
            "sub": "sub-1", "oid": "oid-1",
            "scp": "access_as_user other", "email": "Ana@Club.ES", "name": "Ana López"}
    base.update(claims)
    return jwt.encode({k: v for k, v in base.items() if v is not None}, private, algorithm="RS256", headers={"kid": kid})


def test_entra_authenticator() -> None:
    auth, private = _entra()
    ident = auth.authenticate({"Authorization": f"Bearer {_token(private)}"})
    assert (ident.subject, ident.email, ident.name) == ("oid-1", "ana@club.es", "Ana López")
    alt = auth.authenticate({"authorization": f"bearer {_token(private, email=None, emails=['x@y.z'], name=None)}"})
    assert alt.email == "x@y.z" and alt.name == "x"
    upn = auth.authenticate({"Authorization": f"Bearer {_token(private, email=None, preferred_username='u@p.n')}"})
    assert upn.email == "u@p.n"
    cases = {
        "token_expired": _token(private, exp=int(time.time()) - 3600),
        "token_invalid": _token(private, aud="other"),
    }
    for code, token in cases.items():
        assert getattr(raises(AppError, auth.authenticate, {"Authorization": f"Bearer {token}"}), "code", "") == code
    for claims in ({"scp": "read"}, {"oid": None}, {"email": None}):
        err = raises(AppError, auth.authenticate, {"Authorization": f"Bearer {_token(private, **claims)}"})
        assert getattr(err, "code", "") == "token_invalid"
    unknown_kid = raises(AppError, auth.authenticate, {"Authorization": f"Bearer {_token(private, kid='zz')}"})
    assert getattr(unknown_kid, "code", "") == "token_invalid"
    for headers in ({}, {"Authorization": "Basic abc"}, {"Authorization": "Bearer "}):
        assert getattr(raises(AppError, auth.authenticate, headers), "code", "") == "unauthenticated"
    default_client = EntraAuthenticator("i", "a", "https://jwks.invalid/keys", "")
    assert isinstance(default_client._jwks, JwksCache)


def test_memory_blob_store() -> None:
    store = MemoryBlobStore()
    assert store.exists("a/b") == (False, 0)
    store.put_bytes("a/b", b"xyz", "image/png")
    assert store.exists("a/b") == (True, 3) and store.get_bytes("a/b") == b"xyz" and store.get_content_type("a/b") == "image/png"
    assert "ttl=900" in store.create_upload_url("a/b", "image/png", timedelta(minutes=15))
    assert store.create_read_url("a/b", timedelta(minutes=1)).startswith("memory://read/")
    store.delete("a/b")
    store.delete("a/b")
    raises(BlobNotFoundError, store.get_bytes, "a/b")
    raises(BlobNotFoundError, store.get_content_type, "a/b")


def test_local_blob_store() -> None:
    shutil.rmtree(SCRATCH, ignore_errors=True)
    now = [1_000_000.0]
    store = LocalBlobStore(str(SCRATCH), "key", "http://api.test/", clock=lambda: now[0])
    try:
        url = store.create_upload_url("scans/c/x.jpg", "image/jpeg", timedelta(minutes=15))
        assert url.startswith("http://api.test/api/v1/_local-blob/scans/c/x.jpg?sig=")
        query = dict(part.split("=") for part in url.split("?", 1)[1].split("&"))
        assert store.verify("scans/c/x.jpg", "w", query["sig"], int(query["exp"]))
        assert not store.verify("scans/c/x.jpg", "r", query["sig"], int(query["exp"]))
        now[0] += 3600
        assert not store.verify("scans/c/x.jpg", "w", query["sig"], int(query["exp"]))
        assert store.exists("scans/c/x.jpg") == (False, 0)
        assert store.get_content_type("scans/c/x.jpg") == "application/octet-stream"
        store.put_bytes("scans/c/x.jpg", b"data", "image/jpeg")
        assert store.exists("scans/c/x.jpg") == (True, 4) and store.get_bytes("scans/c/x.jpg") == b"data"
        assert store.get_content_type("scans/c/x.jpg") == "image/jpeg"
        assert "sig=" in store.create_read_url("scans/c/x.jpg", timedelta(minutes=1))
        store.delete("scans/c/x.jpg")
        raises(BlobNotFoundError, store.get_bytes, "scans/c/x.jpg")
        raises(ValueError, store.get_bytes, "../escape")
        assert LocalBlobStore(str(SCRATCH), "k", "http://x")._now() > 0
    finally:
        shutil.rmtree(SCRATCH, ignore_errors=True)


def test_inline_queue() -> None:
    queue = InlineJobQueue()
    seen: list[str] = []
    queue.enqueue_scan(ScanJob("s1", "c", "registered", "t"))
    queue.enqueue_webhook(WebhookJob("d1", "c"))
    queue.enqueue_webhook(WebhookJob("d2", "c"), timedelta(minutes=1))
    queue.enqueue_webhook(WebhookJob("d3", "c"), timedelta(0))
    queue.flush()  # no handlers: jobs are dropped
    assert queue.delayed_webhooks[0][0].delivery_id == "d2"

    def on_scan(job: ScanJob) -> None:
        seen.append(job.scan_id)
        queue.enqueue_webhook(WebhookJob("from-scan", "c"))

    queue.scan_handler = on_scan
    queue.webhook_handler = lambda job: seen.append(job.delivery_id)
    queue.enqueue_scan(ScanJob("s2", "c", "registered", "t"))
    queue.flush()
    assert seen == ["s2", "from-scan"]
    assert ScanJob("s", "c", "r", "t").to_dict()["reason"] == "r" and WebhookJob("d", "c").to_dict() == {"delivery_id": "d", "club_id": "c"}


def test_sidecars_and_fakes() -> None:
    store = MemoryBlobStore()
    truth = {
        "date": "01/05/26",
        "competition_name": "Medal",
        "marker_signature_present": None,
        "players": [{"position": 1, "name": None, "handicap": 12, "holes": [{"hole": 1, "score": 5, "points": None}],
                     "out": None, "in": "40", "total": None, "points_out": None, "points_in": None, "points_total": None,
                     "signature_present": False}],
    }
    result = vision_from_dict(truth, model="m", logprobs={"x": -0.1})
    player = result.players[0]
    assert player.name == "" and player.handicap == "12" and player.in_ == "40" and player.holes[0].score == "5"
    assert player.signature_present is False and result.marker_signature_present is None and result.date == "01/05/26"
    raises(KeyError, vision_from_dict, {})
    ocr = ocr_from_dict({"words": [{"text": "5", "polygon": [[0, 0], [1, 0], [1, 1], [0, 1]]}]})
    assert ocr.words[0].confidence == 1.0 and ocr.words[0].polygon[2] == (1.0, 1.0)
    layout = layout_from_dict({"tables": [{"row_count": 1, "column_count": 1, "cells": [{"row": 0, "col": 0, "box": {"x": 0, "y": 0, "w": 1, "h": 1}}]}]})
    assert layout.tables[0].cells[0].text == ""
    engine = FakeOcrEngine(store)
    assert engine.read(b"img").words == () and engine.read(b"img", "p").words == () and engine.layout(b"img").tables == ()
    store.put_bytes("p.ocr.json", json.dumps({"words": [{"text": "4", "polygon": [[0, 0], [1, 1]], "confidence": 0.5}]}).encode(), "application/json")
    store.put_bytes("p.layout.json", json.dumps({"tables": []}).encode(), "application/json")
    assert engine.read(b"img", "p").words[0].text == "4" and engine.layout(b"img", "p").tables == ()
    vision = FakeVisionReader(store, names=["A B"])
    generated = vision.read_card(b"img", "", None)
    assert generated is not None and len(generated.players) == 2 and len(generated.players[0].holes) == 18
    assert vision.read_card(b"img", "", 3, "missing") is not None
    store.put_bytes("p.truth.json", json.dumps(truth).encode(), "application/json")
    scripted = vision.read_card(b"img", "", None, "p")
    assert scripted is not None and scripted.competition_name == "Medal"


def test_fake_billing() -> None:
    billing = FakeBilling("http://app/")
    url = billing.create_checkout_session(club_id="c", customer_id=None, email="e", lookup_key="k", currency="EUR",
                                          success_url="s", cancel_url="x")
    assert url == "http://app/fake-checkout?club=c&price=k" and billing.checkouts[0]["lookup_key"] == "k"
    assert billing.create_portal_session(customer_id="cus", return_url="r").endswith("customer=cus")
    payload = json.dumps({"id": "evt", "type": "t", "data": {"object": {"a": 1}}}).encode()
    event = billing.parse_webhook(payload, billing.sign(payload))
    assert (event.id, event.type, dict(event.data)) == ("evt", "t", {"a": 1})
    raises(BillingSignatureError, billing.parse_webhook, payload, "bad")
    info = StripeSubscriptionInfo("sub", "cus", "active", None, None, None, False, None)
    billing.subscriptions["sub"] = info
    assert billing.get_subscription("sub") is info
    first = billing.invoice_overage(customer_id="cus", lookup_key="o", quantity=3, period="2026-05", idempotency_key="k1")
    again = billing.invoice_overage(customer_id="cus", lookup_key="o", quantity=3, period="2026-05", idempotency_key="k1")
    other = billing.invoice_overage(customer_id="cus", lookup_key="o", quantity=1, period="2026-06", idempotency_key="k2")
    assert first == again == "in_fake_1" and other == "in_fake_2"


def test_console_email() -> None:
    sender = ConsoleEmailSender()
    sender.send("a@b.c", "subject", "<p>x</p>", "x")
    assert sender.sent == [("a@b.c", "subject", "<p>x</p>", "x")]

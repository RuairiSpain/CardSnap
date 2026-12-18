"""Stripe, Azure OpenAI and the HTTP webhook sender with mocked clients."""

from __future__ import annotations

import json
from types import SimpleNamespace
from unittest.mock import MagicMock

import httpx
import openai
import pytest
import stripe

from app.adapters.billing_stripe import StripeBilling, _get
from app.adapters.http_webhook_sender import HttpWebhookSender, UnsafeDestinationError
from app.adapters.vision_azure_openai import SCHEMA, AzureOpenAIVisionReader
from app.services.ports import BillingNotConfiguredError, BillingSignatureError, VisionUnavailableError
from tests.stubs import public_resolver


def _stripe() -> tuple[StripeBilling, MagicMock]:
    client = MagicMock()
    client.prices.list.return_value = {"data": [{"id": "price_1"}]}
    client.checkout.sessions.create.return_value = {"url": "https://checkout"}
    client.billing_portal.sessions.create.return_value = {"url": "https://portal"}
    client.invoices.create.return_value = {"id": "in_1"}
    client.invoices.finalize_invoice.return_value = {"id": "in_1"}
    return StripeBilling("sk_test", "whsec", True, client=client), client


def test_stripe_checkout_portal_invoice() -> None:
    billing, client = _stripe()
    url = billing.create_checkout_session(
        club_id="c", customer_id=None, email="e@x", lookup_key="k", currency="EUR", success_url="s", cancel_url="x"
    )
    params = client.checkout.sessions.create.call_args.kwargs["params"]
    assert url == "https://checkout" and params["customer_email"] == "e@x" and params["automatic_tax"] == {"enabled": True}
    billing.create_checkout_session(club_id="c", customer_id="cus", email="e", lookup_key="k", currency="EUR", success_url="s", cancel_url="x")
    params = client.checkout.sessions.create.call_args.kwargs["params"]
    assert params["customer"] == "cus" and params["customer_update"] == {"address": "auto"}
    assert billing.create_portal_session(customer_id="cus", return_url="r") == "https://portal"
    invoice = billing.invoice_overage(customer_id="cus", lookup_key="o", quantity=3, period="2026-05", idempotency_key="overage-c-2026-05")
    assert invoice == "in_1" and client.invoices.create.call_args.kwargs["options"] == {"idempotency_key": "overage-c-2026-05"}
    client.prices.list.return_value = {"data": []}
    with pytest.raises(BillingNotConfiguredError):
        billing._price_id("missing")


def test_stripe_not_configured_and_client_creation(monkeypatch: pytest.MonkeyPatch) -> None:
    with pytest.raises(BillingNotConfiguredError):
        StripeBilling("", "", True).client  # noqa: B018
    created = MagicMock()
    monkeypatch.setattr(stripe, "StripeClient", created)
    assert StripeBilling("sk", "", True).client is created.return_value
    with pytest.raises(BillingNotConfiguredError):
        StripeBilling("sk", "", True).parse_webhook(b"{}", "sig")


def test_stripe_webhook_parsing(monkeypatch: pytest.MonkeyPatch) -> None:
    billing, _ = _stripe()

    class Obj(dict):  # type: ignore[type-arg]
        def to_dict(self) -> dict:  # type: ignore[type-arg]
            return dict(self)

    monkeypatch.setattr(stripe.Webhook, "construct_event", lambda p, s, k, tolerance: {"id": "evt", "type": "t", "data": {"object": Obj(a=1)}})
    assert billing.parse_webhook(b"{}", "sig").data == {"a": 1}
    monkeypatch.setattr(stripe.Webhook, "construct_event", lambda p, s, k, tolerance: {"id": "evt", "type": "t", "data": {"object": {"b": 2}}})
    assert billing.parse_webhook(b"{}", "sig").data == {"b": 2}

    def bad(p: bytes, s: str, k: str, tolerance: int) -> None:
        assert tolerance == 300  # replay window (ADR-0025)
        raise stripe.SignatureVerificationError("bad", s)

    monkeypatch.setattr(stripe.Webhook, "construct_event", bad)
    with pytest.raises(BillingSignatureError):
        billing.parse_webhook(b"{}", "sig")


def test_stripe_subscription_mapping() -> None:
    billing, client = _stripe()
    client.subscriptions.retrieve.return_value = {
        "id": "sub", "customer": "cus", "status": "active", "cancel_at_period_end": True, "metadata": {"club_id": "c"},
        "items": {"data": [{"price": {"lookup_key": "cardsnap_pro_month_eur"}, "current_period_start": 1, "current_period_end": 2}]},
    }
    info = billing.get_subscription("sub")
    assert (info.lookup_key, info.current_period_start, info.current_period_end, info.club_id) == ("cardsnap_pro_month_eur", 1, 2, "c")
    client.subscriptions.retrieve.return_value = {"id": "sub", "customer": "cus", "status": "canceled", "items": {"data": []}}
    info = billing.get_subscription("sub")
    assert info.lookup_key is None and info.club_id is None and info.cancel_at_period_end is False
    assert _get(None, "x", 5) == 5


def _response(content: str | None, logprobs: object = None) -> SimpleNamespace:
    return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=content), logprobs=logprobs)])


VALID = json.dumps({"date": None, "competition_name": None, "marker_signature_present": True, "players": [
    {"position": 1, "name": "Ann", "handicap": None, "holes": [{"hole": 1, "score": "4", "points": None}], "out": None, "in": None,
     "total": None, "points_out": None, "points_in": None, "points_total": None, "signature_present": None}]})


def test_vision_reader() -> None:
    client = MagicMock()
    reader = AzureOpenAIVisionReader(client, "vision", logprobs=True)
    tokens = SimpleNamespace(content=[SimpleNamespace(logprob=-0.1), SimpleNamespace(logprob=-0.2)])
    client.chat.completions.create.return_value = _response(VALID, tokens)
    result = reader.read_card(b"img", "Grid 1", 2)
    kwargs = client.chat.completions.create.call_args.kwargs
    assert result is not None and result.players[0].name == "Ann" and kwargs["logprobs"] is True and kwargs["temperature"] == 0
    assert kwargs["response_format"]["json_schema"]["schema"] is SCHEMA
    assert kwargs["messages"][1]["content"][1]["image_url"]["detail"] == "high"
    assert round(result.logprobs["__card__"], 3) == -0.3
    client.chat.completions.create.return_value = _response("not json")
    assert AzureOpenAIVisionReader(client, "vision").read_card(b"img", "", None) is None
    assert client.chat.completions.create.call_count == 3
    client.chat.completions.create.return_value = _response(VALID, None)
    assert AzureOpenAIVisionReader(client, "vision").read_card(b"img", "", None).logprobs == {}  # type: ignore[union-attr]
    client.chat.completions.create.side_effect = openai.APIConnectionError(request=httpx.Request("POST", "https://x"))
    with pytest.raises(VisionUnavailableError):
        reader.read_card(b"img", "", None)


def test_vision_from_settings(monkeypatch: pytest.MonkeyPatch) -> None:
    azure_cls = MagicMock()
    monkeypatch.setattr(openai, "AzureOpenAI", azure_cls)
    AzureOpenAIVisionReader.from_settings("https://oai", "vision", "2024-10-21", "key", False)
    assert azure_cls.call_args.kwargs["api_key"] == "key"
    monkeypatch.setattr("azure.identity.DefaultAzureCredential", MagicMock())
    monkeypatch.setattr("azure.identity.get_bearer_token_provider", MagicMock(return_value="provider"))
    AzureOpenAIVisionReader.from_settings("https://oai", "vision", "2024-10-21", "", False)
    assert azure_cls.call_args.kwargs["azure_ad_token_provider"] == "provider"


def test_http_webhook_sender(monkeypatch: pytest.MonkeyPatch) -> None:
    seen: list[httpx.Request] = []
    bodies = {"/hook": b"", "/big": b"x" * 200_000, "/slow": b"y" * 10}

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(
            204 if request.url.path == "/hook" else 500, stream=httpx.ByteStream(bodies[request.url.path])
        )

    client = httpx.Client(transport=httpx.MockTransport(handler))
    sender = HttpWebhookSender(client, resolver=public_resolver)
    assert sender.post("https://hooks.example.com/hook", b"{}", {"X-A": "1"}, 10.0) == 204
    first = seen[0]
    # Connects to the vetted IP, keeps Host/SNI = the original hostname (no second DNS lookup).
    assert str(first.url) == "https://93.184.216.34/hook" and first.headers["host"] == "hooks.example.com"
    assert first.extensions["sni_hostname"] == "hooks.example.com"
    assert first.headers["x-a"] == "1" and first.content == b"{}"
    assert sender.post("https://hooks.example.com:8443/big?a=1", b"{}", {}, 10.0) == 500
    assert str(seen[1].url) == "https://93.184.216.34:8443/big?a=1" and seen[1].headers["host"] == "hooks.example.com:8443"
    ticks = iter([0.0, 100.0])
    with monkeypatch.context() as slow_clock:
        slow_clock.setattr("app.adapters.http_webhook_sender.monotonic", lambda: next(ticks))
        assert sender.post("https://hooks.example.com/slow", b"{}", {}, 1.0) == 500

    def v6(host: str, port: int, **_: object) -> list[tuple[object, ...]]:
        return [(10, 1, 6, "", ("2606:4700:4700::1111", port, 0, 0))]

    HttpWebhookSender(client, resolver=v6).post("https://v6.example.com/hook", b"{}", {}, 10.0)
    assert seen[-1].url.host == "2606:4700:4700::1111"
    private = HttpWebhookSender(client, resolver=lambda host, port, **_: [(2, 1, 6, "", ("10.0.0.5", port))])
    with pytest.raises(UnsafeDestinationError):
        private.post("https://internal.example.com/hook", b"{}", {}, 10.0)
    with pytest.raises(UnsafeDestinationError):
        HttpWebhookSender(client).post("http://plain.example.com/hook", b"{}", {}, 10.0)
    assert isinstance(HttpWebhookSender().client, httpx.Client)

"""Worker failure handling, webhook retries, timers, config and infrastructure glue."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from typing import Any

import pytest
import sqlalchemy as sa

from app import timers, worker
from app.core.config import Settings
from app.core.container import Container, Lazy, build_container, get_container, set_container
from app.db.models import OutboxMessage, Scan, UploadIntent, UsageMonth, WebhookDelivery, WebhookEndpoint
from app.domain.enums import ScanStatus, WebhookDeliveryStatus
from app.services import outbox
from app.services.base import Actor
from app.services.ports import OcrUnavailableError, VisionUnavailableError, WebhookJob
from app.services.webhook_service import AUTO_DISABLE_AFTER, BACKOFF, WebhookService
from tests.api.test_scans import PARS, setup_card_course
from tests.conftest import NOW, Api, make_settings, truth_card


def _scan_row(container: Container, scan_id: str) -> Scan:
    with container.session() as session:
        scan = session.get(Scan, uuid.UUID(scan_id))
        assert scan is not None
        session.expunge(scan)
        return scan


def _register_without_processing(api: Api, **body: Any) -> str:
    queue = api.container.queue
    handler, queue.scan_handler = queue.scan_handler, None  # type: ignore[attr-defined]
    try:
        res = api.scan(**body)
    finally:
        queue.scan_handler = handler  # type: ignore[attr-defined]
    scan_id: str = res.json()["id"]
    return scan_id


def test_malformed_and_stale_messages(api: Api) -> None:
    worker.handle_scan_job({"scan_id": "x"}, 1, api.container)
    worker.handle_webhook_job({}, 1, api.container)
    api.create_club()
    worker.handle_scan_job({"scan_id": str(uuid.uuid4()), "club_id": api.club_id}, 1, api.container)
    worker.handle_webhook_job({"delivery_id": str(uuid.uuid4()), "club_id": api.club_id}, 1, api.container)


def test_transient_ocr_failure_retries_then_degrades(api: Api, monkeypatch: pytest.MonkeyPatch) -> None:
    course_id, tee_id, _, _ = setup_card_course(api)
    scan_id = _register_without_processing(api, truth=truth_card([("John Smith", PARS, "36")]), course_id=course_id, tee_id=tee_id)

    def unavailable(*_: object, **__: object) -> None:
        raise OcrUnavailableError("429")

    monkeypatch.setattr(api.container.ocr, "read", unavailable)
    message = {"scan_id": scan_id, "club_id": api.club_id}
    with pytest.raises(OcrUnavailableError):
        worker.handle_scan_job(message, 1, api.container)
    scan = _scan_row(api.container, scan_id)
    assert scan.status is ScanStatus.PROCESSING and scan.attempt_count == 1
    worker.handle_scan_job(message, 5, api.container)
    scan = _scan_row(api.container, scan_id)
    assert scan.status is ScanStatus.NEEDS_REVIEW and scan.ocr_model is None and scan.attempt_count == 2


def test_vision_failure_and_missing_image_mark_failed(api: Api, monkeypatch: pytest.MonkeyPatch) -> None:
    api.create_club()
    scan_id = _register_without_processing(api)

    def unavailable(*_: object, **__: object) -> None:
        raise VisionUnavailableError("down")

    monkeypatch.setattr(api.container.vision, "read_card", unavailable)
    message = {"scan_id": scan_id, "club_id": api.club_id}
    with pytest.raises(VisionUnavailableError):
        worker.handle_scan_job(message, 4, api.container)
    worker.handle_scan_job(message, 5, api.container)
    assert _scan_row(api.container, scan_id).status is ScanStatus.NEEDS_REVIEW
    missing = _register_without_processing(api)
    api.container.blobs.delete(_scan_row(api.container, missing).blob_path)
    worker.handle_scan_job({"scan_id": missing, "club_id": api.club_id}, 5, api.container)
    failed = _scan_row(api.container, missing)
    assert failed.status is ScanStatus.FAILED and failed.error_code == "image_missing"
    worker.handle_scan_job({"scan_id": missing, "club_id": api.club_id}, 5, api.container)  # acknowledged, no-op
    crash = _register_without_processing(api)
    monkeypatch.setattr(api.container.aligner, "phash", lambda image: (_ for _ in ()).throw(RuntimeError("bug")))
    worker.handle_scan_job({"scan_id": crash, "club_id": api.club_id}, 5, api.container)
    assert _scan_row(api.container, crash).error_code == "internal_error"


def test_webhook_retries_backoff_and_auto_disable(api: Api, sender: Any, clock: Any) -> None:
    api.create_club()
    api.upgrade("pro")
    created = api.client.post("/api/v1/webhooks", json={"url": "https://example.com/h", "events": ["ping"]}, headers=api.h()).json()
    endpoint_id = uuid.UUID(created["endpoint"]["id"])
    sender.error = TimeoutError("slow")
    api.client.post(f"/api/v1/webhooks/{endpoint_id}/test", headers=api.h())
    for attempt in range(2, 7):
        clock.set(clock.now() + BACKOFF[attempt - 2])
        assert timers.run_outbox_dispatch(container=api.container) == 1
        api.container.flush_jobs()
    with api.container.session() as session:
        delivery = session.scalars(sa.select(WebhookDelivery)).one()
        assert delivery.status is WebhookDeliveryStatus.FAILED and delivery.attempts == 6 and "TimeoutError" in (delivery.last_error or "")
        endpoint = session.get(WebhookEndpoint, endpoint_id)
        assert endpoint is not None and endpoint.failure_count == 6
        endpoint.failure_count = AUTO_DISABLE_AFTER - 1
        service = WebhookService(session, api.container, Actor.system(uuid.UUID(api.club_id)))
        retry = service._create_delivery(endpoint, delivery.event_type, {})
        service.deliver(retry.id)
        assert endpoint.active is False and retry.status is WebhookDeliveryStatus.FAILED
        another = service._create_delivery(endpoint, delivery.event_type, {})
        service.deliver(another.id)
        assert another.last_error == "endpoint inactive"
        service.resolver = lambda *a, **k: [(2, 1, 6, "", ("10.0.0.1", 443))]
        endpoint.active = True
        blocked = service._create_delivery(endpoint, delivery.event_type, {})
        service.deliver(blocked.id)
        assert blocked.last_error == "destination not allowed"


def test_monthly_overage_timer(api: Api, monkeypatch: pytest.MonkeyPatch) -> None:
    api.create_club()
    api.upgrade("pro")
    club_id = uuid.UUID(api.club_id)
    with api.container.session() as session:
        session.add(UsageMonth(club_id=club_id, period="2026-04", used_cards=2100, overage_cards=100))
        session.add(UsageMonth(club_id=club_id, period="2026-03", used_cards=2100, overage_cards=50))
    first = timers.run_monthly_overage(datetime(2026, 5, 1, 3, tzinfo=UTC), api.container)
    assert first == [api.club_id]
    assert timers.run_monthly_overage(datetime(2026, 5, 1, 3, tzinfo=UTC), api.container) == []
    invoices = api.container.billing.invoices  # type: ignore[attr-defined]
    assert invoices[0]["quantity"] == 100 and invoices[0]["idempotency_key"] == f"overage-{club_id}-2026-04"
    assert invoices[0]["lookup_key"] == "cardsnap_overage_eur"
    history = api.client.get("/api/v1/usage/history", headers=api.h()).json()["items"]
    assert any(h["period"] == "2026-04" and h["overage_invoiced"] for h in history)
    other = Api(api.client, api.container)
    other.create_club("rival@club.test", "Rival")
    with api.container.session() as session:
        session.add(UsageMonth(club_id=uuid.UUID(other.club_id), period="2026-03", used_cards=1, overage_cards=1))

    def boom(**_: object) -> str:
        raise RuntimeError("stripe down")

    assert timers.run_monthly_overage(datetime(2026, 4, 1, 3, tzinfo=UTC), api.container) == [api.club_id]  # rival skipped
    with api.container.session() as session:
        session.add(UsageMonth(club_id=club_id, period="2026-02", used_cards=2001, overage_cards=1))
    monkeypatch.setattr(api.container.billing, "invoice_overage", boom)
    assert timers.run_monthly_overage(datetime(2026, 3, 1, tzinfo=UTC), api.container) == []  # failure is logged


def test_retention_sweep(api: Api, clock: Any) -> None:
    api.create_club()
    api.client.patch("/api/v1/club", json={"settings": {"retention_days": 7}}, headers=api.h())
    scan_id = api.scan().json()["id"]
    stale = api.upload("scan")
    clock.set(NOW + timedelta(days=8))
    result = timers.run_retention_sweep(container=api.container)
    assert result.images_deleted == 1 and result.uploads_deleted == 1
    scan = _scan_row(api.container, scan_id)
    assert scan.image_deleted_at is not None and api.container.blobs.exists(scan.blob_path) == (False, 0)
    assert api.container.blobs.exists(stale["blob_path"]) == (False, 0)
    with api.container.session() as session:
        assert session.get(UploadIntent, uuid.UUID(stale["upload_id"])).consumed_at is not None  # type: ignore[union-attr]
    again = timers.run_retention_sweep(NOW + timedelta(days=9), api.container)
    assert (again.images_deleted, again.uploads_deleted) == (0, 0)
    detail = api.client.get(f"/api/v1/scans/{scan_id}", headers=api.h()).json()
    assert detail["image"] is None
    assert api.client.post(f"/api/v1/scans/{scan_id}/reprocess", headers=api.h()).json()["error"]["code"] in ("image_deleted", "scan_invalid_status")


def test_settings_validation() -> None:
    with pytest.raises(ValueError):
        Settings(_env_file=None, app_env="prod", auth_mode="dev")  # type: ignore[call-arg]
    with pytest.raises(ValueError):
        make_settings(confidence_weights='{"bogus": 1}')
    with pytest.raises(ValueError):
        make_settings(confidence_weights="[1, 2]")
    with pytest.raises(ValueError):
        make_settings(confidence_amber_threshold=0.9, confidence_green_threshold=0.8)
    settings = make_settings(confidence_weights='{"agreement": 0.5}', cors_allowed_origins="https://a, ,https://b", app_env="ci")
    assert settings.weights["agreement"] == 0.5 and settings.cors_origins == ["https://a", "https://b"]
    assert settings.thresholds.green == 0.85 and settings.is_production is False


def test_container_wiring(monkeypatch: pytest.MonkeyPatch, tmp_path: Any) -> None:
    local = build_container(make_settings(blob_backend="local", local_blob_dir=str(tmp_path), email_backend="console"))
    assert type(local.blobs).__name__ == "LocalBlobStore" and local.read_ttl == timedelta(minutes=10)
    azure_settings = make_settings(
        auth_mode="entra", ocr_backend="azure", vision_backend="azure_openai", billing_backend="stripe", email_backend="acs",
        queue_backend="azure", blob_backend="azure",
        storage_connection_string="DefaultEndpointsProtocol=https;AccountName=testaccount;AccountKey=dGVzdA==",
    )
    built = build_container(azure_settings)
    assert type(built.blobs).__name__ == "AzureBlobStore" and type(built.queue).__name__ == "AzureJobQueue"
    assert type(built.billing).__name__ == "StripeBilling" and isinstance(built.ocr, Lazy) and isinstance(built.vision, Lazy)
    built.flush_jobs()  # azure queue has no flush
    for lazy in (built.email, built.authenticator, built.webhook_sender, built.aligner):
        assert isinstance(lazy, Lazy)
    assert type(built.webhook_sender.client).__name__ == "Client"  # first use builds the HTTP sender
    set_container(None)
    monkeypatch.setattr("app.core.container.get_settings", lambda: make_settings())
    first = get_container()
    assert get_container() is first
    set_container(None)


def test_lazy_builds_once() -> None:
    built: list[int] = []
    lazy = Lazy(lambda: built.append(1) or SimpleNamespace(value=42))
    assert lazy.value == 42 and lazy.value == 42 and built == [1]


def test_outbox_rolls_back_with_transaction(api: Api) -> None:
    api.create_club()
    session = api.container.session_factory()
    outbox.add_webhook_job(session, WebhookJob("d", api.club_id), now=NOW)
    session.flush()
    session.rollback()
    assert session.scalars(sa.select(OutboxMessage)).all() == []
    session.close()


def test_outbox_survives_queue_failure_and_dispatches_later(
    api: Api, monkeypatch: pytest.MonkeyPatch, clock: Any
) -> None:
    api.create_club()
    queue = api.container.queue
    real_enqueue = queue.enqueue_scan  # type: ignore[attr-defined]
    monkeypatch.setattr(queue, "enqueue_scan", lambda _job: (_ for _ in ()).throw(RuntimeError("queue down")))

    registered = api.scan()
    assert registered.status_code == 201, registered.text
    with api.container.session() as session:
        pending = session.scalars(sa.select(OutboxMessage)).one()
        assert pending.kind == "scan" and pending.dispatched_at is None and pending.attempts == 1
        assert "queue down" in (pending.last_error or "")

    monkeypatch.setattr(queue, "enqueue_scan", real_enqueue)
    clock.set(clock.now() + timedelta(seconds=2))
    assert timers.run_outbox_dispatch(container=api.container) == 1
    with api.container.session() as session:
        sent = session.scalars(sa.select(OutboxMessage)).one()
        assert sent.dispatched_at == clock.now() and sent.attempts == 2 and sent.last_error is None


def test_function_app_triggers(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("app.core.container.get_settings", lambda: make_settings())
    set_container(None)
    import function_app

    calls: list[tuple[str, Any]] = []
    monkeypatch.setattr(function_app, "handle_scan_job", lambda msg, dequeue_count: calls.append(("scan", dequeue_count)))
    monkeypatch.setattr(function_app, "handle_webhook_job", lambda msg, dequeue_count: calls.append(("hook", dequeue_count)))
    monkeypatch.setattr(function_app, "run_monthly_overage", lambda: calls.append(("overage", None)))
    monkeypatch.setattr(function_app, "run_retention_sweep", lambda: calls.append(("retention", None)))
    monkeypatch.setattr(function_app, "run_outbox_dispatch", lambda: calls.append(("outbox", None)))
    functions = {f.get_function_name(): f.get_user_function() for f in function_app.app.get_functions()}
    message = SimpleNamespace(get_json=lambda: {"scan_id": "s"}, dequeue_count=3)
    functions["process_scan"](message)
    functions["deliver_webhook"](SimpleNamespace(get_json=lambda: {}, dequeue_count=None))
    functions["monthly_overage"](None)
    functions["retention_sweep"](None)
    functions["outbox_dispatch"](None)
    assert calls == [("scan", 3), ("hook", 1), ("overage", None), ("retention", None), ("outbox", None)]
    set_container(None)


def test_session_helpers() -> None:
    from app.db.session import _token_struct, session_scope

    assert _token_struct("ab")[:4] == (4).to_bytes(4, "little")
    container = build_container(make_settings())
    with pytest.raises(RuntimeError), session_scope(container.session_factory) as session:
        session.execute(sa.text("SELECT 1"))
        raise RuntimeError("rollback")
    container.engine.dispose()

"""Azure SDK adapters with mocked clients."""

from __future__ import annotations

import json
from datetime import timedelta
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from azure.core.exceptions import HttpResponseError, ResourceNotFoundError

from app.adapters import blob_azure, ocr_azure, queue_azure
from app.adapters.blob_azure import AzureBlobStore, split_path
from app.adapters.email_acs import AcsEmailSender
from app.adapters.ocr_azure import AzureOcrEngine
from app.adapters.queue_azure import AzureJobQueue
from app.services.ports import BlobNotFoundError, OcrUnavailableError, ScanJob, WebhookJob


def test_split_path() -> None:
    assert split_path("scans/c/2026/05/x.jpg") == ("scans", "c/2026/05/x.jpg")
    with pytest.raises(ValueError):
        split_path("scans")


def _service() -> MagicMock:
    service = MagicMock()
    service.account_name = "stacct"
    service.get_blob_client.return_value.url = "https://stacct.blob.core.windows.net/scans/c/x.jpg"
    return service


def test_blob_sas_user_delegation_and_account_key(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[dict] = []  # type: ignore[type-arg]
    monkeypatch.setattr(blob_azure, "generate_blob_sas", lambda **kw: calls.append(kw) or "sig=1")
    service = _service()
    store = AzureBlobStore(service)
    url = store.create_upload_url("scans/c/x.jpg", "image/jpeg", timedelta(minutes=15))
    assert url.endswith("?sig=1") and calls[0]["container_name"] == "scans" and "user_delegation_key" in calls[0]
    # Single blob, create only (no overwrite), https only, short expiry.
    assert calls[0]["blob_name"] == "c/x.jpg" and calls[0]["protocol"] == "https"
    permission = calls[0]["permission"]
    assert (permission.create, permission.write, permission.read, permission.delete) == (True, False, False, False)
    assert calls[0]["expiry"] - calls[0]["start"] == timedelta(minutes=20)
    store.create_read_url("scans/c/x.jpg", timedelta(minutes=15))
    assert service.get_user_delegation_key.call_count == 1  # cached
    store._delegation_expiry = store._delegation_expiry - timedelta(hours=1)  # type: ignore[operator]
    store.create_read_url("scans/c/x.jpg", timedelta(minutes=15))
    assert service.get_user_delegation_key.call_count == 2
    keyed = AzureBlobStore(_service(), account_key="key")
    keyed.create_read_url("scans/c/x.jpg", timedelta(minutes=1))
    assert calls[-1]["account_key"] == "key" and "protocol" not in calls[-1]


def test_blob_operations() -> None:
    service = _service()
    client = service.get_blob_client.return_value
    store = AzureBlobStore(service)
    client.download_blob.return_value.readall.return_value = b"abc"
    assert store.get_bytes("scans/a") == b"abc"
    client.download_blob.side_effect = ResourceNotFoundError("missing")
    with pytest.raises(BlobNotFoundError):
        store.get_bytes("scans/a")
    store.put_bytes("scans/a", b"x", "image/png")
    assert client.upload_blob.call_args.kwargs["overwrite"] is True
    client.get_blob_properties.return_value = SimpleNamespace(size=7)
    assert store.exists("scans/a") == (True, 7)
    client.get_blob_properties.side_effect = ResourceNotFoundError("missing")
    assert store.exists("scans/a") == (False, 0)
    store.delete("scans/a")
    client.delete_blob.side_effect = ResourceNotFoundError("missing")
    store.delete("scans/a")


def test_blob_from_settings(monkeypatch: pytest.MonkeyPatch) -> None:
    fake_service = _service()
    fake_service.credential = SimpleNamespace(account_key="k")
    cls = MagicMock()
    cls.from_connection_string.return_value = fake_service
    cls.return_value = _service()
    monkeypatch.setattr(blob_azure, "BlobServiceClient", cls)
    assert AzureBlobStore.from_settings("acct", "UseDevelopmentStorage=true")._account_key == "k"
    monkeypatch.setattr("azure.identity.DefaultAzureCredential", MagicMock())
    assert AzureBlobStore.from_settings("acct", "")._account_key is None
    assert cls.call_args.kwargs["account_url"] == "https://acct.blob.core.windows.net"


def test_queue(monkeypatch: pytest.MonkeyPatch) -> None:
    scans, hooks = MagicMock(), MagicMock()
    queue = AzureJobQueue(scans, hooks)
    queue.enqueue_scan(ScanJob("s", "c", "registered", "t"))
    assert json.loads(scans.send_message.call_args.args[0])["scan_id"] == "s"
    queue.enqueue_webhook(WebhookJob("d", "c"), timedelta(minutes=5))
    assert hooks.send_message.call_args.kwargs["visibility_timeout"] == 300
    queue.enqueue_webhook(WebhookJob("d", "c"))
    assert hooks.send_message.call_args.kwargs["visibility_timeout"] is None
    client_cls = MagicMock()
    monkeypatch.setattr(queue_azure, "QueueClient", client_cls)
    AzureJobQueue.from_settings("acct", "conn", "scan-jobs", "webhook-jobs")
    assert client_cls.from_connection_string.call_count == 2
    monkeypatch.setattr("azure.identity.DefaultAzureCredential", MagicMock())
    AzureJobQueue.from_settings("acct", "", "scan-jobs", "webhook-jobs")
    assert client_cls.call_args.args[0] == "https://acct.queue.core.windows.net"


def _word(content: str, polygon: list[float], confidence: float = 0.9) -> SimpleNamespace:
    return SimpleNamespace(content=content, polygon=polygon, confidence=confidence)


def test_ocr_read_and_layout() -> None:
    client = MagicMock()
    page = SimpleNamespace(width=200, height=100, words=[_word("5", [20, 10, 40, 10, 40, 30, 20, 30])])
    client.begin_analyze_document.return_value.result.return_value = SimpleNamespace(pages=[page], tables=None, api_version="2024-11-30")
    engine = AzureOcrEngine(client, "prebuilt-read", "prebuilt-layout")
    result = engine.read(b"img")
    assert result.model == "prebuilt-read@2024-11-30" and result.words[0].polygon[0] == (0.1, 0.1)
    cell = SimpleNamespace(row_index=0, column_index=1, content="1", bounding_regions=[SimpleNamespace(polygon=[0, 0, 100, 0, 100, 50, 0, 50])])
    no_region = SimpleNamespace(row_index=0, column_index=0, content=None, bounding_regions=None)
    short = SimpleNamespace(row_index=0, column_index=2, content="x", bounding_regions=[SimpleNamespace(polygon=[1, 2])])
    table = SimpleNamespace(row_count=1, column_count=3, cells=[cell, no_region, short])
    client.begin_analyze_document.return_value.result.return_value = SimpleNamespace(pages=[page], tables=[table], api_version=None)
    layout = engine.layout(b"img")
    assert len(layout.tables[0].cells) == 1 and layout.tables[0].cells[0].box.w == 0.5
    assert engine.read(b"img").model == "prebuilt-read"
    client.begin_analyze_document.return_value.result.return_value = SimpleNamespace(pages=None, tables=None)
    assert engine.layout(b"img").tables == () and engine.read(b"img").words == ()
    client.begin_analyze_document.side_effect = HttpResponseError("429")
    with pytest.raises(OcrUnavailableError):
        engine.read(b"img")


def test_ocr_from_settings(monkeypatch: pytest.MonkeyPatch) -> None:
    client_cls = MagicMock()
    monkeypatch.setattr("azure.ai.documentintelligence.DocumentIntelligenceClient", client_cls)
    monkeypatch.setattr("azure.identity.DefaultAzureCredential", MagicMock(return_value="mi"))
    AzureOcrEngine.from_settings("https://di", "", "r", "l")
    assert client_cls.call_args.kwargs["credential"] == "mi"
    AzureOcrEngine.from_settings("https://di", "secret", "r", "l")
    assert client_cls.call_args.kwargs["credential"].key == "secret"
    assert ocr_azure._normalize(None, 1, 1) == ()


def test_acs_email(monkeypatch: pytest.MonkeyPatch) -> None:
    client = MagicMock()
    AcsEmailSender(client, "noreply@x").send("a@b.c", "s", "<p>h</p>", "t")
    message = client.begin_send.call_args.args[0]
    assert message["senderAddress"] == "noreply@x" and message["recipients"]["to"][0]["address"] == "a@b.c"
    email_cls = MagicMock()
    monkeypatch.setattr("azure.communication.email.EmailClient", email_cls)
    monkeypatch.setattr("azure.identity.DefaultAzureCredential", MagicMock())
    assert AcsEmailSender.from_settings("https://acs", "s@x").sender == "s@x"

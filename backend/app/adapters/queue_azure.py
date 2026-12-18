"""Azure Storage Queues (base64 messages, as expected by the Functions queue trigger)."""

from __future__ import annotations

import json
from datetime import timedelta
from typing import Any

from azure.storage.queue import QueueClient, TextBase64EncodePolicy

from app.services.ports import ScanJob, WebhookJob


class AzureJobQueue:
    def __init__(self, scan_queue: Any, webhook_queue: Any) -> None:
        self.scan_queue = scan_queue
        self.webhook_queue = webhook_queue

    @classmethod
    def from_settings(cls, account_name: str, connection_string: str, scan_queue: str, webhook_queue: str) -> AzureJobQueue:
        policy = TextBase64EncodePolicy()
        if connection_string:
            return cls(
                QueueClient.from_connection_string(connection_string, scan_queue, message_encode_policy=policy),
                QueueClient.from_connection_string(connection_string, webhook_queue, message_encode_policy=policy),
            )
        from azure.identity import DefaultAzureCredential

        credential = DefaultAzureCredential()
        url = f"https://{account_name}.queue.core.windows.net"
        return cls(
            QueueClient(url, scan_queue, credential=credential, message_encode_policy=policy),
            QueueClient(url, webhook_queue, credential=credential, message_encode_policy=policy),
        )

    def enqueue_scan(self, job: ScanJob) -> None:
        self.scan_queue.send_message(json.dumps(job.to_dict()))

    def enqueue_webhook(self, job: WebhookJob, delay: timedelta | None = None) -> None:
        visibility = int(delay.total_seconds()) if delay is not None else None
        self.webhook_queue.send_message(json.dumps(job.to_dict()), visibility_timeout=visibility)

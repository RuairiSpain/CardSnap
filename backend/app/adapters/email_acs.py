"""Azure Communication Services Email, authenticated with the managed identity (ADR-0021)."""

from __future__ import annotations

from typing import Any


class AcsEmailSender:
    def __init__(self, client: Any, sender: str) -> None:
        self.client = client
        self.sender = sender

    @classmethod
    def from_settings(cls, endpoint: str, sender: str) -> AcsEmailSender:
        from azure.communication.email import EmailClient
        from azure.identity import DefaultAzureCredential

        return cls(EmailClient(endpoint, DefaultAzureCredential()), sender)

    def send(self, to: str, subject: str, html: str, text: str) -> None:
        message = {
            "senderAddress": self.sender,
            "recipients": {"to": [{"address": to}]},
            "content": {"subject": subject, "plainText": text, "html": html},
        }
        self.client.begin_send(message).result()

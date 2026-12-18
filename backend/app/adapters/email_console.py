"""EmailSender that logs messages (local development; refused in prod by core/runtime_guard.py)."""

from __future__ import annotations

import logging

logger = logging.getLogger("cardsnap.email")


class ConsoleEmailSender:
    def __init__(self) -> None:
        self.sent: list[tuple[str, str, str, str]] = []

    def send(self, to: str, subject: str, html: str, text: str) -> None:
        self.sent.append((to, subject, html, text))
        # The body carries secrets such as invite links, so it is only logged at DEBUG (LOG_LEVEL=DEBUG locally);
        # the invite link is also returned by POST /invites.
        logger.info("email to=%s subject=%s", to, subject)
        logger.debug("email body:\n%s", text)

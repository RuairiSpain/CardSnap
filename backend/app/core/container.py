"""Dependency-injection container: adapters selected by the *_BACKEND settings (ADR-0003)."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import timedelta
from typing import Any

from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.audit import install_append_only_guard
from app.core.clock import Clock, SystemClock
from app.core.config import Settings, get_settings
from app.core.rate_limit import RateLimiter
from app.core.runtime_guard import runtime_problems
from app.core.secret_box import SecretBox
from app.db.session import create_db_engine, create_session_factory, install_clock, session_scope
from app.services import outbox
from app.services.ports import (
    Authenticator,
    Billing,
    BlobStore,
    EmailSender,
    ImageAligner,
    JobQueue,
    OcrEngine,
    VisionReader,
    WebhookSender,
)


class Lazy:
    """Defers building a heavy adapter (OpenCV, OpenAI, Azure SDKs) until first use to keep cold starts fast."""

    def __init__(self, factory: Callable[[], Any]) -> None:
        self._factory = factory
        self._instance: Any = None

    def __getattr__(self, name: str) -> Any:
        if self._instance is None:
            self._instance = self._factory()
        return getattr(self._instance, name)


@dataclass
class Container:
    settings: Settings
    engine: Engine
    session_factory: sessionmaker[Session]
    clock: Clock
    blobs: BlobStore
    queue: JobQueue
    ocr: OcrEngine
    vision: VisionReader
    aligner: ImageAligner
    billing: Billing
    authenticator: Authenticator
    email: EmailSender
    webhook_sender: WebhookSender
    secret_box: SecretBox
    extras: dict[str, Any] = field(default_factory=dict)
    rate_limiter: RateLimiter = field(default_factory=RateLimiter)

    @contextmanager
    def session(self) -> Iterator[Session]:
        with session_scope(self.session_factory) as session:
            yield session

    def flush_jobs(self) -> None:
        flush = getattr(self.queue, "flush", None)
        if callable(flush):
            flush()

    @property
    def read_ttl(self) -> timedelta:
        return timedelta(minutes=self.settings.sas_read_ttl_minutes)

    @property
    def upload_ttl(self) -> timedelta:
        return timedelta(minutes=self.settings.sas_upload_ttl_minutes)


def _blobs(s: Settings) -> BlobStore:
    if s.blob_backend == "memory":
        from app.adapters.blob_memory import MemoryBlobStore

        return MemoryBlobStore()
    if s.blob_backend == "local":
        from app.adapters.blob_local import LocalBlobStore

        return LocalBlobStore(s.local_blob_dir, s.local_blob_signing_key.get_secret_value(), s.public_api_base_url)
    from app.adapters.blob_azure import AzureBlobStore

    return AzureBlobStore.from_settings(s.storage_account_name, s.storage_connection_string.get_secret_value())


def _queue(s: Settings) -> JobQueue:
    if s.queue_backend == "inline":
        from app.adapters.queue_inline import InlineJobQueue

        return InlineJobQueue()
    from app.adapters.queue_azure import AzureJobQueue

    return AzureJobQueue.from_settings(
        s.storage_account_name, s.storage_connection_string.get_secret_value(), s.scan_queue_name, s.webhook_queue_name
    )


def _ocr(s: Settings, blobs: BlobStore) -> OcrEngine:
    if s.ocr_backend == "fake":
        from app.adapters.ocr_fake import FakeOcrEngine

        return FakeOcrEngine(blobs)

    def build() -> OcrEngine:
        from app.adapters.ocr_azure import AzureOcrEngine

        return AzureOcrEngine.from_settings(
            s.docintel_endpoint, s.docintel_key.get_secret_value(), s.docintel_read_model, s.docintel_layout_model
        )

    return Lazy(build)  # type: ignore[return-value]


def _vision(s: Settings, blobs: BlobStore) -> VisionReader:
    if s.vision_backend == "fake":
        from app.adapters.vision_fake import FakeVisionReader

        return FakeVisionReader(blobs)

    def build() -> VisionReader:
        from app.adapters.vision_azure_openai import AzureOpenAIVisionReader

        return AzureOpenAIVisionReader.from_settings(
            s.azure_openai_endpoint,
            s.azure_openai_deployment,
            s.azure_openai_api_version,
            s.azure_openai_api_key.get_secret_value(),
            s.azure_openai_logprobs,
        )

    return Lazy(build)  # type: ignore[return-value]


def _aligner() -> ImageAligner:
    def build() -> ImageAligner:
        from app.adapters.aligner_opencv import OpenCvAligner

        return OpenCvAligner()

    return Lazy(build)  # type: ignore[return-value]


def _billing(s: Settings) -> Billing:
    if s.billing_backend == "fake":
        from app.adapters.billing_fake import FakeBilling

        return FakeBilling(s.app_base_url)
    from app.adapters.billing_stripe import StripeBilling

    return StripeBilling(
        s.stripe_secret_key.get_secret_value(), s.stripe_webhook_secret.get_secret_value(), s.stripe_tax_enabled
    )


def _authenticator(s: Settings) -> Authenticator:
    if s.auth_mode == "dev":
        from app.adapters.auth_dev import DevAuthenticator

        return DevAuthenticator()

    def build() -> Authenticator:
        from app.adapters.auth_entra import EntraAuthenticator

        return EntraAuthenticator(
            s.auth_issuer,
            s.auth_audiences,
            s.auth_jwks_url,
            s.auth_required_scope,
            platform_admin_role=s.auth_platform_admin_role,
            leeway=s.auth_leeway_seconds,
            jwks_timeout=s.auth_jwks_timeout_seconds,
        )

    return Lazy(build)  # type: ignore[return-value]


def _email(s: Settings) -> EmailSender:
    if s.email_backend == "console":
        from app.adapters.email_console import ConsoleEmailSender

        return ConsoleEmailSender()

    def build() -> EmailSender:
        from app.adapters.email_acs import AcsEmailSender

        return AcsEmailSender.from_settings(s.acs_email_endpoint, s.email_sender_address)

    return Lazy(build)  # type: ignore[return-value]


def _webhook_sender() -> WebhookSender:
    def build() -> WebhookSender:
        from app.adapters.http_webhook_sender import HttpWebhookSender

        return HttpWebhookSender()

    return Lazy(build)  # type: ignore[return-value]


def build_container(settings: Settings, *, clock: Clock | None = None, **overrides: Any) -> Container:
    problems = runtime_problems(settings.model_dump())
    if problems:
        raise RuntimeError("unsafe configuration for APP_ENV=" + settings.app_env + ": " + "; ".join(problems))
    engine = create_db_engine(settings)
    blobs = overrides.pop("blobs", None) or _blobs(settings)
    parts: dict[str, Any] = {
        "settings": settings,
        "engine": engine,
        "session_factory": create_session_factory(engine),
        "clock": clock or SystemClock(),
        "blobs": blobs,
        "queue": _queue(settings),
        "ocr": _ocr(settings, blobs),
        "vision": _vision(settings, blobs),
        "aligner": _aligner(),
        "billing": _billing(settings),
        "authenticator": _authenticator(settings),
        "email": _email(settings),
        "webhook_sender": _webhook_sender(),
        "rate_limiter": RateLimiter(enabled=settings.rate_limit_enabled),
        # Fails fast on a malformed WEBHOOK_SECRET_KEYS (e.g. an unresolved Key Vault reference).
        "secret_box": SecretBox.from_config(settings.webhook_keyring),
    }
    parts.update(overrides)
    container = Container(**parts)
    install_clock(container.session_factory, container.clock.now)
    install_append_only_guard(container.session_factory)
    outbox.install(container.session_factory, container.queue, container.clock.now)
    _wire_inline_queue(container)
    return container


def _wire_inline_queue(container: Container) -> None:
    from app.adapters.queue_inline import InlineJobQueue

    if isinstance(container.queue, InlineJobQueue):
        from app import worker

        max_attempts = container.settings.scan_max_attempts
        container.queue.scan_handler = lambda job: worker.handle_scan_job(job.to_dict(), max_attempts, container)
        container.queue.webhook_handler = lambda job: worker.handle_webhook_job(job.to_dict(), 1, container)


_container: Container | None = None


def get_container() -> Container:
    """Process-wide container used by the Functions triggers and the ASGI app."""
    global _container
    if _container is None:
        _container = build_container(get_settings())
    return _container


def set_container(container: Container | None) -> None:
    global _container
    _container = container

"""Application settings from environment variables (ARCHITECTURE §3), pydantic-settings, no prefix."""

from __future__ import annotations

import json
from functools import lru_cache
from typing import Literal

from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from app.domain.confidence import Thresholds, validate_weights

DEV_AUTH_ENVS = frozenset({"local", "ci"})
TEMPLATE_MATCH_MIN_INLIERS = 40


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore", case_sensitive=False)

    app_env: Literal["local", "ci", "dev", "test", "prod"] = "local"
    app_version: str = "0.0.0"
    app_commit: str = "unknown"
    log_level: str = "INFO"

    auth_mode: Literal["entra", "dev"] = "entra"
    auth_issuer: str = ""
    # Comma-separated accepted audiences (the API client id and/or its api:// URI); exact match, never a prefix.
    auth_audience: str = ""
    auth_jwks_url: str = ""
    auth_required_scope: str = "access_as_user"
    # Entra app role whose holders are platform admins (assigned in Entra, delivered in the `roles` claim).
    auth_platform_admin_role: str = "CardSnap.PlatformAdmin"
    auth_leeway_seconds: int = Field(default=30, ge=0, le=120)
    auth_jwks_timeout_seconds: float = Field(default=5.0, gt=0, le=30)
    # Comma-separated Entra object ids (token `oid`) that are platform admins regardless of the database flag.
    platform_admin_subjects: str = ""

    database_url: str = "sqlite:///./cardsnap.db"
    database_auth: Literal["none", "entra_token"] = "none"
    database_echo: bool = False

    blob_backend: Literal["azure", "local", "memory"] = "local"
    queue_backend: Literal["azure", "inline"] = "inline"
    ocr_backend: Literal["azure", "fake"] = "fake"
    vision_backend: Literal["azure_openai", "fake"] = "fake"
    billing_backend: Literal["stripe", "fake"] = "fake"
    email_backend: Literal["acs", "console"] = "console"

    storage_account_name: str = ""
    storage_connection_string: SecretStr = SecretStr("")
    blob_container_scans: str = "scans"
    blob_container_templates: str = "templates"
    scan_queue_name: str = "scan-jobs"
    webhook_queue_name: str = "webhook-jobs"
    local_blob_dir: str = "./.localblob"
    local_blob_signing_key: SecretStr = SecretStr("dev-only-key")
    public_api_base_url: str = "http://localhost:8000"
    app_base_url: str = "http://localhost:5173"
    cors_allowed_origins: str = "http://localhost:5173"

    docintel_endpoint: str = ""
    docintel_key: SecretStr = SecretStr("")
    docintel_read_model: str = "prebuilt-read"
    docintel_layout_model: str = "prebuilt-layout"

    azure_openai_endpoint: str = ""
    azure_openai_deployment: str = "vision"
    azure_openai_api_version: str = "2024-10-21"
    azure_openai_api_key: SecretStr = SecretStr("")
    azure_openai_logprobs: bool = False

    stripe_secret_key: SecretStr = SecretStr("")
    stripe_webhook_secret: SecretStr = SecretStr("")
    stripe_tax_enabled: bool = True

    acs_email_endpoint: str = ""
    email_sender_address: str = ""

    confidence_weights: str = ""
    confidence_green_threshold: float = 0.85
    confidence_amber_threshold: float = 0.60
    name_match_autolink_threshold: float = 0.92
    name_match_autolink_margin: float = 0.05
    quality_blur_reject: float = 25
    quality_blur_warn: float = 50
    quality_glare_warn: float = 0.03
    quality_glare_reject: float = 0.15
    align_min_inliers: int = 25
    align_weak_inliers: int = 60
    duplicate_hamming_max: int = 6
    duplicate_lookback_days: int = 30
    scan_max_attempts: int = 5
    sas_upload_ttl_minutes: int = Field(default=10, ge=1, le=60)
    sas_read_ttl_minutes: int = Field(default=10, ge=1, le=60)
    rate_limit_enabled: bool = True
    # AES-256-GCM keyring for webhook secrets at rest, `kid:base64key[,...]` (Key Vault reference in Azure, ADR-0025).
    webhook_secret_keys: SecretStr = SecretStr("")
    # Server-side image checks before processing (magic bytes, decoder, pixel limit, metadata strip; ADR-0025).
    upload_image_validation: Literal["strict", "off"] = "strict"
    max_image_pixels: int = Field(default=40_000_000, ge=1_000_000, le=100_000_000)

    applicationinsights_connection_string: str = ""

    @model_validator(mode="after")
    def _check(self) -> Settings:
        if self.auth_mode == "dev" and self.app_env not in DEV_AUTH_ENVS:
            raise ValueError("AUTH_MODE=dev is only allowed when APP_ENV is local or ci")
        self.weights  # noqa: B018 - validate CONFIDENCE_WEIGHTS at startup
        if not 0 < self.confidence_amber_threshold <= self.confidence_green_threshold <= 1:
            raise ValueError("confidence thresholds must satisfy 0 < amber <= green <= 1")
        if "*" in self.cors_origins:
            raise ValueError("CORS_ALLOWED_ORIGINS must list explicit origins, never *")
        return self

    @property
    def weights(self) -> dict[str, float]:
        raw = json.loads(self.confidence_weights) if self.confidence_weights.strip() else None
        if raw is not None and not isinstance(raw, dict):
            raise ValueError("CONFIDENCE_WEIGHTS must be a JSON object")
        return validate_weights(raw)

    @property
    def thresholds(self) -> Thresholds:
        return Thresholds(self.confidence_green_threshold, self.confidence_amber_threshold)

    @property
    def cors_origins(self) -> list[str]:
        return [o.strip() for o in self.cors_allowed_origins.split(",") if o.strip()]

    @property
    def auth_audiences(self) -> list[str]:
        return [a.strip() for a in self.auth_audience.split(",") if a.strip()]

    @property
    def platform_admin_subject_set(self) -> frozenset[str]:
        return frozenset(s.strip() for s in self.platform_admin_subjects.split(",") if s.strip())

    @property
    def webhook_keyring(self) -> str:
        """The configured keyring; local/ci fall back to a fixed development key (never accepted in Azure)."""
        raw = self.webhook_secret_keys.get_secret_value().strip()
        if not raw and self.app_env in DEV_AUTH_ENVS:
            from app.core.secret_box import DEV_KEYRING

            return DEV_KEYRING
        return raw

    @property
    def is_production(self) -> bool:
        return self.app_env == "prod"


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()

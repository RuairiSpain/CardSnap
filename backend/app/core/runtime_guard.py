"""Refuse to start the app in an Azure environment with development-only settings (ARCHITECTURE §3, §6). Stdlib only.

`Settings` already rejects `AUTH_MODE=dev` outside local/ci at load time. This guard runs when the runtime container is
built (API host, queue/timer triggers), not for Alembic migrations, so the CD migration step only needs the database
settings.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any
from urllib.parse import urlsplit

CLOUD_ENVS = frozenset({"dev", "test", "prod"})
_LOCAL_HOSTS = frozenset({"localhost", "127.0.0.1"})
# Azure authenticates to these services with the managed identity; a key or connection string is a static secret
# that could leak and outlive a compromised identity, so it is refused (ADR-0025).
_FORBIDDEN_SECRETS = ("docintel_key", "azure_openai_api_key", "storage_connection_string")
MAX_SAS_TTL_MINUTES = 60


def _is_https(url: str) -> bool:
    parts = urlsplit(url)
    return parts.scheme == "https" and bool(parts.hostname)


def _is_local_http(url: str) -> bool:
    parts = urlsplit(url)
    return parts.scheme == "http" and parts.hostname in _LOCAL_HOSTS


def _secret_set(value: Any) -> bool:
    """SecretStr dumps as an object whose str() is '' when empty and '**********' otherwise."""
    return bool(str(value or "").strip())


def runtime_problems(cfg: Mapping[str, Any]) -> list[str]:
    """Return human-readable problems; empty when the configuration is safe for `cfg["app_env"]`."""
    env = str(cfg.get("app_env", "local"))
    if env not in CLOUD_ENVS:
        return []
    problems: list[str] = []
    if cfg.get("auth_mode") != "entra":
        problems.append("AUTH_MODE must be entra")
    for key in ("auth_issuer", "auth_audience", "auth_jwks_url"):
        if not str(cfg.get(key) or "").strip():
            problems.append(f"{key.upper()} is required")
    for key in ("auth_issuer", "auth_jwks_url"):
        value = str(cfg.get(key) or "")
        if value and not _is_https(value):
            problems.append(f"{key.upper()} must be an https URL")
    if str(cfg.get("database_url", "")).startswith("sqlite"):
        problems.append("DATABASE_URL must not be SQLite")
    if cfg.get("blob_backend") != "azure":
        problems.append("BLOB_BACKEND must be azure (local/memory blobs use a shared signing key)")
    if cfg.get("queue_backend") != "azure":
        problems.append("QUEUE_BACKEND must be azure")
    if env == "prod":
        expected = {"ocr_backend": "azure", "vision_backend": "azure_openai", "billing_backend": "stripe", "email_backend": "acs"}
        for key, value in expected.items():
            if cfg.get(key) != value:
                problems.append(f"{key.upper()} must be {value} in prod")
    if not _is_https(str(cfg.get("app_base_url", ""))):
        problems.append("APP_BASE_URL must be an https URL")
    for origin in (o.strip() for o in str(cfg.get("cors_allowed_origins", "")).split(",")):
        if not origin:
            continue
        if origin == "*":
            problems.append("CORS_ALLOWED_ORIGINS must not contain *")
        elif not (_is_https(origin) or (env == "dev" and _is_local_http(origin))):
            problems.append(f"CORS origin {origin} must be https (http://localhost only in dev)")
    for key in _FORBIDDEN_SECRETS:
        if _secret_set(cfg.get(key)):
            problems.append(f"{key.upper()} must be empty in Azure (managed identity only)")
    if not _secret_set(cfg.get("webhook_secret_keys")):
        problems.append("WEBHOOK_SECRET_KEYS is required (Key Vault reference)")
    if cfg.get("rate_limit_enabled") is False:
        problems.append("RATE_LIMIT_ENABLED must be true")
    if cfg.get("upload_image_validation", "strict") != "strict":
        problems.append("UPLOAD_IMAGE_VALIDATION must be strict")
    if cfg.get("database_echo") is True:
        problems.append("DATABASE_ECHO must be false (would log personal data)")
    for key in ("sas_upload_ttl_minutes", "sas_read_ttl_minutes"):
        if int(cfg.get(key) or 0) > MAX_SAS_TTL_MINUTES:
            problems.append(f"{key.upper()} must be at most {MAX_SAS_TTL_MINUTES}")
    if env == "prod" and str(cfg.get("log_level", "INFO")).upper() == "DEBUG":
        problems.append("LOG_LEVEL must not be DEBUG in prod")
    return problems

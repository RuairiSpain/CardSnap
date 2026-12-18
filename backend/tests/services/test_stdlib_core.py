"""Core helpers that need only the stdlib; also runnable via tools/run_domain_tests.py --extra."""

from __future__ import annotations

import json
import logging
import socket
import sys
from datetime import UTC, date, datetime, timedelta, timezone
from decimal import Decimal

from app.core import errors
from app.core.clock import FixedClock, SystemClock, ensure_utc, iso, local_today
from app.core.email_templates import invite_email
from app.core.logging import JsonFormatter, log_event, request_id_var
from app.core.rate_limit import DEFAULT_POLICIES, Policy, RateLimiter, RateLimitExceededError
from app.core.runtime_guard import runtime_problems
from app.core.ssrf import is_public_address, is_safe_webhook_url, resolve_public_target
from app.domain.enums import Locale
from app.services.csv_util import render_csv
from tests.domain._helpers import raises


def test_app_error_catalogue() -> None:
    err = errors.AppError("scan_not_found")
    assert err.status == 404 and err.message == "Scan not found" and err.details == {}
    assert errors.AppError("trial_expired", "m", {"a": 1}).details == {"a": 1}
    raises(ValueError, errors.AppError, "made_up_code")
    nf = errors.not_found("course")
    assert nf.code == "not_found" and nf.details == {"resource": "course"} and nf.message == "Course not found"
    assert errors.STATUS_BY_CODE["billing_not_configured"] == 503


def test_clock_helpers() -> None:
    fixed = FixedClock(datetime(2026, 5, 1, 23, 30, tzinfo=UTC))
    assert fixed.now().hour == 23
    fixed.set(datetime(2026, 5, 2, tzinfo=UTC))
    assert fixed.now().day == 2
    assert SystemClock().now().tzinfo is UTC
    assert ensure_utc(datetime(2026, 1, 1)).tzinfo is UTC
    assert ensure_utc(datetime(2026, 1, 1, 2, tzinfo=timezone(timedelta(hours=2)))).hour == 0
    assert iso(datetime(2026, 5, 1, 9, 30, tzinfo=UTC)) == "2026-05-01T09:30:00Z" and iso(None) is None
    late = datetime(2026, 5, 1, 23, 30, tzinfo=UTC)
    assert local_today(late, "Europe/Madrid") == date(2026, 5, 2)
    assert local_today(late, "Not/AZone") == date(2026, 5, 1)


def test_json_logging() -> None:
    record = logging.LogRecord("x", logging.INFO, __file__, 1, "hello %s", ("world",), None)
    token = request_id_var.set("rid-1")
    try:
        record.extra_fields = {"scan_id_extra": 1}
        line = json.loads(JsonFormatter().format(record))
    finally:
        request_id_var.reset(token)
    assert line["message"] == "hello world" and line["request_id"] == "rid-1" and line["scan_id_extra"] == 1
    try:
        raise RuntimeError("boom")
    except RuntimeError:
        failing = logging.LogRecord("x", logging.ERROR, __file__, 1, "bad", (), sys.exc_info())
    assert "boom" in json.loads(JsonFormatter().format(failing))["exc_info"]
    captured: list[logging.LogRecord] = []

    class Capture(logging.Handler):
        def emit(self, rec: logging.LogRecord) -> None:
            captured.append(rec)

    logger = logging.getLogger("cardsnap.test")
    logger.addHandler(Capture())
    logger.setLevel(logging.INFO)
    log_event(logger, "event", step="ocr")
    assert captured[0].extra_fields == {"step": "ocr"}  # type: ignore[attr-defined]


def test_invite_email_locales() -> None:
    es = invite_email(Locale.ES, "Real Club <X>", "staff", "https://app/invite/t?a=1&b=2")
    assert "Real Club <X>" in es.subject and "&lt;X&gt;" in es.html and "a=1&amp;b=2" in es.html
    assert es.text.endswith("https://app/invite/t?a=1&b=2\n")
    for locale in Locale:
        assert invite_email(locale, "C", "admin", "u").subject


def _resolver(*addresses: str):  # type: ignore[no-untyped-def]
    def resolve(host: str, port: int, **_: object) -> list[tuple[object, ...]]:
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (a, port)) for a in addresses]

    return resolve


def _failing(host: str, port: int, **_: object) -> list[tuple[object, ...]]:
    raise socket.gaierror("no dns")


def test_ssrf_guard() -> None:
    public = _resolver("93.184.216.34")
    assert is_safe_webhook_url("https://example.com/hook", public)
    assert not is_safe_webhook_url("http://example.com/hook", public)
    assert not is_safe_webhook_url("https://user:pw@example.com/", public)
    assert not is_safe_webhook_url("https:///nohost", public)
    for address in ("10.0.0.1", "127.0.0.1", "169.254.169.254", "::1", "fe80::1%eth0", "0.0.0.0", "224.0.0.1"):
        assert not is_safe_webhook_url("https://internal.test/", _resolver(address)), address
    assert not is_safe_webhook_url("https://mixed.test/", _resolver("93.184.216.34", "10.1.1.1"))
    assert not is_safe_webhook_url("https://empty.test/", _resolver())
    assert not is_safe_webhook_url("https://nxdomain.test/", _failing)
    assert not is_safe_webhook_url("https://bad-port.test:99999/", public)


def test_ssrf_blocks_embedded_and_shared_ranges() -> None:
    blocked = (
        "100.64.0.1",  # CGNAT / shared address space
        "::ffff:10.0.0.1",  # IPv4-mapped private
        "64:ff9b::a00:1",  # NAT64 of 10.0.0.1
        "2002:a00:1::1",  # 6to4 of 10.0.0.1
        "2001::1",  # Teredo
        "fc00::1",  # IPv6 ULA
        "ff02::1",  # multicast
        "192.0.2.1",  # documentation
        "not-an-ip",
    )
    for address in blocked:
        assert not is_public_address(address), address
    for address in ("93.184.216.34", "::ffff:93.184.216.34", "64:ff9b::5db8:d822", "2606:4700:4700::1111"):
        assert is_public_address(address), address
    target = resolve_public_target("https://hooks.example.com:8443/x?y=1", _resolver("93.184.216.34"))
    assert target is not None and (target.hostname, target.port, target.address) == ("hooks.example.com", 8443, "93.184.216.34")
    assert resolve_public_target("https://hooks.example.com/", _resolver("93.184.216.34", "100.64.0.9")) is None


def test_rate_limiter_token_bucket() -> None:
    now = [0.0]
    limiter = RateLimiter({"p": Policy(capacity=2, refill_per_second=0.5), "q": Policy(1, 0)}, clock=lambda: now[0], max_keys=3)
    limiter.hit(("p", "u1"))
    limiter.hit(("p", "u1"))
    err = raises(RateLimitExceededError, limiter.hit, ("p", "u1"))
    assert isinstance(err, RateLimitExceededError) and err.policy == "p" and err.retry_after == 2
    now[0] = 2.0  # one token refilled
    limiter.hit(("p", "u1"))
    limiter.hit(("q", "x"))
    never = raises(RateLimitExceededError, limiter.hit, ("q", "x"))
    assert isinstance(never, RateLimitExceededError) and never.retry_after == 3600
    # A refused first bucket consumes nothing from the next one.
    raises(RateLimitExceededError, limiter.hit, ("q", "x"), ("p", "u2"))
    limiter.hit(("p", "u2"))
    limiter.hit(("p", "u3"))
    limiter.hit(("p", "u4"))
    assert len(limiter._buckets) == 3  # LRU-bounded
    limiter.reset()
    assert not limiter._buckets
    disabled = RateLimiter(enabled=False)
    for _ in range(1000):
        disabled.hit(("token_ip", "1.2.3.4"))
    assert set(DEFAULT_POLICIES) >= {"capture_user", "capture_club", "public_ip", "token_ip", "webhook_ip", "heavy_user"}


def test_runtime_guard() -> None:
    safe = {
        "app_env": "prod",
        "auth_mode": "entra",
        "auth_issuer": "https://t.ciamlogin.com/t/v2.0",
        "auth_audience": "aud",
        "auth_jwks_url": "https://t.ciamlogin.com/t/discovery/v2.0/keys",
        "database_url": "mssql+pyodbc://@s/db",
        "blob_backend": "azure",
        "queue_backend": "azure",
        "ocr_backend": "azure",
        "vision_backend": "azure_openai",
        "billing_backend": "stripe",
        "email_backend": "acs",
        "app_base_url": "https://app.cardsnap.golf",
        "cors_allowed_origins": "https://app.cardsnap.golf, ",
        "webhook_secret_keys": "**********",
        "docintel_key": "",
        "rate_limit_enabled": True,
        "upload_image_validation": "strict",
        "sas_upload_ttl_minutes": 10,
    }
    assert runtime_problems(safe) == []
    hardened = runtime_problems(
        {
            **safe,
            "webhook_secret_keys": "",
            "docintel_key": "**********",
            "storage_connection_string": "**********",
            "rate_limit_enabled": False,
            "upload_image_validation": "off",
            "database_echo": True,
            "sas_read_ttl_minutes": 120,
            "log_level": "debug",
        }
    )
    assert hardened == [
        "DOCINTEL_KEY must be empty in Azure (managed identity only)",
        "STORAGE_CONNECTION_STRING must be empty in Azure (managed identity only)",
        "WEBHOOK_SECRET_KEYS is required (Key Vault reference)",
        "RATE_LIMIT_ENABLED must be true",
        "UPLOAD_IMAGE_VALIDATION must be strict",
        "DATABASE_ECHO must be false (would log personal data)",
        "SAS_READ_TTL_MINUTES must be at most 60",
        "LOG_LEVEL must not be DEBUG in prod",
    ]
    assert runtime_problems({**safe, "app_env": "ci", "blob_backend": "memory"}) == []
    unsafe = {
        **safe,
        "auth_mode": "dev",
        "auth_audience": "",
        "auth_issuer": "http://issuer",
        "database_url": "sqlite:///x.db",
        "blob_backend": "local",
        "queue_backend": "inline",
        "billing_backend": "fake",
        "app_base_url": "http://localhost:5173",
        "cors_allowed_origins": "*,http://localhost:5173,https://ok.example",
    }
    problems = runtime_problems(unsafe)
    assert "AUTH_MODE must be entra" in problems and "AUTH_AUDIENCE is required" in problems
    assert "AUTH_ISSUER must be an https URL" in problems and "DATABASE_URL must not be SQLite" in problems
    assert any(p.startswith("BLOB_BACKEND") for p in problems) and "QUEUE_BACKEND must be azure" in problems
    assert "BILLING_BACKEND must be stripe in prod" in problems and "APP_BASE_URL must be an https URL" in problems
    assert "CORS_ALLOWED_ORIGINS must not contain *" in problems
    assert any("http://localhost:5173" in p for p in problems)
    dev = {**safe, "app_env": "dev", "email_backend": "console", "ocr_backend": "fake", "cors_allowed_origins": "http://localhost:5173"}
    assert runtime_problems(dev) == []


def test_render_csv() -> None:
    content = render_csv(["a", "b", "c", "d", "e"], [[None, True, Decimal("1.50"), "=cmd", "-5"], [1, False, "x,y", "+1", "@x"]])
    text = content.decode("utf-8")
    assert text.startswith("\ufeffa,b,c,d,e\r\n")
    assert text.split("\r\n")[1] == ",true,1.50,'=cmd,-5"
    assert text.split("\r\n")[2] == '1,false,"x,y",+1,\'@x'
    tricky = render_csv(["v"], [["-2.3"], ["-1e5"], ["\tx"], ["-"], ["+inf"]]).decode("utf-8").split("\r\n")
    assert tricky[1:6] == ["-2.3", "'-1e5", "'\tx", "'-", "'+inf"]


def test_configure_logging_and_azure_monitor() -> None:
    import types

    from app.core import logging as app_logging

    root = logging.getLogger()
    before = list(root.handlers)
    level = root.level
    for handler in before:
        root.removeHandler(handler)
    calls: list[str] = []
    fake = types.ModuleType("azure.monitor.opentelemetry")
    fake.configure_azure_monitor = lambda connection_string: calls.append(connection_string)  # type: ignore[attr-defined]
    saved = {name: sys.modules.get(name) for name in ("azure", "azure.monitor", "azure.monitor.opentelemetry")}
    for name in ("azure", "azure.monitor"):
        sys.modules.setdefault(name, types.ModuleType(name))
    sys.modules["azure.monitor.opentelemetry"] = fake
    try:
        app_logging.configure_logging("debug", "InstrumentationKey=abc")
        app_logging.configure_logging("info")
        added = [h for h in root.handlers if h not in before]
        assert len(added) == 1 and isinstance(added[0].formatter, JsonFormatter)
        assert calls == ["InstrumentationKey=abc"] and root.level == logging.INFO
    finally:
        for handler in root.handlers[:]:
            if handler not in before:
                root.removeHandler(handler)
                handler.close()
        for handler in before:
            root.addHandler(handler)
        root.setLevel(level)
        for name, module in saved.items():
            if module is None:
                sys.modules.pop(name, None)
            else:
                sys.modules[name] = module

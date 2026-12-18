"""Application errors and the status -> code catalogue (API.md §13)."""

from __future__ import annotations

from typing import Any

_CATALOGUE: dict[int, tuple[str, ...]] = {
    400: ("bad_request", "club_header_required", "stripe_signature_invalid"),
    401: ("unauthenticated", "token_invalid", "token_expired"),
    402: (
        "trial_limit_reached",
        "trial_expired",
        "subscription_inactive",
        "monthly_cap_reached",
        "plan_limit_members",
        "plan_limit_courses",
        "plan_feature_unavailable",
    ),
    403: ("forbidden_role", "club_access_denied", "platform_admin_required", "sas_invalid"),
    404: ("not_found", "club_not_found", "scan_not_found", "upload_not_found", "invite_invalid"),
    409: (
        "conflict",
        "last_owner",
        "member_already_exists",
        "invite_already_accepted",
        "upload_already_used",
        "scan_invalid_status",
        "totals_not_reconciled",
        "golfer_not_linked",
        "course_required",
        "tee_required",
        "competition_closed",
        "competition_published",
        "competition_not_editable",
        "competition_has_rounds",
        "competition_has_pending_scans",
        "template_not_draft",
        "template_in_use",
        "tee_in_use",
        "membership_number_taken",
        "alias_exists",
        "subscription_exists",
        "currency_locked",
        "no_customer",
        "not_on_trial",
    ),
    410: ("invite_expired", "upload_expired", "golfer_erased", "image_deleted"),
    413: ("payload_too_large",),
    422: (
        "validation_error",
        "cell_value_invalid",
        "hole_definition_invalid",
        "template_definition_invalid",
        "template_reference_invalid",
        "auto_layout_failed",
        "upload_blob_missing",
        "webhook_url_invalid",
    ),
    429: ("rate_limited",),
    500: ("internal_error",),
    503: ("service_unavailable", "billing_not_configured"),
}
STATUS_BY_CODE: dict[str, int] = {code: status for status, codes in _CATALOGUE.items() for code in codes}


def _default_message(code: str) -> str:
    return code.replace("_", " ").capitalize()


class AppError(Exception):
    """An error rendered with the standard envelope; the HTTP status comes from the catalogue."""

    def __init__(
        self,
        code: str,
        message: str | None = None,
        details: dict[str, Any] | None = None,
        headers: dict[str, str] | None = None,
    ) -> None:
        if code not in STATUS_BY_CODE:
            raise ValueError(f"unknown error code: {code}")
        self.code = code
        self.status = STATUS_BY_CODE[code]
        self.message = message or _default_message(code)
        self.details: dict[str, Any] = details or {}
        self.headers: dict[str, str] = headers or {}
        super().__init__(self.message)


def not_found(resource: str) -> AppError:
    return AppError("not_found", f"{resource.capitalize()} not found", {"resource": resource})

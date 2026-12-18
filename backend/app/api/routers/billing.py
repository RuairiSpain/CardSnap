"""Billing, usage history and exports (API.md §10.1-10.6)."""

from __future__ import annotations

from datetime import date
from typing import Annotated, Any

from fastapi import APIRouter, Query, Request, Response
from starlette.concurrency import run_in_threadpool

from app.api.deps import AdminDep, ContainerDep, ExportLimit, HeavyLimit, OwnerDep, SessionDep, StaffDep, StripeLimit, service
from app.api.schemas.responses import BillingOut, doc
from app.api.schemas.scans import CheckoutRequest
from app.core.errors import AppError
from app.core.filenames import content_disposition
from app.domain.enums import BillingInterval, Currency, PlanCode
from app.services.billing_service import BillingService, handle_stripe_webhook
from app.services.export_service import ExportService
from app.services.usage_service import UsageService

router = APIRouter(tags=["billing"])
# Stripe event payloads are a few KB; anything far larger is not Stripe and is refused before signature checks.
MAX_STRIPE_PAYLOAD_BYTES = 512 * 1024


@router.get("/billing", responses=doc(BillingOut))
def get_billing(ctx: StaffDep, session: SessionDep, container: ContainerDep) -> dict[str, Any]:
    return service(BillingService, session, container, ctx).view()


@router.post("/billing/checkout-session", dependencies=[HeavyLimit])
def checkout(body: CheckoutRequest, ctx: OwnerDep, session: SessionDep, container: ContainerDep) -> dict[str, str]:
    return service(BillingService, session, container, ctx).checkout(
        PlanCode(body.plan_code), BillingInterval(body.interval), Currency(body.currency), ctx.user.email
    )


@router.post("/billing/portal-session", dependencies=[HeavyLimit])
def portal(ctx: OwnerDep, session: SessionDep, container: ContainerDep) -> dict[str, str]:
    return service(BillingService, session, container, ctx).portal()


@router.post("/billing/webhook", dependencies=[StripeLimit])
async def stripe_webhook(request: Request, session: SessionDep, container: ContainerDep) -> dict[str, bool]:
    payload = await request.body()
    if len(payload) > MAX_STRIPE_PAYLOAD_BYTES:
        raise AppError("payload_too_large", details={"max_bytes": MAX_STRIPE_PAYLOAD_BYTES})
    signature = request.headers.get("stripe-signature", "")
    await run_in_threadpool(handle_stripe_webhook, session, container, payload, signature)
    return {"received": True}


@router.get("/usage/history")
def usage_history(
    ctx: StaffDep, session: SessionDep, container: ContainerDep, months: Annotated[int, Query(ge=1, le=36)] = 12
) -> dict[str, Any]:
    return {"items": service(UsageService, session, container, ctx).history(months)}


@router.get("/exports/rounds.csv", dependencies=[ExportLimit])
def rounds_csv(
    ctx: AdminDep,
    session: SessionDep,
    container: ContainerDep,
    date_from: Annotated[date | None, Query(alias="from")] = None,
    date_to: Annotated[date | None, Query(alias="to")] = None,
) -> Response:
    content = service(ExportService, session, container, ctx).rounds_csv(date_from, date_to)
    return Response(
        content=content, media_type="text/csv; charset=utf-8", headers={"Content-Disposition": content_disposition("rounds.csv")}
    )

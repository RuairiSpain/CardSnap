"""Outbound webhook endpoints (API.md §10.7)."""

from __future__ import annotations

import uuid
from typing import Annotated, Any

from fastapi import APIRouter, Query, Response

from app.api.deps import AdminDep, ContainerDep, HeavyLimit, SessionDep, service
from app.api.schemas.responses import Items, WebhookCreatedOut, WebhookEndpointOut, doc
from app.api.schemas.scans import WebhookCreate, WebhookPatch
from app.services.views import delivery_view
from app.services.webhook_service import WebhookService

router = APIRouter(tags=["webhooks"])


@router.get("/webhooks", responses=doc(Items[WebhookEndpointOut]))
def list_webhooks(ctx: AdminDep, session: SessionDep, container: ContainerDep) -> dict[str, Any]:
    return {"items": service(WebhookService, session, container, ctx).list()}


@router.post("/webhooks", status_code=201, responses=doc(WebhookCreatedOut, 201))
def create_webhook(body: WebhookCreate, ctx: AdminDep, session: SessionDep, container: ContainerDep) -> dict[str, Any]:
    return service(WebhookService, session, container, ctx).create(body.url, body.events)


@router.patch("/webhooks/{webhook_id}", responses=doc(WebhookEndpointOut))
def patch_webhook(webhook_id: uuid.UUID, body: WebhookPatch, ctx: AdminDep, session: SessionDep, container: ContainerDep) -> dict[str, Any]:
    return service(WebhookService, session, container, ctx).update(webhook_id, body.changes())


@router.delete("/webhooks/{webhook_id}", status_code=204)
def delete_webhook(webhook_id: uuid.UUID, ctx: AdminDep, session: SessionDep, container: ContainerDep) -> Response:
    service(WebhookService, session, container, ctx).delete(webhook_id)
    return Response(status_code=204)


@router.post("/webhooks/{webhook_id}/rotate-secret")
def rotate_secret(webhook_id: uuid.UUID, ctx: AdminDep, session: SessionDep, container: ContainerDep) -> dict[str, str]:
    return service(WebhookService, session, container, ctx).rotate(webhook_id)


@router.post("/webhooks/{webhook_id}/test", status_code=202, dependencies=[HeavyLimit])
def test_webhook(webhook_id: uuid.UUID, ctx: AdminDep, session: SessionDep, container: ContainerDep) -> dict[str, str]:
    return service(WebhookService, session, container, ctx).test(webhook_id)


@router.get("/webhooks/{webhook_id}/deliveries")
def deliveries(
    webhook_id: uuid.UUID,
    ctx: AdminDep,
    session: SessionDep,
    container: ContainerDep,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    cursor: str | None = None,
) -> dict[str, Any]:
    page = service(WebhookService, session, container, ctx).deliveries(webhook_id, limit, cursor)
    return {"items": [delivery_view(d) for d in page.items], "next_cursor": page.next_cursor}

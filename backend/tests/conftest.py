"""Shared fixtures: SQLite in-memory, fake adapters, inline queue, dev auth, fixed clock."""

from __future__ import annotations

import json
import os
import uuid
from collections.abc import Iterator
from datetime import UTC, datetime
from typing import Any

os.environ.update(
    {
        "APP_ENV": "ci",
        "AUTH_MODE": "dev",
        "DATABASE_URL": "sqlite://",
        "BLOB_BACKEND": "memory",
        "QUEUE_BACKEND": "inline",
        "OCR_BACKEND": "fake",
        "VISION_BACKEND": "fake",
        "BILLING_BACKEND": "fake",
        "EMAIL_BACKEND": "console",
    }
)

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.core.clock import FixedClock  # noqa: E402
from app.core.config import Settings  # noqa: E402
from app.core.container import Container, build_container, set_container  # noqa: E402
from app.db import models  # noqa: E402, F401
from app.db.base import Base  # noqa: E402
from app.domain.template_geometry import cell_specs  # noqa: E402
from app.main import create_app  # noqa: E402
from app.services.webhook_service import WebhookService  # noqa: E402
from tests.stubs import RecordingSender, StubAligner, public_resolver  # noqa: E402

NOW = datetime(2026, 5, 15, 9, 0, tzinfo=UTC)
OWNER = "owner@demo.test"
STAFF = "staff@demo.test"
ADMIN = "admin@demo.test"


def make_settings(**overrides: Any) -> Settings:
    base: dict[str, Any] = {
        "app_env": "ci",
        "auth_mode": "dev",
        "database_url": "sqlite://",
        "blob_backend": "memory",
        "queue_backend": "inline",
        "ocr_backend": "fake",
        "vision_backend": "fake",
        "billing_backend": "fake",
        "email_backend": "console",
        "app_base_url": "https://app.test",
        # Most tests upload random bytes as "images"; tests/api/test_security_api.py turns strict validation back on.
        "upload_image_validation": "off",
    }
    base.update(overrides)
    return Settings(_env_file=None, **base)  # type: ignore[call-arg]


@pytest.fixture
def settings() -> Settings:
    return make_settings()


@pytest.fixture
def clock() -> FixedClock:
    return FixedClock(NOW)


@pytest.fixture
def aligner() -> StubAligner:
    return StubAligner()


@pytest.fixture
def sender() -> RecordingSender:
    return RecordingSender()


@pytest.fixture
def container(settings: Settings, clock: FixedClock, aligner: StubAligner, sender: RecordingSender) -> Iterator[Container]:
    built = build_container(settings, clock=clock, aligner=aligner, webhook_sender=sender)
    Base.metadata.create_all(built.engine)
    WebhookService.resolver = staticmethod(public_resolver)
    yield built
    WebhookService.resolver = None
    set_container(None)
    built.engine.dispose()


@pytest.fixture
def client(container: Container) -> Iterator[TestClient]:
    with TestClient(create_app(container=container)) as test_client:
        yield test_client


def hdr(email: str = OWNER, club_id: str | None = None, platform: bool = False) -> dict[str, str]:
    headers = {"X-Dev-User": email}
    if club_id:
        headers["X-Club-Id"] = club_id
    if platform:
        headers["X-Dev-Platform-Admin"] = "true"
    return headers


class Api:
    """Small helper around the TestClient for multi-step scenarios."""

    def __init__(self, client: TestClient, container: Container) -> None:
        self.client = client
        self.container = container
        self.club_id = ""

    def h(self, email: str = OWNER) -> dict[str, str]:
        return hdr(email, self.club_id)

    def create_club(self, email: str = OWNER, name: str = "Demo Golf Club") -> str:
        res = self.client.post(
            "/api/v1/clubs",
            json={"name": name, "country": "es", "timezone": "Europe/Madrid", "units": "metres", "default_locale": "es"},
            headers=hdr(email),
        )
        assert res.status_code == 201, res.text
        self.club_id = res.json()["id"]
        return self.club_id

    def add_member(self, email: str, role: str) -> None:
        res = self.client.post("/api/v1/invites", json={"email": email, "role": role}, headers=self.h())
        assert res.status_code == 201, res.text
        token = res.json()["accept_url"].rsplit("/", 1)[1]
        accepted = self.client.post("/api/v1/invites/accept", json={"token": token}, headers=hdr(email))
        assert accepted.status_code == 200, accepted.text

    def upgrade(self, plan: str = "pro") -> None:
        """Simulate a Stripe subscription via the fake billing webhook."""
        from app.services.ports import StripeSubscriptionInfo

        billing = self.container.billing
        sub_id = f"sub_{uuid.uuid4().hex[:8]}"
        billing.subscriptions[sub_id] = StripeSubscriptionInfo(  # type: ignore[attr-defined]
            id=sub_id,
            customer_id=f"cus_{self.club_id[:8]}",
            status="active",
            lookup_key=f"cardsnap_{plan}_month_eur",
            current_period_start=1777593600,
            current_period_end=1780272000,
            cancel_at_period_end=False,
            club_id=self.club_id,
        )
        payload = json.dumps(
            {
                "id": f"evt_{uuid.uuid4().hex[:10]}",
                "type": "checkout.session.completed",
                "data": {"object": {"client_reference_id": self.club_id, "customer": f"cus_{self.club_id[:8]}", "subscription": sub_id}},
            }
        ).encode()
        res = self.client.post(
            "/api/v1/billing/webhook", content=payload, headers={"Stripe-Signature": billing.sign(payload)}  # type: ignore[attr-defined]
        )
        assert res.status_code == 200, res.text

    def course(self, holes: int = 9, email: str = OWNER) -> tuple[str, str]:
        res = self.client.post("/api/v1/courses", json={"name": "Championship", "holes_count": holes}, headers=self.h(email))
        assert res.status_code == 201, res.text
        course_id = res.json()["id"]
        tee = self.client.post(
            f"/api/v1/courses/{course_id}/tees",
            json={
                "name": "White",
                "colour": "#FFFFFF",
                "gender": "male",
                "course_rating": 35.0 if holes == 9 else 72.1,
                "slope_rating": 120 if holes == 9 else 131,
                "length_unit": "yards",
                "holes": [{"number": n, "length": 350} for n in range(1, holes + 1)],
            },
            headers=self.h(email),
        )
        assert tee.status_code == 201, tee.text
        return course_id, tee.json()["id"]

    def golfer(self, name: str, hi: float | None = None, number: str | None = None) -> str:
        body: dict[str, Any] = {"display_name": name}
        if hi is not None:
            body["handicap_index"] = hi
        if number is not None:
            body["membership_number"] = number
        res = self.client.post("/api/v1/golfers", json=body, headers=self.h())
        assert res.status_code == 201, res.text
        return str(res.json()["id"])

    def upload(self, purpose: str = "scan", course_id: str | None = None, data: bytes | None = None) -> dict[str, Any]:
        res = self.client.post(
            "/api/v1/uploads",
            json={"purpose": purpose, "content_type": "image/jpeg", "size_bytes": 1000, "course_id": course_id},
            headers=self.h(),
        )
        assert res.status_code == 201, res.text
        body: dict[str, Any] = res.json()
        self.container.blobs.put_bytes(body["blob_path"], data or uuid.uuid4().bytes * 8, "image/jpeg")
        return body

    def template(self, course_id: str, definition: dict[str, Any], activate: bool = True) -> str:
        up = self.upload("template_reference", course_id)
        res = self.client.post(
            f"/api/v1/courses/{course_id}/templates", json={"upload_id": up["upload_id"], "definition": definition}, headers=self.h()
        )
        assert res.status_code == 201, res.text
        template_id = res.json()["id"]
        if activate:
            act = self.client.post(f"/api/v1/templates/{template_id}/activate", headers=self.h())
            assert act.status_code == 200, act.text
        return str(template_id)

    def scan(self, *, truth: dict[str, Any] | None = None, ocr: dict[str, Any] | None = None, **body: Any) -> Any:
        up = self.upload("scan")
        if truth is not None:
            self.container.blobs.put_bytes(up["blob_path"] + ".truth.json", json.dumps(truth).encode(), "application/json")
        if ocr is not None:
            self.container.blobs.put_bytes(up["blob_path"] + ".ocr.json", json.dumps(ocr).encode(), "application/json")
        return self.client.post("/api/v1/scans", json={"upload_id": up["upload_id"], **body}, headers=self.h())


NINE_HOLE_DEFINITION: dict[str, Any] = {
    "schema_version": 1,
    "fields": [],
    "grids": [
        {
            "id": "g1",
            "orientation": "holes_across",
            "box": {"x": 0.05, "y": 0.2, "w": 0.9, "h": 0.4},
            "row_dividers": [0.0, 0.25, 0.5, 0.75, 1.0],
            "col_dividers": [round(i / 11, 4) for i in range(11)] + [1.0],
            "lines": ["hole", "par", "score:1", "score:2"],
            "positions": ["label", *[f"h{i}" for i in range(1, 10)], "out"],
        }
    ],
}


def truth_card(players: list[tuple[str, list[str], str | None]]) -> dict[str, Any]:
    """Vision sidecar (§5.3 schema) for a 9-hole card: (name, scores, out)."""
    return {
        "date": None,
        "competition_name": None,
        "marker_signature_present": True,
        "players": [
            {
                "position": pos,
                "name": name,
                "handicap": None,
                "holes": [{"hole": h, "score": s, "points": None} for h, s in enumerate(scores, start=1)],
                "out": out,
                "in": None,
                "total": None,
                "points_out": None,
                "points_in": None,
                "points_total": None,
                "signature_present": True,
            }
            for pos, (name, scores, out) in enumerate(players, start=1)
        ],
    }


def ocr_card(definition: dict[str, Any], truth: dict[str, Any], confidence: float = 0.99) -> dict[str, Any]:
    """OCR sidecar agreeing with the vision sidecar: one word at the centre of each cell."""
    values: dict[str, str] = {}
    for p in truth["players"]:
        values[f"{p['position']}:name:0:"] = p["name"]
        for h in p["holes"]:
            values[f"{p['position']}:score:{h['hole']}:"] = h["score"] or ""
        if p["out"]:
            values[f"{p['position']}:out:0:"] = p["out"]
    words = []
    for spec in cell_specs(definition):
        text = values.get(spec.key, "")
        if not text:
            continue
        cx, cy = spec.box.center
        d = 0.005
        words.append({"text": text, "polygon": [[cx - d, cy - d], [cx + d, cy - d], [cx + d, cy + d], [cx - d, cy + d]], "confidence": confidence})
    return {"words": words}


@pytest.fixture
def api(client: TestClient, container: Container) -> Api:
    return Api(client, container)

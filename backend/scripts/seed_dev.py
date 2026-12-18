"""Seed local development data (DATA_MODEL §9). Run after `alembic upgrade head`:

    python scripts/seed_dev.py

Creates "Demo Golf Club" (owner@demo.test owner, staff@demo.test staff), an 18-hole par-72 course with White,
Yellow and Red tees, 40 golfers with aliases, an active template built from tests/fixtures/cards/blank_demo.jpg and an
open competition. Idempotent: does nothing when the demo club exists.
"""

from __future__ import annotations

import sys
import uuid
from datetime import timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import sqlalchemy as sa  # noqa: E402

from app.core.container import get_container  # noqa: E402
from app.db.models import Club, Membership, Template, User  # noqa: E402
from app.domain.enums import CompetitionFormat, Role, TemplateSource, TemplateStatus  # noqa: E402
from app.services.base import Actor  # noqa: E402
from app.services.club_service import create_club  # noqa: E402
from app.services.competition_service import CompetitionService  # noqa: E402
from app.services.course_service import CourseService  # noqa: E402
from app.services.golfer_service import GolferService  # noqa: E402

FIXTURE = Path(__file__).resolve().parent.parent / "tests" / "fixtures" / "cards" / "blank_demo.jpg"
PARS = [4, 4, 3, 5, 4, 4, 3, 4, 5, 4, 4, 3, 5, 4, 4, 3, 4, 5]
SIS = [7, 11, 15, 1, 3, 17, 13, 5, 9, 8, 12, 16, 2, 4, 18, 14, 6, 10]
FIRST = ["John", "Ana", "Peter", "Mary", "José", "Lucía", "Tom", "Emma", "Carlos", "Sofia"]
LAST = ["Smith", "López", "Brown", "Jones"]
DEMO_DEFINITION: dict[str, Any] = {
    "schema_version": 1,
    "fields": [
        {"id": "f1", "key": "date", "type": "date", "box": {"x": 0.7, "y": 0.04, "w": 0.2, "h": 0.04}},
        {"id": "f2", "key": "marker_signature", "type": "signature", "box": {"x": 0.55, "y": 0.84, "w": 0.3, "h": 0.08}},
    ],
    "grids": [
        {
            "id": "g1",
            "orientation": "holes_across",
            "box": {"x": 0.04, "y": 0.18, "w": 0.92, "h": 0.56},
            "row_dividers": [round(r / 7, 4) for r in range(7)] + [1.0],
            "col_dividers": [0.0] + [round(0.12 + k * 0.88 / 21, 4) for k in range(21)] + [1.0],
            "lines": ["hole", "par", "si", "score:1", "score:2", "score:3", "score:4"],
            "positions": ["label", *[f"h{i}" for i in range(1, 10)], "out", *[f"h{i}" for i in range(10, 19)], "in", "total"],
        }
    ],
}


def _user(session: Any, email: str) -> User:
    subject = f"dev:{email}"
    user = session.scalars(sa.select(User).where(User.external_subject == subject)).first()
    if user is None:
        user = User(id=uuid.uuid4(), external_subject=subject, email=email, display_name=email.split("@")[0], is_platform_admin=False)
        session.add(user)
        session.flush()
    return user


def main() -> int:
    container = get_container()
    with container.session() as session:
        if session.scalars(sa.select(Club).where(Club.name == "Demo Golf Club")).first():
            print("Demo Golf Club already exists")
            return 0
        owner = _user(session, "owner@demo.test")
        staff = _user(session, "staff@demo.test")
        club, _ = create_club(session, container, owner, {"name": "Demo Golf Club", "country": "GB", "timezone": "Europe/London"})
        session.add(Membership(club_id=club.id, user_id=staff.id, role=Role.STAFF))
        actor = Actor(club_id=club.id, user_id=owner.id, role=Role.OWNER)
        courses = CourseService(session, container, actor)
        holes = [{"number": n, "par": p, "stroke_index": s} for n, p, s in zip(range(1, 19), PARS, SIS, strict=True)]
        course = courses.create("Championship", 18, holes)
        tees = []
        for order, (name, colour, gender, cr, slope) in enumerate(
            [("White", "#FFFFFF", "male", "72.1", 131), ("Yellow", "#FFFF00", "male", "70.4", 126), ("Red", "#FF0000", "female", "72.8", 128)]
        ):
            tees.append(
                courses.create_tee(
                    course.id,
                    {"name": name, "colour": colour, "gender": gender, "course_rating": Decimal(cr), "slope_rating": slope,
                     "length_unit": "yards", "sort_order": order,
                     "holes": [{"number": n, "length": 300 + 10 * n - 40 * order} for n in range(1, 19)]},
                )
            )
        golfers = GolferService(session, container, actor)
        for i in range(40):
            name = f"{FIRST[i % len(FIRST)]} {LAST[i // len(FIRST)]}"
            golfer = golfers.create({"display_name": name, "membership_number": str(1000 + i), "handicap_index": Decimal(i % 36) + Decimal("0.4")})
            golfers.add_alias(golfer.id, f"{name[0]} {name.split()[1]}")
        image = FIXTURE.read_bytes()
        template_id = uuid.uuid4()
        path = f"{container.settings.blob_container_templates}/{club.id}/{course.id}/{template_id}/reference.jpg"
        container.blobs.put_bytes(path, image, "image/jpeg")
        session.add(
            Template(
                id=template_id, club_id=club.id, course_id=course.id, version=1, status=TemplateStatus.ACTIVE,
                source=TemplateSource.MANUAL, reference_blob_path=path, reference_width=2000, reference_height=1250,
                definition=DEMO_DEFINITION, created_by_user_id=owner.id, activated_at=container.clock.now(),
            )
        )
        CompetitionService(session, container, actor).create(
            {"name": "Monthly Medal", "played_on": (container.clock.now() + timedelta(days=3)).date(), "course_id": course.id,
             "tee_ids": [tees[0].id, tees[1].id], "format": CompetitionFormat.STABLEFORD, "divisions": []}
        )
        print(f"Seeded club {club.id} (X-Club-Id) with owner@demo.test / staff@demo.test")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

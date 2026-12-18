"""Competitions, scratch/handicap leaderboards with count-back, scorecards and results CSV (API.md §9, SPEC §3.8/§3.14)."""

from __future__ import annotations

import uuid
from datetime import date
from decimal import Decimal
from typing import Any

import sqlalchemy as sa

from app.core.clock import iso, local_today
from app.core.errors import AppError, not_found
from app.db.models import (
    Club,
    Competition,
    CompetitionDivision,
    CompetitionTee,
    Course,
    Golfer,
    Round,
    Scan,
    Tee,
)
from app.domain import leaderboard as lb
from app.domain import stableford
from app.domain.enums import (
    DONE_STATUSES,
    CompetitionFormat,
    CompetitionPhase,
    CompetitionStatus,
    LeaderboardType,
    Nine,
    PlayerStatus,
    ScanStatus,
    ScoringBasis,
    WebhookEventType,
)
from app.services.approval import ApprovalService
from app.services.base import Service
from app.services.course_service import CourseService
from app.services.csv_util import render_csv
from app.services.pagination import Page, paginate
from app.services.scan_compute import ScanComputer
from app.services.usage_service import UsageService
from app.services.views import competition_summary_view, competition_view, dec, image_view
from app.services.webhook_service import WebhookService

PENDING = (ScanStatus.UPLOADED, ScanStatus.PROCESSING, ScanStatus.NEEDS_REVIEW)
RECOMPUTE_FIELDS = frozenset({"allowance_pct", "pcc", "tee_ids", "format", "holes", "nine", "scoring_basis"})
RESULTS_HEADER = [
    "position",
    "display_name",
    "membership_number",
    "division",
    "handicap_index",
    "playing_handicap",
    "gross",
    "net",
    "points",
    "par_bogey",
    "countback_last9",
    "countback_last6",
    "countback_last3",
    "countback_last1",
    "status",
]


class CompetitionService(Service):
    def get(self, competition_id: uuid.UUID | None) -> Competition:
        return self.repo(Competition).require(competition_id, "competition")

    def tee_ids(self, comp: Competition) -> list[uuid.UUID]:
        rows = self.repo(CompetitionTee).list(
            CompetitionTee.competition_id == comp.id, order_by=[CompetitionTee.sort_order, CompetitionTee.id]
        )
        return [r.tee_id for r in rows]

    def divisions(self, comp: Competition) -> list[CompetitionDivision]:
        return self.repo(CompetitionDivision).list(
            CompetitionDivision.competition_id == comp.id, order_by=[CompetitionDivision.sort_order, CompetitionDivision.id]
        )

    def entries_count(self, comp: Competition) -> int:
        return self.repo(Round).count(Round.competition_id == comp.id)

    def view(self, comp: Competition) -> dict[str, Any]:
        pending = self.repo(Scan).count(Scan.competition_id == comp.id, Scan.status.in_(PENDING))
        data = competition_view(comp, self.tee_ids(comp), self.divisions(comp), self.entries_count(comp), pending)
        data["phase"] = lb.competition_phase(comp.played_on, comp.status, self.today()).value
        return data

    def today(self) -> date:
        club = self.session.get(Club, self.club_id)
        return local_today(self.now(), club.timezone if club else "UTC")

    def summary_view(self, comp: Competition) -> dict[str, Any]:
        return competition_summary_view(comp, self.entries_count(comp))

    def list(
        self,
        status: CompetitionStatus | None,
        date_from: date | None,
        date_to: date | None,
        limit: int,
        cursor: str | None,
        *,
        phase: CompetitionPhase | None = None,
        year: int | None = None,
        q: str | None = None,
    ) -> Page[dict[str, Any]]:
        stmt = self.repo(Competition).select()
        if status is not None:
            stmt = stmt.where(Competition.status == status)
        if date_from is not None:
            stmt = stmt.where(Competition.played_on >= date_from)
        if date_to is not None:
            stmt = stmt.where(Competition.played_on <= date_to)
        if year is not None:
            stmt = stmt.where(Competition.played_on >= date(year, 1, 1), Competition.played_on <= date(year, 12, 31))
        if q:
            pattern = "%" + q.lower().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
            stmt = stmt.where(sa.func.lower(Competition.name).like(pattern, escape="\\"))
        order = [Competition.played_on.desc(), Competition.id]
        if phase is not None:
            today = self.today()
            if phase is CompetitionPhase.UPCOMING:
                stmt = stmt.where(Competition.played_on > today)
                order = [Competition.played_on.asc(), Competition.id]
            elif phase is CompetitionPhase.CURRENT:
                stmt = stmt.where(Competition.played_on <= today, Competition.status != CompetitionStatus.PUBLISHED)
            else:
                stmt = stmt.where(Competition.played_on <= today, Competition.status == CompetitionStatus.PUBLISHED)
        page = paginate(self.session, stmt.order_by(*order), limit, cursor)
        return Page([self.view(c) for c in page.items], page.next_cursor)

    # --- writes ---------------------------------------------------------------------------------

    def _validate(self, data: dict[str, Any], comp: Competition | None) -> tuple[int, Nine | None]:
        courses = self.other(CourseService)
        course_id = data.get("course_id") or (comp.course_id if comp else None)
        course = courses.get(course_id)
        tee_ids = data.get("tee_ids") if data.get("tee_ids") is not None else (self.tee_ids(comp) if comp else [])
        if not tee_ids:
            raise AppError("validation_error", details={"errors": [{"loc": ["body", "tee_ids"], "type": "too_short"}]})
        for tee_id in tee_ids:
            courses.get_tee(course.id, tee_id)
        holes = data.get("holes") or (comp.holes if comp else None) or course.holes_count
        nine = data["nine"] if "nine" in data else (comp.nine if comp else None)
        if holes not in (9, 18) or holes > course.holes_count:
            raise AppError("validation_error", details={"errors": [{"loc": ["body", "holes"], "type": "value_error"}]})
        needs_nine = holes == 9 and course.holes_count == 18
        if needs_nine != (nine is not None):
            raise AppError("validation_error", details={"errors": [{"loc": ["body", "nine"], "type": "value_error"}]})
        return holes, Nine(nine) if nine else None

    def _write_tees(self, comp: Competition, tee_ids: list[uuid.UUID]) -> None:
        self.repo(CompetitionTee).delete_where(CompetitionTee.competition_id == comp.id)
        self.session.flush()
        for order, tee_id in enumerate(dict.fromkeys(tee_ids)):
            self.repo(CompetitionTee).add(CompetitionTee(competition_id=comp.id, tee_id=tee_id, sort_order=order))

    def _write_divisions(self, comp: Competition, divisions: list[dict[str, Any]]) -> None:
        # Client ids are kept only for this competition's own divisions; anything else (another competition's or
        # another club's id) gets a fresh id instead of a primary-key clash.
        own_ids = {d.id for d in self.repo(CompetitionDivision).list(CompetitionDivision.competition_id == comp.id)}
        self.repo(CompetitionDivision).delete_where(CompetitionDivision.competition_id == comp.id)
        self.session.flush()
        used: set[uuid.UUID] = set()
        for d in divisions:
            if d["min_handicap_index"] > d["max_handicap_index"]:
                raise AppError("validation_error", details={"errors": [{"loc": ["body", "divisions"], "type": "value_error"}]})
            self.repo(CompetitionDivision).add(
                CompetitionDivision(
                    id=self._division_id(d.get("id"), own_ids, used),
                    competition_id=comp.id,
                    name=d["name"],
                    min_handicap_index=Decimal(str(d["min_handicap_index"])),
                    max_handicap_index=Decimal(str(d["max_handicap_index"])),
                    sort_order=d.get("sort_order") or 0,
                )
            )

    @staticmethod
    def _division_id(requested: uuid.UUID | None, own_ids: set[uuid.UUID], used: set[uuid.UUID]) -> uuid.UUID:
        if requested is None or requested not in own_ids or requested in used:
            requested = uuid.uuid4()
        used.add(requested)
        return requested

    def create(self, data: dict[str, Any]) -> Competition:
        holes, nine = self._validate(data, None)
        club = self.other(UsageService).club()
        comp = self.repo(Competition).add(
            Competition(
                id=uuid.uuid4(),
                name=data["name"],
                played_on=data["played_on"],
                course_id=data["course_id"],
                format=CompetitionFormat(data["format"]),
                scoring_basis=ScoringBasis(data.get("scoring_basis") or ScoringBasis.NET),
                allowance_pct=data["allowance_pct"] if data.get("allowance_pct") is not None else club.default_allowance_pct,
                holes=holes,
                nine=nine,
                pcc=data.get("pcc") or 0,
                status=CompetitionStatus.OPEN,
                created_by_user_id=self.actor.user_id,
            )
        )
        self.session.flush()
        self._write_tees(comp, data["tee_ids"])
        self._write_divisions(comp, data.get("divisions") or [])
        self.audit("competition.created", "competition", comp.id, {"name": comp.name})
        self.session.flush()
        return comp

    def update(self, competition_id: uuid.UUID, data: dict[str, Any]) -> Competition:
        comp = self.get(competition_id)
        if comp.status is CompetitionStatus.PUBLISHED:
            raise AppError("competition_not_editable")
        holes, nine = self._validate(data, comp)
        for key in ("name", "played_on", "course_id", "allowance_pct", "pcc"):
            if data.get(key) is not None:
                setattr(comp, key, data[key])
        if data.get("format") is not None:
            comp.format = CompetitionFormat(data["format"])
        if data.get("scoring_basis") is not None:
            comp.scoring_basis = ScoringBasis(data["scoring_basis"])
        comp.holes, comp.nine = holes, nine
        if data.get("tee_ids") is not None:
            self._write_tees(comp, data["tee_ids"])
        if data.get("divisions") is not None:
            self._write_divisions(comp, data["divisions"])
        self.session.flush()
        if RECOMPUTE_FIELDS & {k for k, v in data.items() if v is not None}:
            self.recompute_rounds(comp)
        self.audit("competition.updated", "competition", comp.id, {k: str(v) for k, v in data.items() if k != "divisions"})
        return comp

    def recompute_rounds(self, comp: Competition) -> None:
        computer = self.other(ScanComputer)
        approvals = self.other(ApprovalService)
        for scan in self.repo(Scan).list(Scan.competition_id == comp.id, Scan.status.in_([*DONE_STATUSES, ScanStatus.NEEDS_REVIEW])):
            computer.recompute(scan)
            if scan.status in DONE_STATUSES:
                approvals.delete_rounds(scan)
                approvals.create_rounds(scan, approvals.players(scan))
        self.session.flush()

    def delete(self, competition_id: uuid.UUID) -> None:
        comp = self.get(competition_id)
        if self.entries_count(comp):
            raise AppError("competition_has_rounds")
        self.repo(Scan).update_where({"competition_id": None}, Scan.competition_id == comp.id)
        self.repo(CompetitionTee).delete_where(CompetitionTee.competition_id == comp.id)
        self.repo(CompetitionDivision).delete_where(CompetitionDivision.competition_id == comp.id)
        self.audit("competition.deleted", "competition", comp.id, {"name": comp.name})
        self.repo(Competition).delete(comp)
        self.session.flush()

    def close(self, competition_id: uuid.UUID) -> Competition:
        comp = self.get(competition_id)
        if comp.status is CompetitionStatus.PUBLISHED:
            raise AppError("competition_not_editable")
        if comp.status is CompetitionStatus.OPEN:
            comp.status = CompetitionStatus.CLOSED
            self.audit("competition.closed", "competition", comp.id)
        self.session.flush()
        return comp

    def reopen(self, competition_id: uuid.UUID) -> Competition:
        comp = self.get(competition_id)
        if comp.status is CompetitionStatus.PUBLISHED:
            raise AppError("competition_not_editable")
        if comp.status is CompetitionStatus.CLOSED:
            comp.status = CompetitionStatus.OPEN
            self.audit("competition.updated", "competition", comp.id, {"status": "open"})
        self.session.flush()
        return comp

    def publish(self, competition_id: uuid.UUID) -> Competition:
        comp = self.get(competition_id)
        if comp.status is CompetitionStatus.PUBLISHED:
            return comp
        pending = self.repo(Scan).count(Scan.competition_id == comp.id, Scan.status.in_(PENDING))
        if pending:
            raise AppError("competition_has_pending_scans", details={"count": pending})
        comp.status = CompetitionStatus.PUBLISHED
        comp.published_at = self.now()
        self.session.flush()
        self.audit("competition.published", "competition", comp.id)
        self.other(WebhookService).emit(
            WebhookEventType.COMPETITION_PUBLISHED, {"competition": self.view(comp), "leaderboard": self.leaderboard(comp.id, None)}
        )
        return comp

    # --- leaderboard ----------------------------------------------------------------------------

    def _entries(self, comp: Competition) -> tuple[list[lb.Entry], dict[uuid.UUID, Round], dict[uuid.UUID, Golfer]]:
        rounds = self.repo(Round).list(Round.competition_id == comp.id)
        golfer_ids = {r.golfer_id for r in rounds}
        golfers = {g.id: g for g in self.repo(Golfer).list(Golfer.id.in_(golfer_ids))} if golfer_ids else {}
        courses = self.other(CourseService)
        par_cache: dict[uuid.UUID, dict[int, int]] = {}
        entries: list[lb.Entry] = []
        for r in rounds:
            if r.tee_id not in par_cache:
                par_cache[r.tee_id] = {h.number: h.par for h in courses.effective_holes(r.course_id, r.tee_id)}
            pars = par_cache[r.tee_id]
            holes = tuple(
                lb.HoleScore(
                    hole=int(h["hole"]),
                    par=pars.get(int(h["hole"]), 4),
                    gross=h.get("gross"),
                    strokes_received=int(h.get("strokes_received") or 0),
                    points=int(h.get("points") or 0),
                    par_bogey=int(h.get("par_bogey") or 0),
                    pickup=bool(h.get("pickup")),
                )
                for h in r.hole_scores or []
            )
            golfer = golfers.get(r.golfer_id)
            recorded = sum(1 for h in holes if h.gross is not None or h.pickup)
            entries.append(
                lb.Entry(
                    round_id=str(r.id),
                    display_name=golfer.display_name if golfer else "",
                    status=PlayerStatus(r.status),
                    playing_handicap=r.playing_handicap,
                    holes=holes,
                    gross_total=r.gross_total,
                    net_total=r.net_total,
                    in_progress=comp.status is CompetitionStatus.OPEN and recorded < comp.holes,
                )
            )
        return entries, {r.id: r for r in rounds}, golfers

    def leaderboard(
        self, competition_id: uuid.UUID, division_id: uuid.UUID | None, kind: LeaderboardType | None = None
    ) -> dict[str, Any]:
        comp = self.get(competition_id)
        kind = kind or lb.default_type(comp.scoring_basis)
        basis = lb.basis_for(kind)
        divisions = self.divisions(comp)
        if division_id is not None and division_id not in {d.id for d in divisions}:
            raise AppError("not_found", "Division not found", {"resource": "competition"})
        entries, rounds, golfers = self._entries(comp)
        domain_divisions = [lb.Division(str(d.id), d.min_handicap_index, d.max_handicap_index, d.sort_order) for d in divisions]
        assigned = {
            e.round_id: lb.assign_division(rounds[uuid.UUID(e.round_id)].handicap_index, domain_divisions) for e in entries
        }
        if division_id is not None:
            entries = [e for e in entries if assigned[e.round_id] == str(division_id)]
        ranked = lb.rank(entries, comp.format, basis, comp.holes, comp.nine)
        rows = []
        for row in ranked:
            rnd = rounds[uuid.UUID(row.entry.round_id)]
            golfer = golfers.get(rnd.golfer_id)
            rows.append(
                {
                    "position": row.position,
                    "position_label": row.position_label,
                    "tied": row.tied,
                    "round_id": str(rnd.id),
                    "scan_id": str(rnd.scan_id),
                    "golfer_id": str(rnd.golfer_id),
                    "display_name": golfer.display_name if golfer else "",
                    "membership_number": golfer.membership_number if golfer else None,
                    "division_id": assigned[row.entry.round_id],
                    "status": rnd.status.value,
                    "handicap_index": dec(rnd.handicap_index),
                    "playing_handicap": rnd.playing_handicap,
                    "gross": row.gross,
                    "net": row.net,
                    "points": row.points,
                    "par_bogey": row.par_bogey,
                    "countback": {k: lb.format_countback(v) for k, v in row.countback.items()},
                    "countback_decided": row.countback_decided,
                    "thru": row.thru,
                    "to_par": row.to_par,
                    "in_progress": row.entry.in_progress,
                }
            )
        return {
            "competition_id": str(comp.id),
            "format": comp.format.value,
            "scoring_basis": basis.value,
            "type": kind.value,
            "default_type": lb.default_type(comp.scoring_basis).value,
            "holes": comp.holes,
            "competition_status": comp.status.value,
            "division_id": str(division_id) if division_id else None,
            "generated_at": iso(self.now()),
            "rows": rows,
        }

    def results_csv(self, competition_id: uuid.UUID, division_id: uuid.UUID | None, kind: LeaderboardType | None = None) -> bytes:
        board = self.leaderboard(competition_id, division_id, kind)
        names = {str(d.id): d.name for d in self.divisions(self.get(competition_id))}
        rows = [
            [
                r["position_label"],
                r["display_name"],
                r["membership_number"],
                names.get(r["division_id"] or "", ""),
                r["handicap_index"],
                r["playing_handicap"],
                r["gross"],
                r["net"],
                r["points"],
                r["par_bogey"],
                r["countback"]["last9"],
                r["countback"]["last6"],
                r["countback"]["last3"],
                r["countback"]["last1"],
                r["status"],
            ]
            for r in board["rows"]
        ]
        return render_csv(RESULTS_HEADER, rows)

    # --- scorecard ------------------------------------------------------------------------------

    def scorecard(self, competition_id: uuid.UUID, round_id: uuid.UUID) -> dict[str, Any]:
        """Hole-by-hole card of one leaderboard entry (SPEC §3.14): par, SI, length, gross, net, points, strokes."""
        comp = self.get(competition_id)
        rnd = self.repo(Round).first(Round.id == round_id, Round.competition_id == comp.id)
        if rnd is None:
            raise not_found("round")
        golfer = self.repo(Golfer).get(rnd.golfer_id)
        course = self.repo(Course).get(rnd.course_id)
        tee = self.repo(Tee).get(rnd.tee_id)
        courses = self.other(CourseService)
        defs = {h.number: h for h in courses.effective_holes(rnd.course_id, rnd.tee_id)}
        lengths = {th.number: th.length for th in courses.tee_holes(rnd.tee_id)}
        scores = {int(h["hole"]): h for h in rnd.hole_scores or []}
        if scores:
            numbers = sorted(scores)
        elif rnd.holes_played == 9:
            numbers = list(range(10, 19)) if rnd.nine is Nine.BACK else list(range(1, 10))
        else:
            numbers = sorted(defs)
        holes = []
        for number in numbers:
            hole_def = defs.get(number)
            par = hole_def.par if hole_def else 4
            score = scores.get(number, {})
            gross = score.get("gross")
            strokes = int(score.get("strokes_received") or 0)
            holes.append(
                {
                    "hole": number,
                    "par": par,
                    "stroke_index": hole_def.stroke_index if hole_def else None,
                    "length": lengths.get(number) or None,
                    "gross": gross,
                    "strokes_received": strokes,
                    "net": gross - strokes if gross is not None else None,
                    "points": stableford.points(par, strokes, gross),
                    "gross_points": stableford.points(par, 0, gross),
                    "pickup": bool(score.get("pickup")),
                }
            )
        scan = self.repo(Scan).get(rnd.scan_id)
        image = None
        if scan is not None and scan.image_deleted_at is None:
            image = image_view(self.container.blobs, scan.blob_path, scan.image_width, scan.image_height, self.now(), self.container.read_ttl)
        positions = {}
        for kind in LeaderboardType:
            board = self.leaderboard(comp.id, None, kind)
            positions[kind.value] = next((r["position_label"] for r in board["rows"] if r["round_id"] == str(rnd.id)), None)
        return {
            "competition": {
                "id": str(comp.id),
                "name": comp.name,
                "played_on": comp.played_on.isoformat(),
                "format": comp.format.value,
                "scoring_basis": comp.scoring_basis.value,
                "holes": comp.holes,
                "status": comp.status.value,
            },
            "round_id": str(rnd.id),
            "scan_id": str(rnd.scan_id),
            "golfer": {
                "id": str(rnd.golfer_id),
                "display_name": golfer.display_name if golfer else "",
                "membership_number": golfer.membership_number if golfer else None,
            },
            "course": {"id": str(rnd.course_id), "name": course.name if course else ""},
            "tee": {
                "id": str(rnd.tee_id),
                "name": tee.name if tee else "",
                "colour": tee.colour if tee else None,
                "course_rating": dec(tee.course_rating) if tee else None,
                "slope_rating": tee.slope_rating if tee else None,
                "length_unit": tee.length_unit.value if tee else None,
            },
            "status": rnd.status.value,
            "handicap_index": dec(rnd.handicap_index),
            "course_handicap": rnd.course_handicap,
            "playing_handicap": rnd.playing_handicap,
            "allowance_pct": rnd.allowance_pct,
            "holes": holes,
            "totals": _scorecard_totals(holes),
            "positions": positions,
            "image": image,
            "image_deleted": scan is not None and scan.image_deleted_at is not None,
        }


def _sum(values: list[int | None]) -> int | None:
    """None when any hole lacks a value (pickup/blank), like the card's own OUT/IN boxes would."""
    return None if any(v is None for v in values) else sum(v for v in values if v is not None)


def _scorecard_totals(holes: list[dict[str, Any]]) -> dict[str, dict[str, int | None]]:
    groups = {
        "out": [h for h in holes if h["hole"] <= 9],
        "in": [h for h in holes if h["hole"] >= 10],
        "total": holes,
    }
    return {
        name: {
            "par": sum(h["par"] for h in group),
            "length": _sum([h["length"] for h in group]) if group else None,
            "gross": _sum([h["gross"] for h in group]) if group else None,
            "net": _sum([h["net"] for h in group]) if group else None,
            "points": sum(h["points"] for h in group),
            "gross_points": sum(h["gross_points"] for h in group),
            "strokes_received": sum(h["strokes_received"] for h in group),
        }
        for name, group in groups.items()
    }

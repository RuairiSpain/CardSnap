"""Rounds CSV export (API.md §10.6)."""

from __future__ import annotations

from datetime import date

from app.db.models import Competition, Course, Golfer, Round, Tee
from app.services.base import Service
from app.services.csv_util import render_csv

ROUNDS_HEADER = [
    "round_id",
    "played_on",
    "golfer_display_name",
    "membership_number",
    "course",
    "tee",
    "holes_played",
    "status",
    "handicap_index",
    "course_handicap",
    "playing_handicap",
    "gross",
    "net",
    "stableford_points",
    "adjusted_gross_score",
    "score_differential",
    "competition",
    *[f"h{i}" for i in range(1, 19)],
]


class ExportService(Service):
    def rounds_csv(self, date_from: date | None, date_to: date | None) -> bytes:
        criteria = []
        if date_from is not None:
            criteria.append(Round.played_on >= date_from)
        if date_to is not None:
            criteria.append(Round.played_on <= date_to)
        rounds = self.repo(Round).list(*criteria, order_by=[Round.played_on, Round.id])
        golfers = {g.id: g for g in self.repo(Golfer).list()}
        courses = {c.id: c.name for c in self.repo(Course).list()}
        tees = {t.id: t.name for t in self.repo(Tee).list()}
        comps = {c.id: c.name for c in self.repo(Competition).list()}
        rows = []
        for r in rounds:
            golfer = golfers[r.golfer_id]
            gross_by_hole = {int(h["hole"]): h.get("gross") for h in r.hole_scores or []}
            rows.append(
                [
                    r.id,
                    r.played_on.isoformat(),
                    golfer.display_name,
                    golfer.membership_number,
                    courses.get(r.course_id),
                    tees.get(r.tee_id),
                    r.holes_played,
                    r.status.value,
                    r.handicap_index,
                    r.course_handicap,
                    r.playing_handicap,
                    r.gross_total,
                    r.net_total,
                    r.stableford_points,
                    r.adjusted_gross_score,
                    r.score_differential,
                    comps.get(r.competition_id) if r.competition_id else None,
                    *[gross_by_hole.get(i) for i in range(1, 19)],
                ]
            )
        return render_csv(ROUNDS_HEADER, rows)

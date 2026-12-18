"""Golfers, aliases, handicap history, rounds, GDPR export/erase and CSV import (API.md §7, SPEC §3.7)."""

from __future__ import annotations

import csv
import io
import uuid
from datetime import date
from decimal import Decimal, InvalidOperation
from typing import Any

import sqlalchemy as sa

from app.core.clock import iso, local_today
from app.core.errors import AppError
from app.db.models import (
    AuditLog,
    Correction,
    Course,
    Golfer,
    GolferAlias,
    HandicapHistory,
    Round,
    Scan,
    ScanCell,
    ScanPlayer,
    Tee,
    WebhookDelivery,
)
from app.domain import name_match, redaction
from app.domain.enums import AliasSource, CellKind, Gender, HandicapHistorySource
from app.domain.name_match import Candidate, GolferEntry
from app.services.base import Service
from app.services.pagination import Page, paginate
from app.services.usage_service import UsageService
from app.services.views import golfer_view, history_view, round_view

IMPORT_MAX_BYTES = 2 * 1024 * 1024
IMPORT_HEADER = ["display_name", "first_name", "last_name", "membership_number", "gender", "handicap_index", "email", "aliases"]
ERASED_NAME = redaction.ERASED_NAME


def parse_hi(raw: str) -> Decimal | None:
    """'+2.3' -> -2.3; validates the -10.0..54.0 range."""
    text = raw.strip()
    if not text:
        return None
    negative = text.startswith("+")
    try:
        value = Decimal(text.lstrip("+"))
    except InvalidOperation as exc:
        raise ValueError("handicap_invalid") from exc
    value = -value if negative else value
    if not Decimal("-10.0") <= value <= Decimal("54.0") or value != value.quantize(Decimal("0.1")):
        raise ValueError("handicap_invalid")
    return value


class GolferService(Service):
    # --- loading & matching ----------------------------------------------------------------------

    def get(self, golfer_id: uuid.UUID | None) -> Golfer:
        return self.repo(Golfer).require(golfer_id, "golfer")

    def aliases(self, golfer_id: uuid.UUID) -> list[GolferAlias]:
        return self.repo(GolferAlias).list(GolferAlias.golfer_id == golfer_id, order_by=[GolferAlias.created_at, GolferAlias.id])

    def view(self, golfer: Golfer, with_aliases: bool = True) -> dict[str, Any]:
        return golfer_view(golfer, self.aliases(golfer.id) if with_aliases else ())

    def entries(self) -> list[GolferEntry]:
        golfers = self.repo(Golfer).list(Golfer.active.is_(True), Golfer.erased_at.is_(None))
        aliases: dict[uuid.UUID, list[str]] = {}
        for alias in self.repo(GolferAlias).list():
            aliases.setdefault(alias.golfer_id, []).append(alias.alias)
        return [
            GolferEntry(str(g.id), g.display_name, tuple(aliases.get(g.id, [])), g.membership_number, g.handicap_index)
            for g in golfers
        ]

    def candidates(self, name: str, limit: int = 5, entries: list[GolferEntry] | None = None) -> list[Candidate]:
        return name_match.match(name, entries if entries is not None else self.entries(), limit)

    def match(self, name: str, limit: int) -> list[dict[str, Any]]:
        return [
            {
                "golfer_id": c.golfer_id,
                "display_name": c.display_name,
                "membership_number": c.membership_number,
                "handicap_index": float(c.handicap_index) if isinstance(c.handicap_index, Decimal) else None,
                "score": c.score,
            }
            for c in self.candidates(name, limit)
        ]

    # --- CRUD -----------------------------------------------------------------------------------

    def list(self, q: str | None, active: bool | None, limit: int, cursor: str | None) -> Page[Golfer]:
        stmt = self.repo(Golfer).select()
        if active is not None:
            stmt = stmt.where(Golfer.active.is_(active))
        if q:
            normalized = name_match.normalize(q)
            by_number = Golfer.membership_number == q.strip()
            stmt = stmt.where(sa.or_(Golfer.normalized_name.like(f"%{normalized}%"), by_number) if normalized else by_number)
        stmt = stmt.order_by(Golfer.display_name, Golfer.id)
        return paginate(self.session, stmt, limit, cursor)

    def _check_membership_number(self, number: str | None, exclude: uuid.UUID | None = None) -> None:
        if not number:
            return
        criteria = [Golfer.membership_number == number]
        if exclude is not None:
            criteria.append(Golfer.id != exclude)
        if self.repo(Golfer).count(*criteria):
            raise AppError("membership_number_taken")

    def today(self) -> date:
        return local_today(self.now(), self.other(UsageService).club().timezone)

    def create(self, data: dict[str, Any], history_source: HandicapHistorySource = HandicapHistorySource.MANUAL) -> Golfer:
        self._check_membership_number(data.get("membership_number"))
        golfer = self.repo(Golfer).add(
            Golfer(
                id=uuid.uuid4(),
                display_name=data["display_name"],
                normalized_name=name_match.normalize(data["display_name"]),
                first_name=data.get("first_name"),
                last_name=data.get("last_name"),
                membership_number=data.get("membership_number"),
                gender=data.get("gender") or Gender.UNSPECIFIED,
                home_club_name=data.get("home_club_name"),
                email=data.get("email"),
                active=True,
            )
        )
        self.session.flush()
        if data.get("handicap_index") is not None:
            self.add_history(golfer, Decimal(str(data["handicap_index"])), self.today(), None, history_source)
        self.audit("golfer.created", "golfer", golfer.id, {"display_name": golfer.display_name})
        return golfer

    def _require_not_erased(self, golfer: Golfer) -> None:
        if golfer.erased_at is not None:
            raise AppError("golfer_erased")

    def update(self, golfer_id: uuid.UUID, data: dict[str, Any]) -> Golfer:
        golfer = self.get(golfer_id)
        self._require_not_erased(golfer)
        if "membership_number" in data:
            self._check_membership_number(data["membership_number"], exclude=golfer.id)
        for key, value in data.items():
            if key == "display_name" and value is not None:
                golfer.display_name = value
                golfer.normalized_name = name_match.normalize(value)
            elif key == "active" and value is not None:
                golfer.active = value
            elif key == "gender":
                golfer.gender = value or Gender.UNSPECIFIED
            elif key != "display_name":
                setattr(golfer, key, value)
        self.audit("golfer.updated", "golfer", golfer.id, {k: str(v) for k, v in data.items()})
        self.session.flush()
        return golfer

    def add_alias(self, golfer_id: uuid.UUID, alias: str, source: AliasSource = AliasSource.MANUAL) -> GolferAlias:
        golfer = self.get(golfer_id)
        self._require_not_erased(golfer)
        normalized = name_match.normalize(alias)
        if self.repo(GolferAlias).first(GolferAlias.golfer_id == golfer.id, GolferAlias.normalized_alias == normalized):
            raise AppError("alias_exists")
        entry = self.repo(GolferAlias).add(
            GolferAlias(
                golfer_id=golfer.id,
                alias=alias.strip(),
                normalized_alias=normalized,
                source=source,
                created_by_user_id=self.actor.user_id,
            )
        )
        self.session.flush()
        return entry

    def learn_alias(self, golfer: Golfer, name_text: str | None) -> None:
        """FR-5.7: store the card name as a learned alias when it differs from the known names."""
        if not name_text or golfer.erased_at is not None:
            return
        normalized = name_match.normalize(name_text)
        known = {golfer.normalized_name, *(a.normalized_alias for a in self.aliases(golfer.id))}
        if not normalized or normalized in known:
            return
        self.repo(GolferAlias).add(
            GolferAlias(golfer_id=golfer.id, alias=name_text[:120], normalized_alias=normalized, source=AliasSource.LEARNED)
        )
        self.session.flush()

    def delete_alias(self, golfer_id: uuid.UUID, alias_id: uuid.UUID) -> None:
        golfer = self.get(golfer_id)
        alias = self.repo(GolferAlias).get(alias_id)
        if alias is None or alias.golfer_id != golfer.id:
            raise AppError("not_found", "Alias not found", {"resource": "golfer"})
        self.repo(GolferAlias).delete(alias)
        self.audit("golfer.updated", "golfer", golfer.id, {"alias_deleted": alias.alias})
        self.session.flush()

    # --- handicap history -----------------------------------------------------------------------

    def history(self, golfer_id: uuid.UUID) -> list[dict[str, Any]]:
        golfer = self.get(golfer_id)
        rows = self.repo(HandicapHistory).list(
            HandicapHistory.golfer_id == golfer.id,
            order_by=[HandicapHistory.effective_date.desc(), HandicapHistory.created_at.desc(), HandicapHistory.id],
        )
        return [history_view(r) for r in rows]

    def add_history(
        self,
        golfer: Golfer,
        handicap_index: Decimal,
        effective_date: date,
        note: str | None,
        source: HandicapHistorySource = HandicapHistorySource.MANUAL,
    ) -> HandicapHistory:
        self._require_not_erased(golfer)
        entry = self.repo(HandicapHistory).add(
            HandicapHistory(
                golfer_id=golfer.id,
                handicap_index=handicap_index,
                effective_date=effective_date,
                source=source,
                note=note,
                created_by_user_id=self.actor.user_id,
            )
        )
        self.session.flush()
        self.refresh_current_hi(golfer)
        return entry

    def refresh_current_hi(self, golfer: Golfer) -> None:
        """FR-6.2: current HI = latest history entry with effective_date <= today."""
        today = self.today()
        rows = self.repo(HandicapHistory).list(HandicapHistory.golfer_id == golfer.id, HandicapHistory.effective_date <= today)
        if rows:
            golfer.handicap_index = max(rows, key=lambda r: (r.effective_date, r.created_at)).handicap_index
        self.session.flush()

    # --- rounds / GDPR --------------------------------------------------------------------------

    def round_views(self, rounds: list[Round]) -> list[dict[str, Any]]:
        golfers = {g.id: g for g in self.repo(Golfer).list(Golfer.id.in_({r.golfer_id for r in rounds}))} if rounds else {}
        courses = {c.id: c for c in self.repo(Course).list(Course.id.in_({r.course_id for r in rounds}))} if rounds else {}
        tees = {t.id: t for t in self.repo(Tee).list(Tee.id.in_({r.tee_id for r in rounds}))} if rounds else {}
        return [
            round_view(
                r,
                golfer_name=golfers[r.golfer_id].display_name,
                course_name=courses[r.course_id].name,
                tee_name=tees[r.tee_id].name,
            )
            for r in rounds
        ]

    def rounds(self, golfer_id: uuid.UUID, limit: int, cursor: str | None) -> Page[dict[str, Any]]:
        golfer = self.get(golfer_id)
        stmt = self.repo(Round).where(Round.golfer_id == golfer.id).order_by(Round.played_on.desc(), Round.id)
        page = paginate(self.session, stmt, limit, cursor)
        return Page(self.round_views(page.items), page.next_cursor)

    def export(self, golfer_id: uuid.UUID) -> dict[str, Any]:
        golfer = self.get(golfer_id)
        rounds = self.repo(Round).list(Round.golfer_id == golfer.id, order_by=[Round.played_on.desc(), Round.id])
        players = self.repo(ScanPlayer).list(ScanPlayer.golfer_id == golfer.id)
        scans = {s.id: s for s in self.repo(Scan).list(Scan.id.in_({p.scan_id for p in players}))} if players else {}
        self.audit("golfer.exported", "golfer", golfer.id)
        return {
            "golfer": self.view(golfer),
            "handicap_history": self.history(golfer.id),
            "rounds": self.round_views(rounds),
            "scans": [
                {
                    "scan_id": str(p.scan_id),
                    "played_on": scans[p.scan_id].played_on.isoformat() if scans[p.scan_id].played_on else None,
                    "position": p.position,
                }
                for p in sorted(players, key=lambda p: (str(p.scan_id), p.position))
            ],
            "exported_at": iso(self.now()),
        }

    def erase(self, golfer_id: uuid.UUID) -> Golfer:
        """FR-6.5: irreversible anonymisation; rounds are kept (with the anonymised name) for leaderboard consistency.

        Clears the golfer record, aliases, handicap history, the names read from cards (scan players, name cells and
        their corrections), candidate lists naming the golfer, the scan images, stored webhook payloads and the audit
        data of the golfer.
        """
        golfer = self.get(golfer_id)
        if golfer.erased_at is not None:
            return golfer
        gid = str(golfer.id)
        golfer.display_name = ERASED_NAME
        golfer.normalized_name = name_match.normalize(ERASED_NAME)
        golfer.first_name = golfer.last_name = golfer.membership_number = golfer.email = golfer.home_club_name = None
        golfer.handicap_index = None
        golfer.active = False
        golfer.erased_at = self.now()
        self.repo(GolferAlias).delete_where(GolferAlias.golfer_id == golfer.id)
        self.repo(HandicapHistory).delete_where(HandicapHistory.golfer_id == golfer.id)
        players = self.repo(ScanPlayer).list(ScanPlayer.golfer_id == golfer.id)
        for player in players:
            player.name_text = None
            player.golfer_candidates = []
            name_cells = self.repo(ScanCell).list(
                ScanCell.scan_id == player.scan_id, ScanCell.player_position == player.position, ScanCell.kind == CellKind.NAME
            )
            for cell in name_cells:
                cell.value = cell.original_value = ""
                cell.ocr_value = cell.vision_value = None
            for correction in self.repo(Correction).list(Correction.cell_id.in_([c.id for c in name_cells])):
                correction.previous_value = correction.new_value = correction.original_value = ""
                correction.ocr_value = correction.vision_value = None
        self._scrub_json_mentions(gid)
        scan_ids = {p.scan_id for p in players}
        for scan in self.repo(Scan).list(Scan.id.in_(scan_ids)) if scan_ids else []:
            self.container.blobs.delete(scan.blob_path)
            if scan.extraction_blob_path:
                self.container.blobs.delete(scan.extraction_blob_path)
            scan.image_deleted_at = scan.image_deleted_at or self.now()
        self.repo(AuditLog).update_where({"data": {"redacted": True}}, AuditLog.entity_type == "golfer", AuditLog.entity_id == golfer.id)
        self.audit("golfer.erased", "golfer", golfer.id)
        self.session.flush()
        return golfer

    def _scrub_json_mentions(self, gid: str) -> None:
        """Other players' candidate lists and stored webhook payloads that embed the golfer's name."""
        mentions = sa.cast(ScanPlayer.golfer_candidates, sa.UnicodeText).contains(gid)
        for player in self.repo(ScanPlayer).list(mentions):
            player.golfer_candidates = [c for c in player.golfer_candidates or [] if str(c.get("golfer_id")) != gid]
        for delivery in self.repo(WebhookDelivery).list(sa.cast(WebhookDelivery.payload, sa.UnicodeText).contains(gid)):
            delivery.payload = redaction.scrub_golfer(delivery.payload, gid)[0]

    # --- CSV import -----------------------------------------------------------------------------

    def import_csv(self, content: bytes) -> dict[str, Any]:
        if len(content) > IMPORT_MAX_BYTES:
            raise AppError("payload_too_large", "CSV larger than 2 MB", {"max_bytes": IMPORT_MAX_BYTES})
        try:
            text = content.decode("utf-8-sig")
        except UnicodeDecodeError as exc:
            raise AppError("validation_error", "CSV must be UTF-8", {"errors": [{"loc": ["body", "file"], "type": "encoding"}]}) from exc
        reader = csv.DictReader(io.StringIO(text))
        if reader.fieldnames is None or "display_name" not in reader.fieldnames:
            raise AppError("validation_error", "Missing header", {"errors": [{"loc": ["body", "file"], "type": "header"}]})
        created = updated = 0
        errors: list[dict[str, Any]] = []
        seen: set[str] = set()
        for line, row in enumerate(reader, start=2):
            code, outcome = self._import_row(row, seen)
            if code:
                errors.append({"line": line, "code": code})
            elif outcome == "created":
                created += 1
            else:
                updated += 1
        self.audit("golfer.imported", "golfer", None, {"created": created, "updated": updated, "errors": len(errors)})
        self.session.flush()
        return {"created": created, "updated": updated, "errors": errors}

    def _import_row(self, row: dict[str, str | None], seen: set[str]) -> tuple[str | None, str]:
        name = (row.get("display_name") or "").strip()
        if not name:
            return "display_name_missing", ""
        number = (row.get("membership_number") or "").strip() or None
        key = f"m:{number}" if number else f"n:{name_match.normalize(name)}"
        if key in seen:
            return "duplicate_in_file", ""
        seen.add(key)
        try:
            hi = parse_hi(row.get("handicap_index") or "")
        except ValueError:
            return "handicap_invalid", ""
        gender_raw = (row.get("gender") or "").strip().lower() or Gender.UNSPECIFIED.value
        if gender_raw not in {g.value for g in Gender}:
            return "gender_invalid", ""
        data: dict[str, Any] = {
            "display_name": name,
            "first_name": (row.get("first_name") or "").strip() or None,
            "last_name": (row.get("last_name") or "").strip() or None,
            "membership_number": number,
            "gender": Gender(gender_raw),
            "email": (row.get("email") or "").strip() or None,
        }
        existing = (
            self.repo(Golfer).first(Golfer.membership_number == number)
            if number
            else self.repo(Golfer).first(Golfer.normalized_name == name_match.normalize(name), Golfer.erased_at.is_(None))
        )
        if existing is None:
            golfer = self.create({**data, "handicap_index": hi}, HandicapHistorySource.IMPORT)
            outcome = "created"
        else:
            golfer = existing
            for k, v in data.items():
                setattr(golfer, k, v)
            golfer.normalized_name = name_match.normalize(name)
            if hi is not None and hi != golfer.handicap_index:
                self.add_history(golfer, hi, self.today(), "import", HandicapHistorySource.IMPORT)
            outcome = "updated"
        for alias in filter(None, (a.strip() for a in (row.get("aliases") or "").split("|"))):
            normalized = name_match.normalize(alias)
            if not self.repo(GolferAlias).first(GolferAlias.golfer_id == golfer.id, GolferAlias.normalized_alias == normalized):
                self.add_alias(golfer.id, alias, AliasSource.IMPORT)
        return None, outcome

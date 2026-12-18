"""Platform owner dashboard: KPIs, time series and the Global -> Region -> Country -> Club drill-down (ADR-0027).

Daily per-club statistics come from `platform_daily_stats`, written by the nightly rollup timer for completed UTC
days (a row with club_id NULL marks a day as rolled up). Days without a marker - always today, and any day the timer
missed - are computed live with grouped SQL, so the numbers are complete either way and the rollup is only a speed-up.

Attribution: `scans_created` counts scans by creation day; approvals, auto-approvals and cell statistics count by the
approval day of the scan; feedback by submission day. All days are UTC.
"""

from __future__ import annotations

import uuid
from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, time, timedelta
from typing import Any

import sqlalchemy as sa
from sqlalchemy.orm import Session, aliased

from app.core.clock import iso
from app.core.container import Container
from app.core.errors import AppError
from app.db.models import (
    Club,
    Competition,
    Feedback,
    Golfer,
    Membership,
    PlatformDailyStat,
    Scan,
    ScanCell,
    Subscription,
    UsageEvent,
)
from app.domain import platform_metrics as pm
from app.domain import pricing, regions
from app.domain.enums import (
    DONE_STATUSES,
    OPEN_FEEDBACK_STATUSES,
    BillingInterval,
    Currency,
    Granularity,
    PlanCode,
    ScanStatus,
    SubscriptionStatus,
)
from app.domain.platform_metrics import DailyStats, Lifecycle
from app.domain.regions import Region
from app.domain.usage import TRIAL_PERIOD, period_of
from app.services.base import Actor
from app.services.feedback_service import admin_feedback_view
from app.services.usage_service import UsageService

TOP_CLUBS = 10
CLUB_FEEDBACK_LIMIT = 20
ROLLUP_DAYS_BACK = 3
_METRICS = [f for f in DailyStats.__dataclass_fields__]


@dataclass(frozen=True)
class Scope:
    region: Region | None = None
    country: str | None = None
    club_id: uuid.UUID | None = None

    def criteria(self) -> list[sa.ColumnElement[bool]]:
        criteria: list[sa.ColumnElement[bool]] = []
        if self.region is Region.OTHER:
            criteria.append(sa.func.upper(Club.country).not_in(list(regions.COUNTRY_REGION)))
        elif self.region is not None:
            criteria.append(sa.func.upper(Club.country).in_(list(regions.countries_in(self.region))))
        if self.country:
            criteria.append(sa.func.upper(Club.country) == regions.normalize_country(self.country))
        if self.club_id is not None:
            criteria.append(Club.id == self.club_id)
        return criteria

    def to_dict(self) -> dict[str, Any]:
        return {
            "region": self.region.value if self.region else None,
            "country": regions.normalize_country(self.country) if self.country else None,
            "club_id": str(self.club_id) if self.club_id else None,
        }


@dataclass
class ClubInfo:
    id: uuid.UUID
    name: str
    country: str
    created_at: datetime
    deleted: bool
    plan_code: PlanCode | None
    interval: BillingInterval | None
    status: SubscriptionStatus | None
    currency: Currency | None
    trial_ends_at: datetime | None
    lifecycle: Lifecycle = field(init=False)

    def __post_init__(self) -> None:
        self.country = regions.normalize_country(self.country)
        self.lifecycle = pm.lifecycle(self.plan_code, self.status, self.deleted)

    @property
    def region(self) -> Region:
        return regions.region_of(self.country)

    @property
    def mrr_minor(self) -> int:
        if self.lifecycle is not Lifecycle.PAID or self.plan_code is None:
            return 0
        return pm.mrr_minor(self.plan_code, self.interval, self.currency)

    @property
    def mrr_eur_minor(self) -> int:
        return pm.to_eur_minor(self.mrr_minor, self.currency) if self.currency else 0


# --- SQL helpers ------------------------------------------------------------------------------


def _day(session: Session, column: Any) -> Any:
    """Calendar day of a UTC timestamp column, portable across SQLite (tests, dev) and Azure SQL."""
    if session.get_bind().dialect.name == "sqlite":
        return sa.func.date(column)
    return sa.cast(column, sa.Date)


def _as_date(value: Any) -> date:
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    return date.fromisoformat(str(value)[:10])


def _bounds(start: date, end: date) -> tuple[datetime, datetime]:
    return datetime.combine(start, time.min, UTC), datetime.combine(end + timedelta(days=1), time.min, UTC)


def _int(value: Any) -> int:
    return int(value or 0)


# --- daily statistics: rollup + live ------------------------------------------------------------


def live_daily(session: Session, start: date, end: date, scope: Scope) -> dict[tuple[uuid.UUID, date], DailyStats]:
    """Grouped (club, day) statistics straight from the source tables."""
    lo, hi = _bounds(start, end)
    out: dict[tuple[uuid.UUID, date], DailyStats] = defaultdict(DailyStats)
    where = scope.criteria()

    created_day = _day(session, Scan.created_at)
    stmt = (
        sa.select(Scan.club_id, created_day, sa.func.count())
        .join(Club, Club.id == Scan.club_id)
        .where(Scan.created_at >= lo, Scan.created_at < hi, *where)
        .group_by(Scan.club_id, created_day)
    )
    for club_id, day, n in session.execute(stmt):
        out[(club_id, _as_date(day))].scans_created += _int(n)

    approved_day = _day(session, Scan.approved_at)
    done = [Scan.approved_at >= lo, Scan.approved_at < hi, Scan.status.in_(DONE_STATUSES), *where]
    stmt = (
        sa.select(Scan.club_id, approved_day, Scan.status, sa.func.count())
        .join(Club, Club.id == Scan.club_id)
        .where(*done)
        .group_by(Scan.club_id, approved_day, Scan.status)
    )
    for club_id, day, status, n in session.execute(stmt):
        stats = out[(club_id, _as_date(day))]
        stats.scans_approved += _int(n)
        if status == ScanStatus.AUTO_APPROVED:
            stats.scans_auto_approved += _int(n)

    corrected = sa.case((ScanCell.value != ScanCell.original_value, 1), else_=0)
    stmt = (
        sa.select(Scan.club_id, approved_day, sa.func.count(ScanCell.id), sa.func.sum(corrected), sa.func.sum(ScanCell.confidence))
        .select_from(ScanCell)
        .join(Scan, Scan.id == ScanCell.scan_id)
        .join(Club, Club.id == Scan.club_id)
        .where(*done)
        .group_by(Scan.club_id, approved_day)
    )
    for club_id, day, cells, fixed, confidence in session.execute(stmt):
        stats = out[(club_id, _as_date(day))]
        stats.cells_total += _int(cells)
        stats.cells_corrected += _int(fixed)
        stats.confidence_sum += float(confidence or 0.0)

    fb_day = _day(session, Feedback.created_at)
    satisfied = sa.case((Feedback.rating >= 4, 1), else_=0)
    promoter = sa.case((Feedback.nps >= 9, 1), else_=0)
    detractor = sa.case((Feedback.nps <= 6, 1), else_=0)
    stmt = (
        sa.select(
            Feedback.club_id,
            fb_day,
            sa.func.count(Feedback.id),
            sa.func.sum(Feedback.rating),
            sa.func.sum(satisfied),
            sa.func.count(Feedback.nps),
            sa.func.sum(promoter),
            sa.func.sum(detractor),
        )
        .join(Club, Club.id == Feedback.club_id)
        .where(Feedback.created_at >= lo, Feedback.created_at < hi, *where)
        .group_by(Feedback.club_id, fb_day)
    )
    for club_id, day, n, rating_sum, happy, nps_n, promoters, detractors in session.execute(stmt):
        stats = out[(club_id, _as_date(day))]
        stats.feedback_count += _int(n)
        stats.rating_sum += _int(rating_sum)
        stats.ratings_satisfied += _int(happy)
        stats.nps_count += _int(nps_n)
        stats.nps_promoters += _int(promoters)
        stats.nps_detractors += _int(detractors)
    return dict(out)


def rolled_up_days(session: Session, start: date, end: date, today: date) -> set[date]:
    stmt = sa.select(PlatformDailyStat.day).where(
        PlatformDailyStat.club_id.is_(None), PlatformDailyStat.day >= start, PlatformDailyStat.day <= end, PlatformDailyStat.day < today
    )
    return {_as_date(d) for d in session.scalars(stmt)}


def _stored(session: Session, start: date, end: date, today: date, scope: Scope, by: str) -> dict[Any, DailyStats]:
    marker = aliased(PlatformDailyStat)
    key = PlatformDailyStat.day if by == "day" else PlatformDailyStat.club_id
    sums = [sa.func.sum(getattr(PlatformDailyStat, name)) for name in _METRICS]
    stmt = (
        sa.select(key, *sums)
        .join(Club, Club.id == PlatformDailyStat.club_id)
        .where(
            PlatformDailyStat.day >= start,
            PlatformDailyStat.day <= end,
            PlatformDailyStat.day < today,
            sa.exists().where(marker.day == PlatformDailyStat.day, marker.club_id.is_(None)),
            *scope.criteria(),
        )
        .group_by(key)
    )
    out: dict[Any, DailyStats] = {}
    for row in session.execute(stmt):
        values = {name: (float(v or 0.0) if name == "confidence_sum" else _int(v)) for name, v in zip(_METRICS, row[1:], strict=True)}
        out[_as_date(row[0]) if by == "day" else row[0]] = DailyStats(**values)  # type: ignore[arg-type]
    return out


def daily(session: Session, start: date, end: date, today: date, scope: Scope, by: str) -> dict[Any, DailyStats]:
    """Statistics summed per day (`by="day"`) or per club (`by="club"`) over [start, end]."""
    covered = rolled_up_days(session, start, end, today)
    result = _stored(session, start, end, today, scope, by) if covered else {}
    missing = [d for d in pm.days(start, end) if d not in covered]
    if missing:
        for (club_id, day), stats in live_daily(session, missing[0], missing[-1], scope).items():
            if day in covered:
                continue
            key = day if by == "day" else club_id
            result.setdefault(key, DailyStats()).add(stats)
    return result


# --- rollup timer -------------------------------------------------------------------------------


def rollup_day(session: Session, day: date, now: datetime) -> int:
    """(Re)write the rollup of one UTC day; idempotent. Returns the number of club rows written."""
    live = live_daily(session, day, day, Scope())
    session.execute(sa.delete(PlatformDailyStat).where(PlatformDailyStat.day == day))
    total = DailyStats()
    for (club_id, _day_), stats in sorted(live.items(), key=lambda kv: str(kv[0][0])):
        total.add(stats)
        session.add(PlatformDailyStat(id=uuid.uuid4(), day=day, club_id=club_id, computed_at=now, **stats.as_row()))
    session.add(PlatformDailyStat(id=uuid.uuid4(), day=day, club_id=None, computed_at=now, **total.as_row()))
    session.flush()
    return len(live)


def run_rollup(container: Container, now: datetime, days_back: int = ROLLUP_DAYS_BACK) -> list[str]:
    """Nightly: roll up the last `days_back` completed UTC days (late approvals and feedback are picked up)."""
    today = now.astimezone(UTC).date()
    done: list[str] = []
    for offset in range(days_back, 0, -1):
        day = today - timedelta(days=offset)
        with container.session() as session:
            rollup_day(session, day, now)
        done.append(day.isoformat())
    return done


# --- dashboard ------------------------------------------------------------------------------------


class PlatformDashboard:
    def __init__(self, session: Session, container: Container) -> None:
        self.session = session
        self.container = container
        self.now = container.clock.now()
        self.today = self.now.astimezone(UTC).date()

    def range(self, date_from: date | None, date_to: date | None) -> tuple[date, date]:
        try:
            return pm.resolve_range(date_from, date_to, self.today)
        except ValueError as exc:
            raise AppError("validation_error", str(exc), {"errors": [{"loc": ["query", "from"], "type": "value_error"}]}) from exc

    # --- building blocks ------------------------------------------------------------------------

    def clubs(self, scope: Scope) -> list[ClubInfo]:
        stmt = (
            sa.select(Club, Subscription)
            .outerjoin(Subscription, Subscription.club_id == Club.id)
            .where(*scope.criteria())
            .order_by(Club.name, Club.id)
        )
        return [
            ClubInfo(
                id=club.id,
                name=club.name,
                country=club.country,
                created_at=club.created_at,
                deleted=club.deleted_at is not None,
                plan_code=sub.plan_code if sub else None,
                interval=sub.interval if sub else None,
                status=sub.status if sub else None,
                currency=club.currency,
                trial_ends_at=sub.trial_ends_at if sub else None,
            )
            for club, sub in self.session.execute(stmt)
        ]

    def _grouped_count(self, model: Any, column: Any, scope: Scope, *criteria: sa.ColumnElement[bool]) -> dict[Any, int]:
        stmt = (
            sa.select(column, sa.func.count())
            .select_from(model)
            .join(Club, Club.id == model.club_id)
            .where(*scope.criteria(), *criteria)
            .group_by(column)
        )
        return {key: _int(n) for key, n in self.session.execute(stmt)}

    def members_by_club(self, scope: Scope) -> dict[uuid.UUID, int]:
        return self._grouped_count(Membership, Membership.club_id, scope)

    def staff_users(self, scope: Scope) -> int:
        stmt = sa.select(sa.func.count(sa.distinct(Membership.user_id))).join(Club, Club.id == Membership.club_id).where(*scope.criteria())
        return _int(self.session.execute(stmt).scalar_one())

    def scans_by_status(self, scope: Scope, start: date, end: date) -> dict[str, int]:
        lo, hi = _bounds(start, end)
        counts = self._grouped_count(Scan, Scan.status, scope, Scan.created_at >= lo, Scan.created_at < hi)
        return {s.value: counts.get(s, 0) for s in ScanStatus}

    def open_feedback(self, scope: Scope) -> int:
        stmt = (
            sa.select(sa.func.count())
            .select_from(Feedback)
            .join(Club, Club.id == Feedback.club_id)
            .where(Feedback.status.in_(OPEN_FEEDBACK_STATUSES), *scope.criteria())
        )
        return _int(self.session.execute(stmt).scalar_one())

    def last_activity(self, scope: Scope) -> dict[uuid.UUID, datetime]:
        stmt = sa.select(Scan.club_id, sa.func.max(Scan.created_at)).join(Club, Club.id == Scan.club_id).where(*scope.criteria())
        return {cid: last for cid, last in self.session.execute(stmt.group_by(Scan.club_id)) if last is not None}

    def usage_by_club(self, scope: Scope) -> dict[tuple[uuid.UUID, str], int]:
        periods = [period_of(self.now), TRIAL_PERIOD]
        stmt = (
            sa.select(UsageEvent.club_id, UsageEvent.period, sa.func.sum(UsageEvent.quantity))
            .join(Club, Club.id == UsageEvent.club_id)
            .where(UsageEvent.period.in_(periods), *scope.criteria())
            .group_by(UsageEvent.club_id, UsageEvent.period)
        )
        return {(cid, period): _int(n) for cid, period, n in self.session.execute(stmt)}

    # --- summary blocks -----------------------------------------------------------------------

    def _club_counts(self, clubs: list[ClubInfo], by_club_30d: dict[Any, DailyStats], start: date, end: date) -> dict[str, int]:
        lo, hi = _bounds(start, end)
        live = [c for c in clubs if c.lifecycle is not Lifecycle.CHURNED]
        return {
            "total": len(clubs),
            "active": sum(1 for c in live if by_club_30d.get(c.id, DailyStats()).scans_created > 0),
            "trial": sum(1 for c in clubs if c.lifecycle is Lifecycle.TRIAL),
            "paid": sum(1 for c in clubs if c.lifecycle is Lifecycle.PAID),
            "churned": sum(1 for c in clubs if c.lifecycle is Lifecycle.CHURNED),
            "new_in_range": sum(1 for c in clubs if lo <= c.created_at < hi),
        }

    @staticmethod
    def revenue(clubs: Iterable[ClubInfo]) -> dict[str, Any]:
        mrr: dict[str, int] = defaultdict(int)
        by_plan: dict[tuple[str, str], dict[str, int]] = {}
        for c in clubs:
            if c.mrr_minor <= 0 or c.currency is None or c.plan_code is None:
                continue
            mrr[c.currency.value] += c.mrr_minor
            bucket = by_plan.setdefault((c.plan_code.value, c.currency.value), {"clubs": 0, "mrr_minor": 0})
            bucket["clubs"] += 1
            bucket["mrr_minor"] += c.mrr_minor
        mrr_eur = sum(pm.to_eur_minor(v, Currency(k)) for k, v in mrr.items())
        return {
            "mrr": [{"currency": k, "amount_minor": v} for k, v in sorted(mrr.items())],
            "arr": [{"currency": k, "amount_minor": v * 12} for k, v in sorted(mrr.items())],
            "mrr_eur_minor": mrr_eur,
            "arr_eur_minor": mrr_eur * 12,
            "by_plan": [{"plan_code": p, "currency": cur, **v} for (p, cur), v in sorted(by_plan.items())],
        }

    @staticmethod
    def conversion(clubs: Iterable[ClubInfo], start: date, end: date) -> dict[str, Any]:
        lo, hi = _bounds(start, end)
        cohort = [c for c in clubs if lo <= c.created_at < hi]
        converted = sum(1 for c in cohort if c.plan_code not in (None, PlanCode.TRIAL))
        return {"cohort": len(cohort), "converted": converted, "rate": pm.ratio(converted, len(cohort))}

    @staticmethod
    def plan_mix(clubs: Iterable[ClubInfo]) -> list[dict[str, Any]]:
        counts: dict[str, int] = dict.fromkeys((p.value for p in PlanCode), 0)
        for c in clubs:
            if c.lifecycle is not Lifecycle.CHURNED:
                counts[(c.plan_code or PlanCode.TRIAL).value] += 1
        return [{"plan_code": k, "clubs": v} for k, v in counts.items()]

    def summary(self, scope: Scope, date_from: date | None, date_to: date | None) -> dict[str, Any]:
        start, end = self.range(date_from, date_to)
        windows = pm.card_windows(self.today)
        # Two bounded reads (the selected range, at most MAX_RANGE_DAYS, and the fixed 12-month card windows) instead
        # of one span from `from` to today, which an old `from` would stretch over decades of live grouped SQL.
        in_range = pm.total(daily(self.session, start, end, self.today, scope, "day"))
        recent = daily(self.session, windows["last_12_months"][0], self.today, self.today, scope, "day")
        last_30 = windows["last_30_days"]
        cards_30d = sum(s.scans_created for d, s in recent.items() if last_30[0] <= d <= last_30[1])
        by_club_30d = daily(self.session, last_30[0], last_30[1], self.today, scope, "club")
        clubs = self.clubs(scope)
        revenue = self.revenue(clubs)
        ai_cost_30d = pm.ai_cost_eur_minor(cards_30d)
        ai_cost_range = pm.ai_cost_eur_minor(in_range.scans_created)
        top = daily(self.session, start, end, self.today, scope, "club")
        names = {c.id: c for c in clubs}
        top_clubs = sorted(
            ((cid, s.scans_created) for cid, s in top.items() if s.scans_created and cid in names),
            key=lambda kv: (-kv[1], names[kv[0]].name.lower()),
        )[:TOP_CLUBS]
        return {
            "scope": scope.to_dict(),
            "range": {"from": start.isoformat(), "to": end.isoformat()},
            "generated_at": iso(self.now),
            "clubs": self._club_counts(clubs, by_club_30d, start, end),
            "staff_users": self.staff_users(scope),
            "cards": {
                **{name: sum(s.scans_created for d, s in recent.items() if lo <= d <= hi) for name, (lo, hi) in windows.items()},
                "in_range": in_range.scans_created,
            },
            "scans_by_status": self.scans_by_status(scope, start, end),
            "quality": in_range.quality(),
            "revenue": revenue,
            "trial_conversion": self.conversion(clubs, start, end),
            "costs": {
                "ai_cost_per_card_eur_cents": float(pm.AI_COST_PER_CARD_EUR_CENTS),
                "ai_cost_last_30_days_eur_minor": ai_cost_30d,
                "ai_cost_in_range_eur_minor": ai_cost_range,
                "gross_margin": pm.gross_margin(revenue["mrr_eur_minor"], ai_cost_30d),
            },
            "satisfaction": {**in_range.satisfaction(), "open_feedback": self.open_feedback(scope)},
            "plan_mix": self.plan_mix(clubs),
            "top_clubs": [
                {"club_id": str(cid), "name": names[cid].name, "country": names[cid].country, "cards": n} for cid, n in top_clubs
            ],
        }

    def timeseries(
        self, scope: Scope, date_from: date | None, date_to: date | None, granularity: Granularity
    ) -> dict[str, Any]:
        start, end = self.range(date_from, date_to)
        by_day = daily(self.session, start, end, self.today, scope, "day")
        cards = pm.series({d: s.scans_created for d, s in by_day.items()}, start, end, granularity)
        approved = dict(pm.series({d: s.scans_approved for d, s in by_day.items()}, start, end, granularity))
        auto = dict(pm.series({d: s.scans_auto_approved for d, s in by_day.items()}, start, end, granularity))
        feedback = dict(pm.series({d: s.feedback_count for d, s in by_day.items()}, start, end, granularity))
        new_clubs: dict[date, int] = defaultdict(int)
        for club in self.clubs(scope):
            new_clubs[club.created_at.astimezone(UTC).date()] += 1
        clubs_series = dict(pm.series(new_clubs, start, end, granularity))
        return {
            "scope": scope.to_dict(),
            "range": {"from": start.isoformat(), "to": end.isoformat()},
            "granularity": granularity.value,
            "points": [
                {
                    "period": period.isoformat(),
                    "cards": n,
                    "approved": approved[period],
                    "auto_approved": auto[period],
                    "new_clubs": clubs_series[period],
                    "feedback": feedback[period],
                }
                for period, n in cards
            ],
        }

    # --- drill-down tables ----------------------------------------------------------------------

    def _group_rows(self, clubs: list[ClubInfo], by_club: dict[Any, DailyStats], key_of: Any) -> dict[str, dict[str, Any]]:
        groups: dict[str, dict[str, Any]] = {}
        for club in clubs:
            key = key_of(club)
            group = groups.setdefault(
                key, {"clubs": 0, "trial": 0, "paid": 0, "churned": 0, "mrr_eur_minor": 0, "stats": DailyStats()}
            )
            group["clubs"] += 1
            group[club.lifecycle.value] += 1
            group["mrr_eur_minor"] += club.mrr_eur_minor
            group["stats"].add(by_club.get(club.id, DailyStats()))
        return groups

    @staticmethod
    def _row(key: str, group: dict[str, Any]) -> dict[str, Any]:
        stats: DailyStats = group["stats"]
        return {
            "key": key,
            "clubs": group["clubs"],
            "trial": group["trial"],
            "paid": group["paid"],
            "churned": group["churned"],
            "cards": stats.scans_created,
            "mrr_eur_minor": group["mrr_eur_minor"],
            **stats.quality(),
            **stats.satisfaction(),
        }

    def regions(self, date_from: date | None, date_to: date | None) -> dict[str, Any]:
        start, end = self.range(date_from, date_to)
        clubs = self.clubs(Scope())
        by_club = daily(self.session, start, end, self.today, Scope(), "club")
        groups = self._group_rows(clubs, by_club, lambda c: c.region.value)
        rows = [
            self._row(r.value, groups[r.value]) if r.value in groups else self._row(r.value, self._empty_group())
            for r in regions.REGION_ORDER
            if r is not Region.OTHER or r.value in groups
        ]
        return {"range": {"from": start.isoformat(), "to": end.isoformat()}, "rows": rows}

    @staticmethod
    def _empty_group() -> dict[str, Any]:
        return {"clubs": 0, "trial": 0, "paid": 0, "churned": 0, "mrr_eur_minor": 0, "stats": DailyStats()}

    def region(self, region: Region, date_from: date | None, date_to: date | None) -> dict[str, Any]:
        scope = Scope(region=region)
        summary = self.summary(scope, date_from, date_to)
        start, end = date.fromisoformat(summary["range"]["from"]), date.fromisoformat(summary["range"]["to"])
        clubs = self.clubs(scope)
        by_club = daily(self.session, start, end, self.today, scope, "club")
        groups = self._group_rows(clubs, by_club, lambda c: c.country)
        return {**summary, "countries": [self._row(cc, g) for cc, g in sorted(groups.items())]}

    def country(self, country: str, date_from: date | None, date_to: date | None) -> dict[str, Any]:
        cc = regions.normalize_country(country)
        if len(cc) != 2 or not cc.isalpha():
            raise AppError("validation_error", "country must be an ISO 3166-1 alpha-2 code")
        scope = Scope(country=cc)
        summary = self.summary(scope, date_from, date_to)
        start, end = date.fromisoformat(summary["range"]["from"]), date.fromisoformat(summary["range"]["to"])
        clubs = self.clubs(scope)
        by_club = daily(self.session, start, end, self.today, scope, "club")
        members = self.members_by_club(scope)
        last = self.last_activity(scope)
        usage = self.usage_by_club(scope)
        rows = []
        for c in clubs:
            stats = by_club.get(c.id, DailyStats())
            plan = pricing.PLANS[c.plan_code or PlanCode.TRIAL]
            period = TRIAL_PERIOD if plan.is_trial else period_of(self.now)
            rows.append(
                {
                    "club_id": str(c.id),
                    "name": c.name,
                    "plan_code": (c.plan_code or PlanCode.TRIAL).value,
                    "subscription_status": c.status.value if c.status else None,
                    "lifecycle": c.lifecycle.value,
                    "members": members.get(c.id, 0),
                    "cards": stats.scans_created,
                    "used_cards": usage.get((c.id, period), 0),
                    "included_cards": plan.included_cards,
                    "mrr_minor": c.mrr_minor,
                    "currency": c.currency.value if c.currency else None,
                    "last_activity_at": iso(last[c.id]) if c.id in last else None,
                    **stats.quality(),
                    **stats.satisfaction(),
                }
            )
        return {**summary, "region": regions.region_of(cc).value, "club_rows": rows}

    def club(self, club_id: uuid.UUID, date_from: date | None, date_to: date | None, granularity: Granularity) -> dict[str, Any]:
        club = self.session.get(Club, club_id)
        if club is None:
            raise AppError("club_not_found")
        scope = Scope(club_id=club.id)
        info = self.clubs(scope)[0]
        start, end = self.range(date_from, date_to)
        totals = pm.total(daily(self.session, start, end, self.today, scope, "day"))
        series = self.timeseries(scope, start, end, granularity)
        usage = UsageService(self.session, self.container, Actor.system(club.id)).summary().to_dict()
        feedback = self.session.scalars(
            sa.select(Feedback).where(Feedback.club_id == club.id).order_by(Feedback.created_at.desc(), Feedback.id).limit(CLUB_FEEDBACK_LIMIT)
        )
        last = self.last_activity(scope)
        return {
            "scope": scope.to_dict(),
            "range": {"from": start.isoformat(), "to": end.isoformat()},
            "club": {
                "id": str(club.id),
                "name": club.name,
                "country": info.country,
                "region": info.region.value,
                "timezone": club.timezone,
                "default_locale": club.default_locale.value,
                "currency": club.currency.value if club.currency else None,
                "created_at": iso(club.created_at),
                "deleted_at": iso(club.deleted_at),
            },
            "subscription": {
                "plan_code": (info.plan_code or PlanCode.TRIAL).value,
                "interval": info.interval.value if info.interval else None,
                "status": info.status.value if info.status else None,
                "lifecycle": info.lifecycle.value,
                "trial_ends_at": iso(info.trial_ends_at),
                "mrr_minor": info.mrr_minor,
            },
            "usage": usage,
            "cards_in_range": totals.scans_created,
            "series": series["points"],
            "granularity": series["granularity"],
            "scans_by_status": self.scans_by_status(scope, start, end),
            "quality": totals.quality(),
            "satisfaction": {**totals.satisfaction(), "open_feedback": self.open_feedback(scope)},
            "members_count": self.members_by_club(scope).get(club.id, 0),
            "golfers_count": _int(self.session.execute(sa.select(sa.func.count()).select_from(Golfer).where(Golfer.club_id == club.id)).scalar_one()),
            "competitions_count": _int(
                self.session.execute(sa.select(sa.func.count()).select_from(Competition).where(Competition.club_id == club.id)).scalar_one()
            ),
            "last_activity_at": iso(last[club.id]) if club.id in last else None,
            "feedback": [admin_feedback_view(item, club) for item in feedback],
        }

from datetime import date

from app.domain import platform_metrics as pm
from app.domain.enums import BillingInterval, Currency, Granularity, PlanCode, SubscriptionStatus
from app.domain.platform_metrics import DailyStats, Lifecycle
from tests.domain._helpers import raises


def test_ratio_and_nps() -> None:
    assert pm.ratio(1, 0) is None
    assert pm.ratio(1, 3) == 0.3333
    assert pm.nps(0, 0, 0) is None
    assert pm.nps(6, 2, 10) == 40
    assert pm.nps(1, 2, 3) == -33
    assert pm.is_promoter(9) and not pm.is_promoter(8)
    assert pm.is_detractor(6) and not pm.is_detractor(7)


def test_lifecycle() -> None:
    assert pm.lifecycle(PlanCode.PRO, SubscriptionStatus.ACTIVE, True) is Lifecycle.CHURNED
    assert pm.lifecycle(PlanCode.PRO, SubscriptionStatus.CANCELED, False) is Lifecycle.CHURNED
    assert pm.lifecycle(PlanCode.TRIAL, SubscriptionStatus.TRIAL_EXPIRED, False) is Lifecycle.CHURNED
    assert pm.lifecycle(PlanCode.TRIAL, SubscriptionStatus.TRIALING, False) is Lifecycle.TRIAL
    assert pm.lifecycle(None, None, False) is Lifecycle.TRIAL
    assert pm.lifecycle(PlanCode.CLUB, SubscriptionStatus.PAST_DUE, False) is Lifecycle.PAID


def test_money() -> None:
    assert pm.mrr_minor(PlanCode.PRO, BillingInterval.MONTH, Currency.EUR) == 6900
    assert pm.mrr_minor(PlanCode.PRO, None, Currency.GBP) == 5900
    assert pm.mrr_minor(PlanCode.STARTER, BillingInterval.YEAR, Currency.EUR) == 1583  # 19000 / 12
    assert pm.mrr_minor(PlanCode.TRIAL, BillingInterval.MONTH, Currency.EUR) == 0
    assert pm.mrr_minor(PlanCode.PRO, BillingInterval.MONTH, None) == 0
    assert pm.to_eur_minor(1000, Currency.GBP) == 1170
    assert pm.to_eur_minor(1000, Currency.EUR) == 1000
    assert pm.ai_cost_eur_minor(1733) == 1040
    assert pm.gross_margin(0, 5) is None
    assert pm.gross_margin(1000, 250) == 0.75


def test_ranges_and_buckets() -> None:
    today = date(2026, 5, 15)
    assert pm.resolve_range(None, None, today) == (date(2026, 4, 16), today)
    assert pm.resolve_range(date(2026, 5, 1), date(2026, 5, 2), today) == (date(2026, 5, 1), date(2026, 5, 2))
    raises(ValueError, pm.resolve_range, date(2026, 5, 3), date(2026, 5, 2), today)
    raises(ValueError, pm.resolve_range, date(2020, 1, 1), today, today)
    assert list(pm.days(date(2026, 1, 30), date(2026, 2, 1))) == [date(2026, 1, 30), date(2026, 1, 31), date(2026, 2, 1)]
    assert pm.bucket_start(today, Granularity.DAY) == today
    assert pm.bucket_start(today, Granularity.WEEK) == date(2026, 5, 11)
    assert pm.bucket_start(today, Granularity.MONTH) == date(2026, 5, 1)
    assert pm.buckets(date(2026, 4, 29), date(2026, 5, 2), Granularity.MONTH) == [date(2026, 4, 1), date(2026, 5, 1)]
    values = {date(2026, 4, 30): 2, date(2026, 5, 1): 3, date(2026, 5, 2): 4, date(2026, 6, 1): 99}
    assert pm.series(values, date(2026, 4, 29), date(2026, 5, 2), Granularity.MONTH) == [(date(2026, 4, 1), 2), (date(2026, 5, 1), 7)]
    assert pm.series({}, today, today, Granularity.DAY) == [(today, 0)]
    windows = pm.card_windows(today)
    assert windows["today"] == (today, today)
    assert windows["last_7_days"][0] == date(2026, 5, 9)
    assert windows["last_30_days"][0] == date(2026, 4, 16)
    assert windows["month_to_date"][0] == date(2026, 5, 1)
    assert windows["last_12_months"][0] == date(2025, 5, 16)


def test_daily_stats() -> None:
    empty = DailyStats()
    assert empty.is_empty
    assert empty.quality() == {"auto_approve_rate": None, "avg_confidence": None, "correction_rate": None}
    assert empty.satisfaction() == {"responses": 0, "csat_avg": None, "csat_pct": None, "nps": None, "nps_responses": 0}
    a = DailyStats(scans_created=3, scans_approved=2, scans_auto_approved=1, cells_total=10, cells_corrected=1, confidence_sum=9.0)
    b = DailyStats(feedback_count=2, rating_sum=9, ratings_satisfied=1, nps_count=2, nps_promoters=1, nps_detractors=0)
    total = pm.total({"a": a, "b": b})
    assert not total.is_empty and total.scans_created == 3 and total.feedback_count == 2
    assert total.quality() == {"auto_approve_rate": 0.5, "avg_confidence": 0.9, "correction_rate": 0.1}
    assert total.satisfaction() == {"responses": 2, "csat_avg": 4.5, "csat_pct": 0.5, "nps": 50, "nps_responses": 2}
    assert total.as_row()["confidence_sum"] == 9.0

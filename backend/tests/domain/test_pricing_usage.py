from datetime import UTC, datetime, timedelta, timezone

from app.domain import pricing, usage
from app.domain.enums import BillingInterval, Currency, PlanCode, SubscriptionStatus

NOW = datetime(2026, 5, 15, tzinfo=UTC)


def test_plans_match_pricing_doc() -> None:
    trial = pricing.PLANS[PlanCode.TRIAL]
    assert trial.included_cards == 10 and trial.trial_months == 1 and trial.max_members == 2 and trial.prices == {}
    pro = pricing.PLANS[PlanCode.PRO]
    assert pro.to_dict()["prices"]["EUR"] == {"month": 6900, "year": 69000, "overage_per_card": 5}
    assert pro.prices[Currency.GBP].amount(BillingInterval.YEAR) == 59000
    assert pro.prices[Currency.USD].amount(BillingInterval.MONTH) == 7500
    premier = pricing.PLANS[PlanCode.PREMIER].to_dict()
    assert premier["max_members"] is None and premier["webhooks_enabled"] is True
    assert pricing.PLANS[PlanCode.STARTER].prices[Currency.EUR].year == 19000
    assert pricing.PLANS[PlanCode.CLUB].prices[Currency.USD].month == 4300


def test_trial_is_one_calendar_month() -> None:
    assert pricing.trial_end(datetime(2026, 5, 15, 9, 30, tzinfo=UTC)) == datetime(2026, 6, 15, 9, 30, tzinfo=UTC)
    assert pricing.trial_end(datetime(2026, 1, 31, tzinfo=UTC)) == datetime(2026, 2, 28, tzinfo=UTC)
    assert pricing.trial_end(datetime(2028, 1, 31, tzinfo=UTC)) == datetime(2028, 2, 29, tzinfo=UTC)
    assert pricing.trial_end(datetime(2026, 12, 31, tzinfo=UTC)) == datetime(2027, 1, 31, tzinfo=UTC)
    assert pricing.add_months(datetime(2026, 11, 30, tzinfo=UTC), 3) == datetime(2027, 2, 28, tzinfo=UTC)
    assert pricing.add_months(datetime(2026, 3, 31, tzinfo=UTC), 1) == datetime(2026, 4, 30, tzinfo=UTC)
    assert pricing.PLANS[PlanCode.TRIAL].to_dict()["trial_months"] == 1
    assert pricing.PLANS[PlanCode.PRO].to_dict()["trial_months"] is None


def test_check_registration_decision_table() -> None:
    trial = pricing.PLANS[PlanCode.TRIAL]
    pro = pricing.PLANS[PlanCode.PRO]
    ends = NOW + timedelta(days=1)
    check = pricing.check_registration
    assert check(trial, SubscriptionStatus.TRIALING, 0, NOW - timedelta(seconds=1), NOW, None).error_code == "trial_expired"
    assert check(trial, SubscriptionStatus.TRIALING, 10, ends, NOW, None).error_code == "trial_limit_reached"
    assert check(trial, SubscriptionStatus.TRIAL_EXPIRED, 0, ends, NOW, None).error_code == "subscription_inactive"
    ok = check(trial, SubscriptionStatus.TRIALING, 9, None, NOW, None)
    assert ok.allowed and not ok.is_overage and ok.error_code is None
    assert check(pro, SubscriptionStatus.CANCELED, 0, None, NOW, None).error_code == "subscription_inactive"
    assert check(pro, SubscriptionStatus.ACTIVE, 6000, None, NOW, None).error_code == "monthly_cap_reached"
    assert check(pro, SubscriptionStatus.ACTIVE, 2500, None, NOW, 2500).error_code == "monthly_cap_reached"
    assert check(pro, SubscriptionStatus.PAST_DUE, 2000, None, NOW, None).is_overage
    assert not check(pro, SubscriptionStatus.ACTIVE, 1999, None, NOW, None).is_overage


def test_cap_cards() -> None:
    assert pricing.cap_cards(pricing.PLANS[PlanCode.TRIAL], 5) == 10
    assert pricing.cap_cards(pricing.PLANS[PlanCode.STARTER], None) == 750
    assert pricing.cap_cards(pricing.PLANS[PlanCode.STARTER], 300) == 300
    assert pricing.cap_cards(pricing.PLANS[PlanCode.STARTER], 9999) == 750


def test_lookup_keys() -> None:
    key = pricing.lookup_key(PlanCode.PRO, BillingInterval.MONTH, Currency.EUR)
    assert key == "cardsnap_pro_month_eur"
    assert pricing.overage_lookup_key(Currency.GBP) == "cardsnap_overage_gbp"
    assert pricing.parse_lookup_key(key) == (PlanCode.PRO, BillingInterval.MONTH, Currency.EUR)
    assert pricing.parse_lookup_key("cardsnap_premier_year_gbp") == (PlanCode.PREMIER, BillingInterval.YEAR, Currency.GBP)
    for bad in [None, "", "cardsnap_overage_eur", "other_pro_month_eur", "cardsnap_pro_week_eur", "cardsnap_trial_month_eur"]:
        assert pricing.parse_lookup_key(bad) is None, bad


def test_periods() -> None:
    assert usage.period_of(NOW) == "2026-05"
    assert usage.period_of(datetime(2026, 5, 31, 23, 30)) == "2026-05"
    tz = timezone(timedelta(hours=2))
    assert usage.period_of(datetime(2026, 6, 1, 1, 0, tzinfo=tz)) == "2026-05"
    assert usage.previous_period(datetime(2026, 1, 1, 3, tzinfo=UTC)) == "2025-12"
    assert usage.previous_period(datetime(2026, 6, 1)) == "2026-05"
    assert usage.period_for(pricing.PLANS[PlanCode.TRIAL], NOW) == "trial"
    assert usage.period_for(pricing.PLANS[PlanCode.PRO], NOW) == "2026-05"


def test_summarize() -> None:
    pro = pricing.PLANS[PlanCode.PRO]
    s = usage.summarize("2026-05", [(1, False)] * 1999 + [(1, True), (1, True), (-1, True)], pro, Currency.EUR, None)
    d = s.to_dict()
    assert d == {
        "period": "2026-05",
        "used_cards": 2000,
        "included_cards": 2000,
        "overage_cards": 1,
        "remaining_included": 0,
        "cap_cards": 6000,
        "overage_unit_amount": 5,
        "currency": "EUR",
    }
    trial = usage.summarize("trial", [(1, False), (-3, False)], pricing.PLANS[PlanCode.TRIAL], None, None)
    assert trial.to_dict()["currency"] is None and trial.overage_unit_amount is None and trial.remaining_included == 12
    no_price = usage.summarize("trial", [], pricing.PLANS[PlanCode.TRIAL], Currency.EUR, None)
    assert no_price.overage_unit_amount is None

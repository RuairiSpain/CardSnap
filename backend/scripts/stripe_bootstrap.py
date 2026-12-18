"""Create the Stripe products and prices of PRICING.md §5 idempotently (lookup keys are the identity).

    STRIPE_SECRET_KEY=sk_test_... python scripts/stripe_bootstrap.py
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import stripe  # noqa: E402

from app.domain.enums import BillingInterval, Currency  # noqa: E402
from app.domain.pricing import PAID_PLANS, PLANS, lookup_key, overage_lookup_key  # noqa: E402


def _product(client: stripe.StripeClient, name: str) -> str:
    found = client.products.search(params={"query": f"name:'{name}' AND active:'true'"})
    if found.data:
        return str(found.data[0].id)
    return str(client.products.create(params={"name": name}).id)


def _price(client: stripe.StripeClient, product: str, key: str, currency: Currency, amount: int, interval: str | None) -> None:
    if client.prices.list(params={"lookup_keys": [key], "limit": 1}).data:
        print(f"exists  {key}")
        return
    params: dict[str, object] = {
        "product": product,
        "currency": currency.value.lower(),
        "unit_amount": amount,
        "lookup_key": key,
        "tax_behavior": "exclusive",
    }
    if interval:
        params["recurring"] = {"interval": interval}
    client.prices.create(params=params)
    print(f"created {key}")


def main() -> int:
    secret = os.environ.get("STRIPE_SECRET_KEY", "")
    if not secret:
        print("STRIPE_SECRET_KEY is required", file=sys.stderr)
        return 1
    client = stripe.StripeClient(secret)
    for plan_code in PAID_PLANS:
        plan = PLANS[plan_code]
        product = _product(client, f"CardSnap {plan_code.value.capitalize()}")
        for currency, price in plan.prices.items():
            for interval in BillingInterval:
                _price(client, product, lookup_key(plan_code, interval, currency), currency, price.amount(interval), interval.value)
    overage = _product(client, "CardSnap Overage")
    for currency, per_card in ((Currency.EUR, 5), (Currency.GBP, 4), (Currency.USD, 6)):
        _price(client, overage, overage_lookup_key(currency), currency, per_card, None)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

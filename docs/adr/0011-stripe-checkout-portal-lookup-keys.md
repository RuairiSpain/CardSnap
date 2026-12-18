# ADR-0011: Stripe Checkout and Customer Portal, with prices resolved by lookup key

- Status: Accepted
- Date: 2026-12-18

## Context

We need payments in EUR, GBP and USD with tax, without building billing UI or storing price IDs per environment.

## Decision

We use Stripe Checkout (`mode=subscription`, `automatic_tax`) for the first subscription and the Customer Portal for changes and cancellation. Prices are resolved by lookup key `cardsnap_{plan}_{interval}_{currency}` and `cardsnap_overage_{currency}`, created by `scripts/stripe_bootstrap.py`. Webhooks are verified with `STRIPE_WEBHOOK_SECRET`, deduplicated in `stripe_events`, and always re-fetch the subscription before updating `subscriptions`. A club's currency is locked at first checkout.

## Consequences

No price IDs are stored in config. Test and live mode differ only by keys. Currency changes require support.

# CardSnap Golf: Pricing & Unit Economics

`backend/app/domain/pricing.py` is the single source of truth and must reproduce the tables below exactly.
`GET /api/v1/meta/plans` exposes it, and the frontend renders it. All prices **exclude VAT/sales tax**. Stripe Tax
adds tax at checkout (`STRIPE_TAX_ENABLED=true`).

## 1. Plans (final)

| Plan (`code`) | Monthly EUR | Monthly GBP | Monthly USD | Included cards / month | Members (users) | Courses | Overage | Webhooks |
|---|---|---|---|---|---|---|---|---|
| Trial (`trial`) | free | free | free | **10 total**, valid **1 calendar month** | 2 | 1 | ✗ (hard stop, 402) | ✗ |
| Starter (`starter`) | €19 | £16 | $21 | 250 | 3 | 1 | ✓ | ✗ |
| Club (`club`) | €39 | £33 | $43 | 800 | 10 | 3 | ✓ | ✗ |
| Pro (`pro`) | €69 | £59 | $75 | 2,000 | 25 | 5 | ✓ | ✓ |
| Premier (`premier`) | €129 | £109 | $139 | 5,000 | unlimited | unlimited | ✓ | ✓ |

- **Annual** = 10 × monthly (two months free): Starter €190/£160/$210, Club €390/£330/$430, Pro €690/£590/$750 and
  Premier €1,290/£1,090/$1,390. The included cards stay **per calendar month** (they are not pooled annually).
- **Overage**: €0.05, £0.04 or $0.06 per card above the monthly allowance on paid plans. It is invoiced on the 1st
  of the following month. Overage is capped at 3 × included per month (a platform safety cap), or lower if the club
  sets `monthly_card_cap`.
- **Trial**: 1 calendar month from club creation (same day and time next month, clamped to the month's last day), limited to 10 cards **in total** and 2 members (owner + 1). At 10
  cards or day 31 `POST /scans` returns `402 trial_limit_reached` / `402 trial_expired`. Read access continues.
- **What counts**: a card is counted when it is registered (`POST /scans`). Pipeline quality rejections (`quality_blur`,
  `quality_glare` and `quality_no_card`) are credited back automatically. Reprocessing never counts again, while
  manual rejects and deletes do count.
- **Proration**: none. Plan changes take effect immediately with `proration_behavior=none`. The allowance applied to
  each card is that of the plan active when it was registered (the `usage_events.plan_code`/`is_overage` snapshot).

### 1.1 Changes from the original proposal and why

| Change | Rationale |
|---|---|
| Trial stays at **10 cards** for 1 month | **Product owner decision.** A spec draft proposed raising it to 50 cards (one full competition), but the owner chose to keep 10 cards valid for 1 month: enough to try capture → validate → approve, and it keeps the free tier's AI spend negligible (about €0.06). |
| Added **member** and **course** limits | Gives the upgrade path a reason beyond card volume (multi-course resorts need Club or above). |
| **Webhooks** on Pro and Premier only | Integration is a "serious club" feature and supports the price step to Pro. |
| GBP/USD price points | Psychological price points near FX parity (EUR→GBP ×0.85, EUR→USD ×1.09, rounded to x9/x3/x1). |
| 3× overage safety cap | Bounds the AI spend from runaway or abusive uploads, and the club can raise it via support. |

The other numbers are as proposed. The **target club** (400 cards/week ≈ 1,733/month, with a summer peak of about
2,600) lands on **Pro**. Peak months add about €30 of overage, which still stays below Premier, so it's a natural fit.

## 2. Unit cost assumptions

| Cost item | Assumption | Per card |
|---|---|---|
| Document Intelligence Read (S0) | $1.50 / 1,000 pages, 1 page per card | €0.0014 |
| Azure OpenAI vision (gpt-4.1-mini, DataZone) | about 2.5K image tokens + 1.5K prompt in at $0.40/M; about 1.2K out at $1.60/M | €0.0034 |
| Auto-layout (Layout $10/1,000 pages) | only for the first scan of a new course; amortised | ≈ €0.0000 |
| Retries / reprocessing (≈ 10%) | | €0.0005 |
| Storage, queue and SQL I/O per card | | €0.0002 |
| **Total AI + variable** | **planning figure** | **≈ €0.006** |

- **Shared infra** baseline is about **€40/month** in prod while there are under 20 clubs. It covers SQL serverless
  GP_S_Gen5_2 (auto-pause, mostly idle off-hours), Flex Consumption (always-ready 0), Storage, App Insights
  ingestion (sampled), Key Vault, SWA Standard (€9) and ACS email. It scales to about €120/month at 50 clubs and
  about €400/month at 300 clubs, when the DB is kept warm during the day.
- **Stripe** (blended) is 1.5–2.5% plus €0.25 per card payment, plus 0.7% for Stripe Billing. The model below uses
  **2.7% + €0.25 per invoice**.
- **Infra allocation per club**: €4.00 in the early stage (€40 across 10 clubs) and €1.50 at scale (≥ 80 clubs).

## 3. Margin per plan (monthly billing, worst case = full allowance used)

`margin = price − AI(cards × €0.006) − Stripe(2.7% × price + €0.25) − infra allocation`

**Early stage** (infra €4.00/club):

| Plan | Price | Cards | AI cost | Stripe | Infra | Total cost | Margin | Margin % |
|---|---|---|---|---|---|---|---|---|
| Starter | €19 | 250 | €1.50 | €0.76 | €4.00 | €6.26 | €12.74 | 67.0% |
| Club | €39 | 800 | €4.80 | €1.30 | €4.00 | €10.10 | €28.90 | 74.1% |
| Pro | €69 | 2,000 | €12.00 | €2.11 | €4.00 | €18.11 | €50.89 | 73.7% |
| Premier | €129 | 5,000 | €30.00 | €3.73 | €4.00 | €37.73 | €91.27 | 70.7% |

**At scale** (infra €1.50/club):

| Plan | Total cost | Margin | Margin % |
|---|---|---|---|
| Starter | €3.76 | €15.24 | 80.2% |
| Club | €7.60 | €31.40 | 80.5% |
| Pro | €15.61 | €53.39 | 77.4% |
| Premier | €35.23 | €93.77 | 72.7% |

**Annual billing** (10× price, 12 months of full allowance, one Stripe charge, infra €1.50 × 12):

| Plan | Price/yr | AI/yr | Stripe | Infra | Margin | Margin % |
|---|---|---|---|---|---|---|
| Starter | €190 | €18.00 | €5.38 | €18.00 | €148.62 | 78.2% |
| Club | €390 | €57.60 | €10.78 | €18.00 | €303.62 | 77.9% |
| Pro | €690 | €144.00 | €18.88 | €18.00 | €509.12 | 73.8% |
| Premier | €1,290 | €360.00 | €35.08 | €18.00 | €876.92 | 68.0% |

**Overage**: €0.05 − €0.006 − 2.7% gives **€0.0427 per card (85.3%)**. The fixed Stripe fee is ignored because the
invoice is usually combined.

**Target club** (Pro, 1,733 cards, at scale) has a margin of €54.99 (79.7%). In a peak month (2,600 cards, which is
600 overage), revenue is €99 and the margin is €78.98 (79.8%).

### 3.1 Sensitivity: AI cost 4× higher (€0.024/card, e.g. gpt-4o instead of mini)

| Plan | Margin (at-scale infra) | Margin % |
|---|---|---|
| Starter | €10.74 | 56.5% |
| Club | €17.00 | 43.6% |
| Pro | €17.39 | 25.2% |
| Premier | €3.77 | 2.9% |

Overage at €0.024 per card would earn €0.0247 per card (49.3%).

**Decision**: the default deployment is **gpt-4.1-mini**, and the larger model is not used for every card. The
evaluation script (`backend/scripts/evaluate.py`) must show at least 98.5% cell accuracy after merge on the labelled
set. Otherwise, a per-cell **escalation** pass is allowed: re-reading only red cells with a larger deployment, with a
budget of at most 15% of cards. Premier pricing must be revisited if the blended AI cost exceeds €0.012/card. A
monthly cost-per-card KPI on the platform dashboard raises an alert above €0.010.

Real usage is usually 60–80% of the allowance, so actual margins are higher than the worst case shown.

## 4. Break-even

- Infra plus tooling (about €40 Azure, €25 GitHub/monitoring/email) is about €65/month. That is covered by 3 Club
  plans or 2 Pro plans.
- At 50 paying clubs with a mix of 30% Starter, 40% Club, 25% Pro and 5% Premier, MRR is about €2,250. Costs are
  about €434: AI at 70% allowance utilisation is €240, Stripe €73 and infra €120. That gives a contribution margin of
  about 81% before support and people costs.

## 5. Stripe configuration (created by `backend/scripts/stripe_bootstrap.py`)

- Products: `CardSnap Starter`, `CardSnap Club`, `CardSnap Pro`, `CardSnap Premier` and `CardSnap Overage`.
- Recurring prices use the lookup key **`cardsnap_{plan}_{interval}_{currency}`**, with lowercase currency, for
  example `cardsnap_pro_month_eur` or `cardsnap_premier_year_gbp`. That is 4 plans × 2 intervals × 3 currencies =
  24 prices, with `tax_behavior=exclusive`.
- Overage one-off prices use the lookup key **`cardsnap_overage_{currency}`** with unit amount 5 (EUR), 4 (GBP) or
  6 (USD) minor units.
- Checkout: `mode=subscription`, `client_reference_id=<club_id>`, `metadata.club_id`, `subscription_data.metadata.club_id`,
  `automatic_tax.enabled`, `allow_promotion_codes=true` and `customer_update.address=auto`.
- Customer Portal: plan switching among the 4 plans × 2 intervals in the club currency, cancellation at period end,
  and payment method and invoice history.
- Overage invoicing (`monthly_overage` timer, 1st of the month at 03:00 UTC): for each club with
  `usage_months.overage_cards > 0` for the previous period and `overage_invoiced_at IS NULL`, the timer creates an
  `InvoiceItem(customer, price=lookup(cardsnap_overage_{cur}), quantity=n, description="Overage cards YYYY-MM")`.
  It then creates `Invoice(customer, auto_advance=true, pending_invoice_items_behavior="include")` and finalises it,
  with idempotency key `overage-{club_id}-{period}`. Finally it stores `stripe_invoice_id` and `overage_invoiced_at`.

## 6. `pricing.py` reference (minor units)

```python
PLANS = {
  "trial":   Plan("trial",   included_cards=10,   max_members=2,    max_courses=1,    overage_allowed=False, webhooks_enabled=False, trial_months=1, prices={}),
  "starter": Plan("starter", included_cards=250,  max_members=3,    max_courses=1,    overage_allowed=True,  webhooks_enabled=False, trial_months=None,
                  prices={"EUR": {"month": 1900, "year": 19000, "overage_per_card": 5},
                          "GBP": {"month": 1600, "year": 16000, "overage_per_card": 4},
                          "USD": {"month": 2100, "year": 21000, "overage_per_card": 6}}),
  "club":    Plan("club",    included_cards=800,  max_members=10,   max_courses=3,    ..., EUR 3900/39000, GBP 3300/33000, USD 4300/43000),
  "pro":     Plan("pro",     included_cards=2000, max_members=25,   max_courses=5,    webhooks_enabled=True, EUR 6900/69000, GBP 5900/59000, USD 7500/75000),
  "premier": Plan("premier", included_cards=5000, max_members=None, max_courses=None, webhooks_enabled=True, EUR 12900/129000, GBP 10900/109000, USD 13900/139000),
}
OVERAGE_CAP_MULTIPLIER = 3
```

`check_registration` decision table:

| Condition (evaluated in order) | Result |
|---|---|
| plan=trial and now > trial_ends_at | 402 `trial_expired` |
| plan=trial and used ≥ 10 | 402 `trial_limit_reached` |
| status ∈ {canceled, unpaid, incomplete, incomplete_expired, trial_expired} | 402 `subscription_inactive` |
| paid plan and used ≥ min(cap or ∞, 3 × included) | 402 `monthly_cap_reached` |
| paid plan and used ≥ included | allowed, `is_overage=true` |
| otherwise | allowed, `is_overage=false` |

`past_due` is still allowed, because Stripe is retrying the payment. The UI shows a banner.

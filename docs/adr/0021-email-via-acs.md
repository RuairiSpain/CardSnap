# ADR-0021: Transactional email through Azure Communication Services

- Status: Accepted
- Date: 2026-12-18

## Context

Invites need email, and we want managed identity and no third-party SMTP credentials.

## Decision

The `EmailSender` port has the adapters `email_acs` (Azure Communication Services Email with an Azure-managed domain in dev/test and a custom domain in prod, authenticated by MI) and `email_console` (local). Templates are simple localized HTML and text in `app/core/email_templates.py` for the 8 locales.

## Consequences

One more Azure resource. The custom domain needs DNS verification (an ops runbook step).

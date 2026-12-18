# Security policy

## Reporting a vulnerability

Please **do not open a public GitHub issue** for security problems.

- Use GitHub's private vulnerability reporting ("Security" tab → "Report a vulnerability"), or
- e-mail **security@cardsnap.golf** (PGP on request).

Include what you found, how to reproduce it, the affected environment (URL, app version from `/api/v1/health`) and
the impact you expect. Please do not access other clubs' data, degrade the service, or run automated scanners against
production; a test club on the `test` environment is available on request.

We acknowledge reports within **3 working days**, give a first assessment within **10 working days** and keep you
updated until the fix is released. We will credit you in the release notes unless you prefer otherwise. We do not take
legal action against good-faith research that follows this policy.

## Supported versions

Only the currently deployed `main` branch (dev → test → prod) receives security fixes.

## Scope

In scope: the CardSnap Golf API (`/api/v1/*`), the PWA, the Azure infrastructure defined in `infra/`, and the CI/CD
workflows in `.github/`. Out of scope: Stripe, Microsoft Entra and Azure platform services themselves (report those
to the vendor), denial-of-service and social-engineering tests.

The threat model and the implemented controls are described in [docs/SECURITY.md](docs/SECURITY.md).

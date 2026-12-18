# ADR-0029: Scratch/handicap leaderboards, scorecards and public share links

- Status: Accepted
- Date: 2026-12-18

## Context

Clubs publish both gross (scratch) and net (handicap) results for the same competition, want live "thru N" boards on
competition day, a hole-by-hole scorecard per golfer, and a way to show results to members who have no account. The
leaderboard so far ranked only on the competition's own scoring basis and treated incomplete stroke-play cards as NR.

## Decision

- **One ranking engine**: `app/domain/leaderboard.py` gains board types (`scratch` → gross basis, `handicap` → net
  basis), `thru`/`to_par`, and cards in progress (`Entry.in_progress`, set while the competition is open and fewer than
  its holes are recorded). Stableford/par-bogey rank in-progress cards on points so far; stroke play switches to live
  ranking on score to par when any card is in progress. Count-back (last 9/6/3/1) decides finished cards; a card
  in progress cannot be separated by count-back, so every entry on the same score as a card in progress shares that
  place ("T3") until it finishes (review 2: tying only neighbours produced "1, T2, T2" for three equal scores). Once the
  competition is closed an incomplete stroke card is NR again.
- **API**: `GET /competitions/{id}/leaderboard?type=` (default from the scoring basis), `GET
  /competitions/{id}/entries/{round_id}/scorecard`, phase/year/search filters on the list, and read-only, audited
  equivalents for platform staff under `/admin/clubs/{club_id}/competitions/...`.
- **Public share links**: admins create links only for published competitions. The token is
  `secrets.token_urlsafe(32)` (256 bits) and only its SHA-256 is stored (`leaderboard_shares.token_hash`, unique), so
  it is shown once; links are revocable, may expire, count views, and stop working when the competition is reopened
  or the club deleted. `GET /public/leaderboards/{token}` is the only new unauthenticated route; it is listed in
  `app/api/public_routes.py::PUBLIC_ROUTES`, rate limited per IP, returns `Cache-Control: no-store` and
  `X-Robots-Tag: noindex`, answers every failure with the same 404, and returns names and scores only (no golfer ids,
  membership numbers, handicap indexes, round/scan ids or images).
- We chose an unguessable random capability token with hash-at-rest over an HMAC-signed token: revocation needs a
  database row anyway, and no signing key has to be managed or rotated.

## Consequences

- Live boards in stroke play compare to-par across tees; complete-card ranking still uses totals, unchanged from the
  previous behaviour.
- Members can forward a link; revocation is the control, and the payload is limited to what clubs already print on
  the notice board.

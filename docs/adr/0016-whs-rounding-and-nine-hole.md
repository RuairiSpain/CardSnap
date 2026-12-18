# ADR-0016: WHS rounding conventions and 9-hole handling

- Status: Accepted
- Date: 2026-12-18

## Context

The spec says `round_half_up`, but plus handicaps are negative numbers, and 9-hole WHS has evolved (expected score for the unplayed nine).

## Decision

`round_half_up` rounds .5 **away from zero** using `Decimal`, so a CH of −2.5 (plus 2.5) becomes −3 (plus 3), matching national-association guidance. Strokes received use the rank of the stroke index among holes played, so 9-hole rounds allocate correctly. 9-hole rounds use the tee's front9/back9 CR and slope (falling back to CR/2 and the 18-hole slope), and store a 9-hole differential with `holes_played=9` and PCC/2. We do **not** compute the 18-hole expected-score conversion; the handicap authority does.

## Consequences

These conventions are documented in code and covered by tests. The 9-hole differential isn't directly comparable with 18-hole differentials (the UI labels it).

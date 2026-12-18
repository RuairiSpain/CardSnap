# ADR-0022: How the handicap written on a card is interpreted

- Status: Accepted
- Date: 2026-12-18

## Context

Cards in different countries print different handicap figures: playing handicap (most common), course handicap or handicap index.

## Decision

The club setting `card_handicap_meaning` (default `playing_handicap`) tells the pipeline how to interpret the `hcp` cell. When a golfer is linked and has an HI effective on the play date, that HI is authoritative, and a disagreement with the card raises the `handicap_mismatch` warning (SPEC §4.2).

## Consequences

Differentials can only be computed when the HI is known. Clubs keep golfer HIs up to date via import or the history UI.

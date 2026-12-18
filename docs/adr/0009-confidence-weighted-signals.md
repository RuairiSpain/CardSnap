# ADR-0009: Confidence as a weighted combination of independent signals with caps

- Status: Accepted
- Date: 2026-12-18

## Context

Staff time is the product's main cost driver. We must highlight only doubtful cells and safely auto-approve clean cards.

## Decision

The per-cell score is a renormalised weighted mean of `agreement`, `ocr_confidence`, `model_logprob`, `reconciliation`, `stableford_agreement` and `plausibility` (SPEC §4.5), with hard caps for implausible or disagreeing values. The bands are green ≥ 0.85 and amber ≥ 0.60. The weights and thresholds are env-configurable and are tuned from the corrections dataset (accuracy dashboard).

## Consequences

The method is explainable (signals are returned to the UI) and tunable without a deploy. It is not a calibrated probability; calibration is measured via green-band precision in evaluation.

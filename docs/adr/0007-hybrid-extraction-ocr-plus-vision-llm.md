# ADR-0007: Hybrid extraction: Document Intelligence Read plus an Azure OpenAI vision model

- Status: Accepted
- Date: 2026-12-18

## Context

Handwritten digits on scorecards are short and noisy. OCR alone gives polygons and confidence but misreads handwriting. A vision LLM reads context well (rows, NR, names) but gives no reliable geometry or confidence.

## Decision

We run both on the aligned image. DI Read (`prebuilt-read`) provides words, polygons and confidence, and Azure OpenAI (deployment `AZURE_OPENAI_DEPLOYMENT`, default model gpt-4.1-mini) returns strict JSON-schema output (ARCHITECTURE §5.3). Values are merged per cell (SPEC §3.5 step 8), and their agreement is the strongest confidence signal. DI Layout is used only for auto-layout of new templates.

## Consequences

There are two AI calls per card (≈ €0.005), and two failure modes, though each degrades gracefully (OCR-only or vision-only). Agreement makes the confidence bands meaningful, which enables auto-approve.

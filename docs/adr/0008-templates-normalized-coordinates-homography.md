# ADR-0008: Templates use normalized coordinates on a de-skewed reference, with ORB/RANSAC alignment

- Status: Accepted
- Date: 2026-12-18

## Context

Card layouts vary per club (holes across or down, one or two grids, separate name rows). Photos vary in perspective and scale.

## Decision

A blank card is de-skewed to a reference image. The template stores boxes, grids (with dividers relative to the grid box) and roles in normalized 0..1 coordinates (API.md §8.1), with `orientation` `holes_across|holes_down`, line roles and position roles. Each photo is aligned to the reference with OpenCV ORB plus RANSAC homography. The 3×3 matrix (reference-normalized to photo-normalized) is stored on the scan, and cell polygons are computed in the domain (`template_geometry`). Templates are versioned and immutable once active.

## Consequences

Resolution is independent and the editor is simple. Scans keep a reference to the exact template version. Heavily folded cards can fail alignment, which falls back to vision-only (no overlays).

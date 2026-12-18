"""Per-cell confidence from weighted signals with caps (SPEC §4.5, ADR-0009)."""

from __future__ import annotations

import math
from collections.abc import Iterable, Mapping
from dataclasses import dataclass

from app.domain.enums import BAND_ORDER, ConfidenceBand
from app.domain.values import is_pickup, parse_hcp, parse_int

DEFAULT_WEIGHTS: dict[str, float] = {
    "agreement": 0.35,
    "ocr_confidence": 0.20,
    "model_logprob": 0.10,
    "reconciliation": 0.15,
    "stableford_agreement": 0.10,
    "plausibility": 0.10,
}
SIGNAL_KEYS: tuple[str, ...] = tuple(DEFAULT_WEIGHTS)
PLAUSIBILITY_CAP = 0.59
AGREEMENT_CAP = 0.84

Signals = Mapping[str, float | None]


@dataclass(frozen=True)
class Thresholds:
    green: float = 0.85
    amber: float = 0.60


def validate_weights(weights: Mapping[str, float] | None) -> dict[str, float]:
    """Merge overrides into the defaults; reject unknown keys, negatives and a zero sum."""
    merged = dict(DEFAULT_WEIGHTS)
    for key, value in (weights or {}).items():
        if key not in DEFAULT_WEIGHTS:
            raise ValueError(f"unknown confidence weight: {key}")
        if value < 0:
            raise ValueError(f"negative confidence weight: {key}")
        merged[key] = float(value)
    if sum(merged.values()) <= 0:
        raise ValueError("confidence weights must sum to > 0")
    return merged


def empty_signals() -> dict[str, float | None]:
    return dict.fromkeys(SIGNAL_KEYS)


def agreement(ocr_value: str | None, vision_value: str | None) -> float | None:
    if ocr_value is None and vision_value is None:
        return None
    if ocr_value is None or vision_value is None:
        return 0.5
    return 1.0 if ocr_value == vision_value else 0.0


def logprob_signal(logprob: float | None) -> float | None:
    return None if logprob is None else min(1.0, math.exp(logprob))


def gross_plausibility(value: str, par: int) -> float:
    if is_pickup(value):
        return 1.0
    v = parse_int(value)
    if v is None:
        return 0.0
    if 1 <= v <= par + 5:
        return 1.0
    if par + 6 <= v <= par + 8:
        return 0.5
    return 0.0


def points_plausibility(value: str) -> float:
    if is_pickup(value):
        return 1.0
    v = parse_int(value)
    return 1.0 if v is not None and 0 <= v <= 6 else 0.0


def total_plausibility(value: str, holes: int, par_sum: int, *, points: bool) -> float:
    if is_pickup(value):
        return 1.0
    v = parse_int(value)
    if v is None:
        return 0.0
    low, high = (0, 6 * holes) if points else (holes, par_sum + 8 * holes)
    return 1.0 if low <= v <= high else 0.0


def hcp_plausibility(value: str) -> float:
    if value.strip() == "":
        return 1.0
    hcp = parse_hcp(value)
    return 1.0 if hcp is not None and -10 <= hcp <= 54 else 0.0


def score(signals: Signals, weights: Mapping[str, float]) -> float:
    """Renormalised weighted mean of available signals, with the plausibility and agreement caps."""
    num = 0.0
    den = 0.0
    for key in SIGNAL_KEYS:
        value = signals.get(key)
        weight = weights.get(key, 0.0)
        if value is None or weight <= 0:
            continue
        num += weight * value
        den += weight
    result = num / den if den > 0 else 0.0
    if signals.get("plausibility") == 0:
        result = min(result, PLAUSIBILITY_CAP)
    if signals.get("agreement") == 0:
        result = min(result, AGREEMENT_CAP)
    return round(result, 3)


def band(value: float, thresholds: Thresholds) -> ConfidenceBand:
    if value >= thresholds.green:
        return ConfidenceBand.GREEN
    if value >= thresholds.amber:
        return ConfidenceBand.AMBER
    return ConfidenceBand.RED


def name_band(best: float, second: float, *, threshold: float = 0.92, margin: float = 0.05) -> ConfidenceBand:
    """Green if best >= threshold with margin over the second (or exactly 1.0), amber if >= 0.75, else red."""
    if best >= 1.0 or (best >= threshold and best - second >= margin):
        return ConfidenceBand.GREEN
    if best >= 0.75:
        return ConfidenceBand.AMBER
    return ConfidenceBand.RED


def min_band(bands: Iterable[ConfidenceBand]) -> ConfidenceBand | None:
    ordered = sorted(bands, key=lambda b: BAND_ORDER[b])
    return ordered[0] if ordered else None

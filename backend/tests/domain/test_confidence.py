from app.domain import confidence
from app.domain.enums import ConfidenceBand

from tests.domain._helpers import raises


def test_validate_weights() -> None:
    assert confidence.validate_weights(None) == confidence.DEFAULT_WEIGHTS
    merged = confidence.validate_weights({"agreement": 0.5})
    assert merged["agreement"] == 0.5 and merged["plausibility"] == 0.10
    raises(ValueError, confidence.validate_weights, {"bogus": 1.0})
    raises(ValueError, confidence.validate_weights, {"agreement": -1.0})
    raises(ValueError, confidence.validate_weights, dict.fromkeys(confidence.SIGNAL_KEYS, 0.0))


def test_empty_signals_and_agreement() -> None:
    assert set(confidence.empty_signals()) == set(confidence.SIGNAL_KEYS)
    assert confidence.agreement(None, None) is None
    assert confidence.agreement("5", None) == 0.5
    assert confidence.agreement(None, "5") == 0.5
    assert confidence.agreement("5", "5") == 1.0
    assert confidence.agreement("5", "6") == 0.0


def test_logprob_signal() -> None:
    assert confidence.logprob_signal(None) is None
    assert confidence.logprob_signal(0.0) == 1.0
    assert 0 < (confidence.logprob_signal(-1.0) or 0) < 1


def test_plausibility() -> None:
    assert confidence.gross_plausibility("NR", 4) == 1.0
    assert confidence.gross_plausibility("a", 4) == 0.0
    assert confidence.gross_plausibility("9", 4) == 1.0
    assert confidence.gross_plausibility("10", 4) == 0.5
    assert confidence.gross_plausibility("13", 4) == 0.0
    assert confidence.gross_plausibility("0", 4) == 0.0
    assert confidence.points_plausibility("") == 1.0
    assert confidence.points_plausibility("6") == 1.0
    assert confidence.points_plausibility("7") == 0.0
    assert confidence.points_plausibility("x1") == 0.0
    assert confidence.total_plausibility("40", 9, 36, points=False) == 1.0
    assert confidence.total_plausibility("8", 9, 36, points=False) == 0.0
    assert confidence.total_plausibility("NR", 9, 36, points=False) == 1.0
    assert confidence.total_plausibility("zz", 9, 36, points=False) == 0.0
    assert confidence.total_plausibility("54", 9, 36, points=True) == 1.0
    assert confidence.total_plausibility("55", 9, 36, points=True) == 0.0
    assert confidence.hcp_plausibility("") == 1.0
    assert confidence.hcp_plausibility("+2.3") == 1.0
    assert confidence.hcp_plausibility("60") == 0.0
    assert confidence.hcp_plausibility("abc") == 0.0


def test_score_renormalises_and_caps() -> None:
    w = confidence.DEFAULT_WEIGHTS
    full = {"agreement": 1.0, "ocr_confidence": 1.0, "model_logprob": None, "reconciliation": 1.0, "stableford_agreement": None, "plausibility": 1.0}
    assert confidence.score(full, w) == 1.0
    disagree = dict(full, agreement=0.0)
    assert confidence.score(disagree, w) <= 0.84
    implausible = dict(full, plausibility=0.0)
    assert confidence.score(implausible, w) == 0.59
    assert confidence.score({}, w) == 0.0
    zero_weight = dict(w, ocr_confidence=0.0)
    assert confidence.score({"ocr_confidence": 0.1, "agreement": 1.0}, zero_weight) == 1.0
    mixed = {"agreement": 0.5, "ocr_confidence": 0.9}
    assert confidence.score(mixed, w) == round((0.35 * 0.5 + 0.2 * 0.9) / 0.55, 3)


def test_bands() -> None:
    t = confidence.Thresholds()
    assert confidence.band(0.85, t) is ConfidenceBand.GREEN
    assert confidence.band(0.6, t) is ConfidenceBand.AMBER
    assert confidence.band(0.59, t) is ConfidenceBand.RED
    assert confidence.name_band(1.0, 1.0) is ConfidenceBand.GREEN
    assert confidence.name_band(0.95, 0.80) is ConfidenceBand.GREEN
    assert confidence.name_band(0.95, 0.93) is ConfidenceBand.AMBER
    assert confidence.name_band(0.5, 0.0) is ConfidenceBand.RED
    assert confidence.min_band([ConfidenceBand.GREEN, ConfidenceBand.RED, ConfidenceBand.AMBER]) is ConfidenceBand.RED
    assert confidence.min_band([]) is None

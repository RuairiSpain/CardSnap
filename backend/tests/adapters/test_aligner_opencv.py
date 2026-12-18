"""OpenCV adapter on synthetic images (OpenCV runs in CI)."""

from __future__ import annotations

import cv2
import numpy as np
import pytest

from app.adapters import aligner_opencv
from app.adapters.aligner_opencv import OpenCvAligner, decode, encode_jpeg


def _card(width: int = 1000, height: int = 625) -> np.ndarray:
    rng = np.random.default_rng(7)
    img = np.full((height, width, 3), 245, np.uint8)
    for _ in range(400):
        x, y = int(rng.integers(20, width - 60)), int(rng.integers(20, height - 30))
        cv2.putText(img, str(int(rng.integers(0, 99))), (x, y), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (20, 20, 20), 2)
    for i in range(0, width, 50):
        cv2.line(img, (i, 0), (i, height), (90, 90, 90), 1)
    return img


def _photo(card: np.ndarray) -> np.ndarray:
    canvas = np.full((900, 1300, 3), 40, np.uint8)
    h, w = card.shape[:2]
    src = np.float32([[0, 0], [w, 0], [w, h], [0, h]])
    dst = np.float32([[120, 90], [1180, 140], [1150, 800], [100, 760]])
    return cv2.warpPerspective(card, cv2.getPerspectiveTransform(src, dst), (1300, 900), dst=canvas, borderMode=cv2.BORDER_TRANSPARENT)


def test_decode_and_encode() -> None:
    with pytest.raises(ValueError):
        decode(b"")
    with pytest.raises(ValueError):
        decode(b"not an image")
    big = np.zeros((10, aligner_opencv.MAX_DIMENSION + 1, 3), np.uint8)
    with pytest.raises(ValueError):
        decode(encode_jpeg(big))


def test_quality_deskew_align_hash_ink() -> None:
    aligner = OpenCvAligner()
    card = _card()
    photo = encode_jpeg(_photo(card))
    quality = aligner.assess_quality(photo)
    assert quality.blur_score > 50 and quality.glare_ratio < 0.15 and quality.card_quad is not None
    assert (quality.width, quality.height) == (1300, 900)
    deskewed = aligner.deskew_card(photo)
    assert deskewed is not None and max(deskewed.width, deskewed.height) == aligner_opencv.REFERENCE_SIDE
    alignment = aligner.align(photo, encode_jpeg(card))
    assert alignment is not None and alignment.inliers >= 25
    x, y = alignment.homography[0][2], alignment.homography[1][2]
    assert abs(x - 120 / 1300) < 0.03 and abs(y - 90 / 900) < 0.03
    assert len(aligner.phash(photo)) == 16 and aligner.phash(photo) == aligner.phash(photo)
    ink = aligner.ink_ratio(photo, [(0.3, 0.3), (0.5, 0.3), (0.5, 0.5), (0.3, 0.5)])
    assert ink > 0.02
    blank = encode_jpeg(np.full((400, 400, 3), 250, np.uint8))
    assert aligner.ink_ratio(blank, [(0.1, 0.1), (0.9, 0.1), (0.9, 0.9), (0.1, 0.9)]) == 0.0
    assert aligner.ink_ratio(blank, [(0.5, 0.5), (0.5, 0.5), (0.5, 0.5), (0.5, 0.5)]) == 0.0
    assert aligner.deskew_card(blank) is None and aligner.assess_quality(blank).card_quad is None
    assert aligner.align(blank, encode_jpeg(card)) is None


def test_align_failure_paths(monkeypatch: pytest.MonkeyPatch) -> None:
    aligner = OpenCvAligner()
    card = encode_jpeg(_card())
    photo = encode_jpeg(_photo(_card()))
    monkeypatch.setattr(cv2, "findHomography", lambda *a, **k: (None, None))
    assert aligner.align(photo, card) is None

    class FewMatches:
        def __init__(self, *_: object) -> None:
            pass

        def knnMatch(self, *_: object, **__: object) -> list[list[object]]:  # noqa: N802 - OpenCV API name
            return [[]]

    monkeypatch.setattr(cv2, "BFMatcher", FewMatches)
    assert aligner.align(photo, card) is None
    monkeypatch.setattr(cv2, "imencode", lambda *a, **k: (False, None))
    with pytest.raises(ValueError):
        encode_jpeg(np.zeros((2, 2, 3), np.uint8))


def test_small_images_are_not_upscaled() -> None:
    small = np.zeros((100, 50, 3), np.uint8)
    assert aligner_opencv._resize_longest(small, 1000) is small

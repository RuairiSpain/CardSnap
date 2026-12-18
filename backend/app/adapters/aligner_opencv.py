"""OpenCV image work: quality, card de-skew, ORB/RANSAC alignment, dHash and ink ratio (SPEC §3.5, ADR-0008)."""

from __future__ import annotations

from typing import Any

import cv2
import numpy as np

from app.services.ports import Alignment, DeskewResult, Point, QualityReport

MAX_DIMENSION = 8000
QUALITY_SIDE = 1000
REFERENCE_SIDE = 2000
ORB_FEATURES = 5000
RATIO_TEST = 0.75
RANSAC_THRESHOLD = 5.0
GLARE_LUMINANCE = 250
MIN_CARD_AREA = 0.2
INK_THRESHOLD = 0.02


def decode(image: bytes) -> Any:
    """Decode JPEG/PNG bytes; raises ValueError for undecodable or oversized images."""
    array = np.frombuffer(image, dtype=np.uint8)
    decoded = cv2.imdecode(array, cv2.IMREAD_COLOR) if array.size else None
    if decoded is None:
        raise ValueError("image_decode_failed")
    height, width = decoded.shape[:2]
    if max(height, width) > MAX_DIMENSION:
        raise ValueError("image_too_large")
    return decoded


def encode_jpeg(img: Any, quality: int = 90) -> bytes:
    ok, buf = cv2.imencode(".jpg", img, [int(cv2.IMWRITE_JPEG_QUALITY), quality])
    if not ok:
        raise ValueError("image_encode_failed")
    return bytes(buf.tobytes())


def _resize_longest(img: Any, side: int) -> Any:
    height, width = img.shape[:2]
    scale = side / max(height, width)
    if scale >= 1:
        return img
    return cv2.resize(img, (round(width * scale), round(height * scale)), interpolation=cv2.INTER_AREA)


def _order_corners(points: Any) -> Any:
    pts = np.asarray(points, dtype=np.float32).reshape(4, 2)
    sums = pts.sum(axis=1)
    diffs = np.diff(pts, axis=1).reshape(4)
    return np.array(
        [pts[np.argmin(sums)], pts[np.argmin(diffs)], pts[np.argmax(sums)], pts[np.argmax(diffs)]], dtype=np.float32
    )


def find_card_quad(gray: Any) -> Any | None:
    """Largest 4-sided contour covering >= 20% of the image, as TL, TR, BR, BL pixel corners."""
    blurred = cv2.GaussianBlur(gray, (5, 5), 0)
    edges = cv2.dilate(cv2.Canny(blurred, 50, 150), np.ones((3, 3), np.uint8))
    contours, _ = cv2.findContours(edges, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    area_min = MIN_CARD_AREA * gray.shape[0] * gray.shape[1]
    for contour in sorted(contours, key=cv2.contourArea, reverse=True)[:5]:
        if cv2.contourArea(contour) < area_min:
            break
        approx = cv2.approxPolyDP(contour, 0.02 * cv2.arcLength(contour, True), True)
        if len(approx) == 4:
            return _order_corners(approx)
    return None


class OpenCvAligner:
    def assess_quality(self, image: bytes) -> QualityReport:
        img = decode(image)
        height, width = img.shape[:2]
        small = _resize_longest(img, QUALITY_SIDE)
        gray = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)
        blur = float(cv2.Laplacian(gray, cv2.CV_64F).var())
        glare = float(np.count_nonzero(gray >= GLARE_LUMINANCE)) / float(gray.size)
        quad = find_card_quad(gray)
        corners: tuple[Point, ...] | None = None
        if quad is not None:
            h, w = gray.shape[:2]
            corners = tuple((float(x) / w, float(y) / h) for x, y in quad)
        return QualityReport(round(blur, 1), round(glare, 4), corners, width, height)

    def deskew_card(self, image: bytes) -> DeskewResult | None:
        img = decode(image)
        gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
        quad = find_card_quad(gray)
        if quad is None:
            return None
        tl, tr, br, bl = quad
        width = max(np.linalg.norm(tr - tl), np.linalg.norm(br - bl))
        height = max(np.linalg.norm(bl - tl), np.linalg.norm(br - tr))
        scale = REFERENCE_SIDE / max(width, height)
        out_w, out_h = max(1, round(width * scale)), max(1, round(height * scale))
        target = np.array([[0, 0], [out_w - 1, 0], [out_w - 1, out_h - 1], [0, out_h - 1]], dtype=np.float32)
        warped = cv2.warpPerspective(img, cv2.getPerspectiveTransform(quad, target), (out_w, out_h))
        return DeskewResult(encode_jpeg(warped), out_w, out_h)

    def align(self, photo: bytes, reference: bytes) -> Alignment | None:
        """Homography from reference-normalized to photo-normalized coordinates, plus the photo warped to the
        reference frame. None when there are too few matches."""
        photo_img = decode(photo)
        ref_img = decode(reference)
        photo_gray = cv2.cvtColor(photo_img, cv2.COLOR_BGR2GRAY)
        ref_gray = cv2.cvtColor(ref_img, cv2.COLOR_BGR2GRAY)
        orb = cv2.ORB_create(nfeatures=ORB_FEATURES)
        kp_ref, des_ref = orb.detectAndCompute(ref_gray, None)
        kp_photo, des_photo = orb.detectAndCompute(photo_gray, None)
        if des_ref is None or des_photo is None or len(kp_ref) < 4 or len(kp_photo) < 4:
            return None
        matcher = cv2.BFMatcher(cv2.NORM_HAMMING)
        good = [m for m, n in (p for p in matcher.knnMatch(des_ref, des_photo, k=2) if len(p) == 2) if m.distance < RATIO_TEST * n.distance]
        if len(good) < 4:
            return None
        src = np.float32([kp_ref[m.queryIdx].pt for m in good]).reshape(-1, 1, 2)
        dst = np.float32([kp_photo[m.trainIdx].pt for m in good]).reshape(-1, 1, 2)
        h_pix, mask = cv2.findHomography(src, dst, cv2.RANSAC, RANSAC_THRESHOLD)
        if h_pix is None or mask is None:
            return None
        inliers = int(mask.sum())
        ref_h, ref_w = ref_gray.shape[:2]
        photo_h, photo_w = photo_gray.shape[:2]
        to_photo_norm = np.diag([1.0 / photo_w, 1.0 / photo_h, 1.0])
        from_ref_norm = np.diag([float(ref_w), float(ref_h), 1.0])
        h_norm = to_photo_norm @ h_pix @ from_ref_norm
        h_norm = h_norm / h_norm[2, 2]
        aligned = cv2.warpPerspective(photo_img, np.linalg.inv(h_pix), (ref_w, ref_h))
        matrix = tuple(tuple(float(v) for v in row) for row in h_norm.tolist())
        return Alignment(homography=matrix, inliers=inliers, aligned_image=encode_jpeg(aligned))  # type: ignore[arg-type]

    def phash(self, image: bytes) -> str:
        """64-bit difference hash (dHash) as 16 hex characters."""
        gray = cv2.cvtColor(decode(image), cv2.COLOR_BGR2GRAY)
        small = cv2.resize(gray, (9, 8), interpolation=cv2.INTER_AREA)
        bits = (small[:, 1:] > small[:, :-1]).flatten()
        value = 0
        for bit in bits:
            value = (value << 1) | int(bit)
        return f"{value:016x}"

    def ink_ratio(self, image: bytes, polygon: list[Point]) -> float:
        """Fraction of dark pixels inside the polygon's bounding box (10% margin trimmed)."""
        img = decode(image)
        height, width = img.shape[:2]
        xs = [p[0] * width for p in polygon]
        ys = [p[1] * height for p in polygon]
        x1, x2 = max(0, int(min(xs))), min(width, int(max(xs)))
        y1, y2 = max(0, int(min(ys))), min(height, int(max(ys)))
        mx, my = (x2 - x1) // 10, (y2 - y1) // 10
        crop = img[y1 + my : y2 - my, x1 + mx : x2 - mx]
        if crop.size == 0:
            return 0.0
        gray = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY)
        _, binary = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)
        dark = float(np.count_nonzero(binary)) / float(binary.size)
        # Otsu on a blank box splits paper noise; require real contrast before counting ink.
        return dark if float(gray.std()) > 12 else 0.0

"""Server-side validation and sanitisation of uploaded images (ADR-0025, docs/SECURITY.md "Tampering").

The browser uploads straight to Blob Storage with a SAS (ADR-0014), so nothing about the bytes can be trusted:
the declared content type, the size and the format are all re-checked here before any decoder, OCR or model sees
them. Steps:

1. size bounds, then magic-byte sniffing (JPEG, PNG, WebP, HEIC); the sniffed type must match the declared one;
2. stdlib structural checks that reject polyglots: no bytes after the end-of-image marker (JPEG EOI / PNG IEND /
   RIFF length), a well-formed PNG chunk chain, and no markup/archive signatures (HTML, script, PHP, SVG, PDF, ZIP)
   in metadata segments;
3. decoding with Pillow under a pixel budget (decompression bombs), `verify()` plus a full `load()`;
4. re-encoding from pixels with the EXIF orientation applied: EXIF (incl. GPS), XMP, IPTC, ICC, comments and any
   trailing data are dropped. Stored and processed images are therefore always freshly encoded JPEG/PNG.

Steps 1-2 are stdlib-only; Pillow (a declared runtime dependency) is imported lazily for steps 3-4.
"""

from __future__ import annotations

import io
import struct
import warnings
from dataclasses import dataclass

JPEG = "image/jpeg"
PNG = "image/png"
WEBP = "image/webp"
HEIC = "image/heic"
ALLOWED_TYPES = frozenset({JPEG, PNG, WEBP, HEIC})
MAX_IMAGE_BYTES = 10_485_760
DEFAULT_MAX_PIXELS = 40_000_000
MIN_SIDE = 16
JPEG_QUALITY = 92
_PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
_HEIF_BRANDS = frozenset({b"heic", b"heix", b"hevc", b"hevx", b"heim", b"heis", b"mif1", b"msf1"})
_SUSPICIOUS = (b"<script", b"<html", b"<?php", b"<svg", b"<iframe", b"javascript:", b"%PDF-", b"PK\x03\x04", b"<%")
# Bytes some encoders leave after EOI/IEND (alignment padding); anything beyond is a polyglot.
_MAX_TRAILING_PADDING = 16


class ImageRejectedError(ValueError):
    """The upload is not an acceptable image; `reason` is a stable machine-readable code."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


@dataclass(frozen=True)
class SanitizedImage:
    data: bytes
    content_type: str
    width: int
    height: int


def sniff(data: bytes) -> str | None:
    if data[:3] == b"\xff\xd8\xff":
        return JPEG
    if data[:8] == _PNG_SIGNATURE:
        return PNG
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return WEBP
    if data[4:8] == b"ftyp" and data[8:12] in _HEIF_BRANDS:
        return HEIC
    return None


def _suspicious(chunk: bytes) -> bool:
    lowered = chunk.lower()
    return any(marker.lower() in lowered for marker in _SUSPICIOUS)


def _padding_only(tail: bytes) -> bool:
    return len(tail) <= _MAX_TRAILING_PADDING and set(tail) <= {0x00, 0xFF, 0x0A, 0x0D}


def check_jpeg_structure(data: bytes) -> None:
    """Walk the marker segments up to SOS (checking metadata segments), then require EOI at the very end."""
    pos = 2
    while True:
        if pos + 4 > len(data) or data[pos] != 0xFF:
            raise ImageRejectedError("jpeg_malformed")
        marker = data[pos + 1]
        if marker == 0xFF:  # fill byte
            pos += 1
            continue
        if marker in (0xD8, 0x01) or 0xD0 <= marker <= 0xD7:
            pos += 2
            continue
        (length,) = struct.unpack(">H", data[pos + 2 : pos + 4])
        if length < 2 or pos + 2 + length > len(data):
            raise ImageRejectedError("jpeg_malformed")
        segment = data[pos + 4 : pos + 2 + length]
        if (0xE0 <= marker <= 0xEF or marker == 0xFE) and _suspicious(segment):
            raise ImageRejectedError("polyglot")
        pos += 2 + length
        if marker == 0xDA:  # start of scan: entropy-coded data follows
            break
    end = data.rfind(b"\xff\xd9")
    if end < pos or not _padding_only(data[end + 2 :]):
        raise ImageRejectedError("trailing_data")


def check_png_structure(data: bytes) -> None:
    """Walk the chunk chain: lengths must be consistent, IEND must be last, text chunks must not carry markup."""
    pos = len(_PNG_SIGNATURE)
    seen_iend = False
    while pos < len(data):
        if pos + 12 > len(data):
            raise ImageRejectedError("png_malformed")
        (length,) = struct.unpack(">I", data[pos : pos + 4])
        kind = data[pos + 4 : pos + 8]
        end = pos + 12 + length
        if length > len(data) or end > len(data) or not kind.isalpha():
            raise ImageRejectedError("png_malformed")
        if kind in (b"tEXt", b"zTXt", b"iTXt", b"eXIf") and _suspicious(data[pos + 8 : pos + 8 + length]):
            raise ImageRejectedError("polyglot")
        pos = end
        if kind == b"IEND":
            seen_iend = True
            break
    if not seen_iend:
        raise ImageRejectedError("png_malformed")
    if not _padding_only(data[pos:]):
        raise ImageRejectedError("trailing_data")


def check_riff_structure(data: bytes) -> None:
    (size,) = struct.unpack("<I", data[4:8])
    if size + 8 != len(data) and size + 9 != len(data):  # odd sizes are padded with one byte
        raise ImageRejectedError("trailing_data")


def check_structure(data: bytes, max_bytes: int = MAX_IMAGE_BYTES, declared: str | None = None) -> str:
    """Stdlib checks (steps 1-2); returns the sniffed content type."""
    if not data:
        raise ImageRejectedError("empty")
    if len(data) > max_bytes:
        raise ImageRejectedError("too_large")
    kind = sniff(data)
    if kind is None:
        raise ImageRejectedError("unsupported_format")
    if declared is not None and declared.split(";", 1)[0].strip().lower() != kind:
        raise ImageRejectedError("content_type_mismatch")
    if _suspicious(data[:64]):
        raise ImageRejectedError("polyglot")
    if kind == JPEG:
        check_jpeg_structure(data)
    elif kind == PNG:
        check_png_structure(data)
    elif kind == WEBP:
        check_riff_structure(data)
    return kind


def sanitize_image(
    data: bytes, declared: str | None = None, *, max_bytes: int = MAX_IMAGE_BYTES, max_pixels: int = DEFAULT_MAX_PIXELS
) -> SanitizedImage:
    """Validate and re-encode (steps 1-4). Raises ImageRejectedError with a reason code."""
    kind = check_structure(data, max_bytes, declared)
    from PIL import Image, ImageOps, UnidentifiedImageError  # lazy: heavy import, worker/API only

    if kind == HEIC:
        try:
            import pillow_heif  # type: ignore[import-not-found]

            pillow_heif.register_heif_opener()
        except ImportError as exc:
            raise ImageRejectedError("unsupported_format") from exc
    Image.MAX_IMAGE_PIXELS = max_pixels
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(io.BytesIO(data)) as probe:
                # Pixel budget: Pillow warns above MAX_IMAGE_PIXELS (turned into an error above) and refuses above 2x.
                width, height = probe.size
                if min(width, height) < MIN_SIDE:
                    raise ImageRejectedError("too_small")
                # e.g. MPO (multi-picture JPEG with appended images) or anything a plugin guessed differently.
                if (probe.format or "").lower() not in {"jpeg", "png", "webp", "heif"}:
                    raise ImageRejectedError("unsupported_format")
                probe.verify()
            with Image.open(io.BytesIO(data)) as image:
                if getattr(image, "n_frames", 1) > 1:
                    raise ImageRejectedError("animated")
                image.load()
                upright = ImageOps.exif_transpose(image)
    except ImageRejectedError:
        raise
    except (Image.DecompressionBombError, Image.DecompressionBombWarning) as exc:
        raise ImageRejectedError("too_many_pixels") from exc
    except (UnidentifiedImageError, OSError, SyntaxError, ValueError, struct.error, EOFError) as exc:
        raise ImageRejectedError("decode_failed") from exc
    out = io.BytesIO()
    if kind == PNG:
        target = upright if upright.mode in ("1", "L", "LA", "RGB", "RGBA", "P") else upright.convert("RGBA")
        clean = Image.new(target.mode, target.size)
        if target.mode == "P":
            palette = target.getpalette()
            if palette is not None:
                clean.putpalette(palette)
        clean.paste(target)
        clean.save(out, format="PNG", optimize=True)
        content_type = PNG
    else:
        rgb = upright.convert("RGB")
        rgb.info = {}  # convert() copies info: comments, ICC, EXIF must not be written back
        rgb.save(out, format="JPEG", quality=JPEG_QUALITY, optimize=True)
        content_type = JPEG
    return SanitizedImage(out.getvalue(), content_type, upright.width, upright.height)

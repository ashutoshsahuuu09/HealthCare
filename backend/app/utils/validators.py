"""Upload validation: extension + MIME + size + magic bytes.

Defence in depth for file uploads:

1. extension allow-list      - what the client claims
2. content-type allow-list   - what the browser claims
3. size limit                - 5 MB images / 20 MB ECG (configurable)
4. magic-byte sniffing       - what the bytes actually are
"""
from __future__ import annotations

from pathlib import PurePath

# --------------------------------------------------------------------------- #
# diabetic retinopathy images
# --------------------------------------------------------------------------- #
DR_IMAGE_EXTENSIONS: frozenset[str] = frozenset(
    {".png", ".jpg", ".jpeg", ".webp", ".tif", ".tiff"}
)
DR_IMAGE_CONTENT_TYPES: frozenset[str] = frozenset(
    {"image/png", "image/jpeg", "image/webp", "image/tiff"}
)

_MAGIC_SIGNATURES: tuple[tuple[bytes, str], ...] = (
    (b"\x89PNG\r\n\x1a\n", "image/png"),
    (b"\xff\xd8\xff", "image/jpeg"),
    (b"II\x2a\x00", "image/tiff"),
    (b"MM\x00\x2a", "image/tiff"),
)


# --------------------------------------------------------------------------- #
# ecg signal files
# --------------------------------------------------------------------------- #
ECG_EXTENSIONS: frozenset[str] = frozenset({".csv", ".tsv", ".txt", ".npy", ".npz", ".dat"})
ECG_CONTENT_TYPES: frozenset[str] = frozenset(
    {
        "text/csv",
        "text/plain",
        "text/tab-separated-values",
        "application/csv",
        "application/octet-stream",
        "application/x-npy",
        "application/zip",
    }
)
_NUMERIC_DELIMITERS = (",", "\t", ";", " ")


class FileValidationError(ValueError):
    """Raised when an upload fails validation (maps to HTTP 400/415)."""


def extension_of(filename: str) -> str:
    """Lower-cased extension including the dot ('' when absent)."""
    return PurePath(filename or "").suffix.lower()


def validate_image_upload(
    *,
    filename: str,
    content_type: str | None,
    size: int,
    max_bytes: int,
) -> str:
    """Validate a retinal image upload. Returns the normalised extension."""
    ext = _require_filename(filename)
    if ext not in DR_IMAGE_EXTENSIONS:
        raise FileValidationError(
            f"unsupported image type {ext or '(none)'}; allowed: "
            + ", ".join(sorted(DR_IMAGE_EXTENSIONS))
        )
    _require_size(size, max_bytes, "image")
    _require_content_type(content_type, DR_IMAGE_CONTENT_TYPES, ext)
    return ext


def validate_ecg_upload(
    *,
    filename: str,
    content_type: str | None,
    size: int,
    max_bytes: int,
) -> str:
    """Validate an ECG signal upload. Returns the normalised extension."""
    ext = _require_filename(filename)
    if ext not in ECG_EXTENSIONS:
        raise FileValidationError(
            f"unsupported ECG file type {ext or '(none)'}; allowed: "
            + ", ".join(sorted(ECG_EXTENSIONS))
        )
    _require_size(size, max_bytes, "ECG file")
    _require_content_type(content_type, ECG_CONTENT_TYPES, ext)
    return ext


def sniff_image_type(data: bytes) -> str | None:
    """Detect the real image type from magic bytes (None when unknown)."""
    if len(data) < 12:
        return None
    for signature, mime in _MAGIC_SIGNATURES:
        if data.startswith(signature):
            return mime
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    return None


def verify_image_magic(data: bytes, *, expected_ext: str) -> None:
    """Ensure the payload really is the image format it claims to be."""
    detected = sniff_image_type(data)
    if detected is None:
        raise FileValidationError("file content is not a recognised image (bad magic bytes)")
    accepted = {
        ".png": {"image/png"},
        ".jpg": {"image/jpeg"},
        ".jpeg": {"image/jpeg"},
        ".webp": {"image/webp"},
        ".tif": {"image/tiff"},
        ".tiff": {"image/tiff"},
    }[expected_ext]
    if detected not in accepted:
        raise FileValidationError(
            f"file content ({detected}) does not match the extension {expected_ext}"
        )


def verify_ecg_payload(data: bytes, *, ext: str) -> None:
    """Cheap sanity check of the ECG payload before it is persisted."""
    if not data:
        raise FileValidationError("uploaded ECG file is empty")
    if ext == ".npy":
        if not data.startswith(b"\x93NUMPY"):
            raise FileValidationError("file is not a valid .npy array")
        return
    if ext == ".npz":
        if not data.startswith(b"PK\x03\x04"):
            raise FileValidationError("file is not a valid .npz archive")
        return
    if ext == ".dat":
        if len(data) < 2:
            raise FileValidationError("binary ECG file is too short")
        return
    # csv / tsv / txt must decode and contain at least one digit
    text: str | None = None
    for encoding in ("utf-8", "utf-8-sig", "latin-1"):
        try:
            text = data.decode(encoding)
            break
        except UnicodeDecodeError:
            continue
    if text is None:
        raise FileValidationError("ECG text file could not be decoded")
    if not any(ch.isdigit() for ch in text[:4096]):
        raise FileValidationError("ECG file does not appear to contain numeric samples")
    if not any(d in text[:4096] for d in _NUMERIC_DELIMITERS):
        raise FileValidationError("ECG text file has no column separators")


# --------------------------------------------------------------------------- #
# text normalisation shared by API schemas
# --------------------------------------------------------------------------- #
def clean_name(value: str) -> str:
    """Trim + collapse whitespace in a personal name.

    Names typed in ALL CAPS are a common data-entry artifact, so they are
    title-cased; mixed-case input keeps its original casing ("McDonald").
    """
    cleaned = " ".join(value.split())
    if not cleaned:
        raise ValueError("name must not be blank")
    if cleaned.isupper() and len(cleaned) > 1:
        cleaned = cleaned.title()
    return cleaned


# --------------------------------------------------------------------------- #
# internals
# --------------------------------------------------------------------------- #
def _require_filename(filename: str) -> str:
    if not filename or not filename.strip():
        raise FileValidationError("a file name is required")
    if len(filename) > 255:
        raise FileValidationError("file name is too long (max 255 characters)")
    ext = extension_of(filename)
    if not ext:
        raise FileValidationError("file has no extension")
    return ext


def _require_size(size: int, max_bytes: int, label: str) -> None:
    if size <= 0:
        raise FileValidationError(f"uploaded {label} is empty")
    if size > max_bytes:
        limit_mb = max_bytes // (1024 * 1024)
        raise FileValidationError(f"{label} exceeds the {limit_mb} MB limit")


def _require_content_type(
    content_type: str | None, allowed: frozenset[str], ext: str
) -> None:
    normalised = (content_type or "").split(";")[0].strip().lower()
    if normalised in allowed:
        return
    # Some tools send an empty / generic type - fall back to trusting the
    # extension (the magic-byte check still runs for images).
    if normalised in ("", "application/octet-stream"):
        return
    raise FileValidationError(
        f"unsupported content type {normalised!r} for {ext} upload"
    )

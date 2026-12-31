"""Upload validation rules (extension, MIME, size, magic bytes)."""
from pathlib import PurePath

import pytest

from app.core.config import settings
from app.utils.validators import (
    FileValidationError,
    extension_of,
    sniff_image_type,
    validate_ecg_upload,
    validate_image_upload,
    verify_ecg_payload,
    verify_image_magic,
)

PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64
JPEG = b"\xff\xd8\xff\xe0" + b"\x00" * 64
WEBP = b"RIFF" + (128).to_bytes(4, "little") + b"WEBP" + b"\x00" * 64
TIFF = b"II\x2a\x00" + b"\x00" * 64
PDF = b"%PDF-1.7\n" + b"\x00" * 64

MAX_IMAGE = 5 * 1024 * 1024
MAX_ECG = 20 * 1024 * 1024


# --------------------------------------------------------------------------- #
# helpers
# --------------------------------------------------------------------------- #
def test_extension_of_is_case_insensitive():
    assert extension_of("Retina.PNG") == ".png"
    assert extension_of("no_extension") == ""


def test_settings_derive_byte_limits_from_mb():
    assert settings.max_image_bytes == settings.max_image_mb * 1024 * 1024
    assert settings.max_ecg_bytes == settings.max_ecg_mb * 1024 * 1024


# --------------------------------------------------------------------------- #
# images
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize(
    ("filename", "content_type"),
    [
        ("eye.png", "image/png"),
        ("eye.JPG", "image/jpeg"),
        ("eye.webp", "image/webp"),
        ("eye.tiff", "image/tiff"),
        ("eye.png", "application/octet-stream"),  # generic type tolerated
    ],
)
def test_valid_image_upload_is_accepted(filename, content_type):
    ext = validate_image_upload(
        filename=filename, content_type=content_type, size=1024, max_bytes=MAX_IMAGE
    )
    assert ext == PurePath(filename).suffix.lower()


def test_image_rejects_disallowed_extension():
    with pytest.raises(FileValidationError, match="unsupported image type"):
        validate_image_upload(
            filename="eye.gif", content_type="image/gif", size=10, max_bytes=MAX_IMAGE
        )


def test_image_rejects_wrong_content_type():
    with pytest.raises(FileValidationError, match="content type"):
        validate_image_upload(
            filename="eye.png", content_type="text/html", size=10, max_bytes=MAX_IMAGE
        )


def test_image_rejects_empty_and_oversized_payloads():
    with pytest.raises(FileValidationError, match="empty"):
        validate_image_upload(
            filename="eye.png", content_type="image/png", size=0, max_bytes=MAX_IMAGE
        )
    with pytest.raises(FileValidationError, match="limit"):
        validate_image_upload(
            filename="eye.png",
            content_type="image/png",
            size=MAX_IMAGE + 1,
            max_bytes=MAX_IMAGE,
        )


def test_image_requires_a_filename():
    with pytest.raises(FileValidationError, match="file name"):
        validate_image_upload(filename="", content_type="image/png", size=10, max_bytes=MAX_IMAGE)


def test_magic_bytes_detect_real_type():
    assert sniff_image_type(PNG) == "image/png"
    assert sniff_image_type(JPEG) == "image/jpeg"
    assert sniff_image_type(WEBP) == "image/webp"
    assert sniff_image_type(TIFF) == "image/tiff"
    assert sniff_image_type(PDF) is None


def test_magic_bytes_must_match_extension():
    verify_image_magic(PNG, expected_ext=".png")
    # a real JPEG wearing a .png extension must be refused
    with pytest.raises(FileValidationError, match="does not match the extension"):
        verify_image_magic(JPEG, expected_ext=".png")
    # unrecognised content (e.g. a PDF) is refused before extension checks
    with pytest.raises(FileValidationError, match="magic bytes"):
        verify_image_magic(PDF, expected_ext=".png")
    with pytest.raises(FileValidationError, match="magic bytes"):
        verify_image_magic(b"short", expected_ext=".png")


# --------------------------------------------------------------------------- #
# ecg files
# --------------------------------------------------------------------------- #
def test_valid_csv_upload_is_accepted():
    ext = validate_ecg_upload(
        filename="mitbih.csv", content_type="text/csv", size=2048, max_bytes=MAX_ECG
    )
    assert ext == ".csv"


def test_ecg_rejects_disallowed_extension():
    with pytest.raises(FileValidationError, match="unsupported ECG file type"):
        validate_ecg_upload(
            filename="signal.exe", content_type="text/plain", size=10, max_bytes=MAX_ECG
        )


def test_ecg_rejects_oversized_payload():
    with pytest.raises(FileValidationError, match="limit"):
        validate_ecg_upload(
            filename="mitbih.csv",
            content_type="text/csv",
            size=MAX_ECG + 1,
            max_bytes=MAX_ECG,
        )


def test_ecg_text_payload_must_contain_samples():
    verify_ecg_payload(b"0.01,-0.02,0.03\n0.1,0.2,0.3\n", ext=".csv")
    with pytest.raises(FileValidationError, match="empty"):
        verify_ecg_payload(b"", ext=".csv")
    with pytest.raises(FileValidationError, match="numeric samples"):
        verify_ecg_payload(b"alpha,beta,gamma\n", ext=".csv")
    with pytest.raises(FileValidationError, match="column separators"):
        verify_ecg_payload(b"1234567890123456", ext=".csv")


def test_ecg_binary_payloads_are_sniffed():
    verify_ecg_payload(b"\x93NUMPY\x01\x00numpy" + b"\x00" * 8, ext=".npy")
    verify_ecg_payload(b"PK\x03\x04" + b"\x00" * 32, ext=".npz")
    verify_ecg_payload(b"\x00\x01\x02\x03", ext=".dat")

    with pytest.raises(FileValidationError, match="not a valid .npy"):
        verify_ecg_payload(b"0.1,0.2,0.3", ext=".npy")
    with pytest.raises(FileValidationError, match="not a valid .npz"):
        verify_ecg_payload(b"0.1,0.2,0.3", ext=".npz")

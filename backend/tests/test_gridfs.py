"""GridFS storage round-trips.

Requires a running MongoDB (`docker compose up -d mongo`); skipped otherwise.
"""
import pytest
from bson import ObjectId
from gridfs.errors import NoFile

from app.db import gridfs

pytestmark = pytest.mark.integration

PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 512


async def test_upload_then_download_roundtrip(db):
    file_id = await gridfs.upload_bytes(
        gridfs.IMAGE_BUCKET,
        PNG,
        filename="retina.png",
        content_type="image/png",
        metadata={"screening_type": "dr", "purpose": "source"},
    )
    assert isinstance(file_id, ObjectId)

    stored = await gridfs.download_bytes(gridfs.IMAGE_BUCKET, file_id)
    assert stored == PNG


async def test_file_metadata_is_persisted(db):
    file_id = await gridfs.upload_bytes(
        gridfs.ECG_BUCKET,
        b"0.1,0.2,0.3\n",
        filename="signal.csv",
        content_type="text/csv",
        metadata={"screening_type": "ecg"},
    )
    info = await gridfs.get_file_info(gridfs.ECG_BUCKET, file_id)
    assert info is not None
    assert info["length"] == len(b"0.1,0.2,0.3\n")
    assert info["contentType"] == "text/csv"
    assert info["metadata"] == {"screening_type": "ecg"}
    assert info["filename"] == "signal.csv"


async def test_bucket_isolation(db):
    """A file written to one bucket is not visible from another."""
    file_id = await gridfs.upload_bytes(
        gridfs.IMAGE_BUCKET, PNG, filename="retina.png", content_type="image/png"
    )
    with pytest.raises(NoFile):
        await gridfs.download_bytes(gridfs.REPORT_BUCKET, file_id)
    assert await gridfs.get_file_info(gridfs.REPORT_BUCKET, file_id) is None


async def test_streaming_iterator_yields_whole_file(db):
    payload = bytes(range(256)) * 512  # 128 KB -> multiple chunks
    file_id = await gridfs.upload_bytes(
        gridfs.ECG_BUCKET, payload, filename="big.bin", content_type="application/octet-stream"
    )
    stream = await gridfs.open_stream(gridfs.ECG_BUCKET, file_id)
    chunks = [chunk async for chunk in gridfs.iter_chunks(stream, chunk_size=16 * 1024)]
    assert b"".join(chunks) == payload
    assert len(chunks) > 1


async def test_missing_file_returns_none_stream_and_false_delete(db):
    missing = ObjectId()
    assert await gridfs.open_stream(gridfs.IMAGE_BUCKET, missing) is None
    assert await gridfs.delete_file(gridfs.IMAGE_BUCKET, missing) is False
    with pytest.raises(NoFile):
        await gridfs.download_bytes(gridfs.IMAGE_BUCKET, missing)


async def test_delete_file_removes_it(db):
    file_id = await gridfs.upload_bytes(
        gridfs.REPORT_BUCKET, b"%PDF-1.7", filename="r.pdf", content_type="application/pdf"
    )
    assert await gridfs.delete_file(gridfs.REPORT_BUCKET, file_id) is True
    assert await gridfs.get_file_info(gridfs.REPORT_BUCKET, file_id) is None


def test_unknown_bucket_is_rejected():
    with pytest.raises(ValueError, match="unknown GridFS bucket"):
        gridfs.get_bucket("secret_files")


def test_invalid_file_id_is_rejected():
    with pytest.raises(ValueError, match="invalid GridFS file id"):
        gridfs._coerce_id("not-an-objectid")

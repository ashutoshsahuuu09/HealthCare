"""GridFS helpers: store and stream binaries (images, heatmaps, ECG, PDFs).

Three buckets are used so an endpoint can authorise a download purely from the
bucket name (`image_files` vs `ecg_files` vs `report_files`).
"""
from __future__ import annotations

import logging
from typing import Any, AsyncIterator

from bson import ObjectId
from gridfs.errors import NoFile
from motor.motor_asyncio import AsyncIOMotorGridOut

# Re-exported so callers can use `gridfs.IMAGE_BUCKET` etc. directly.
from app.db.mongo import ECG_BUCKET, GRIDFS_BUCKETS, IMAGE_BUCKET, REPORT_BUCKET
from app.db.mongo import get_bucket, get_db

__all__ = [
    "CHUNK_SIZE",
    "ECG_BUCKET",
    "GRIDFS_BUCKETS",
    "IMAGE_BUCKET",
    "REPORT_BUCKET",
    "delete_file",
    "download_bytes",
    "files_collection",
    "get_file_info",
    "iter_chunks",
    "open_stream",
    "upload_bytes",
]

logger = logging.getLogger(__name__)

CHUNK_SIZE = 64 * 1024


def files_collection(bucket_name: str) -> str:
    """Name of the `<bucket>.files` collection for metadata queries."""
    return f"{bucket_name}.files"


async def upload_bytes(
    bucket_name: str,
    data: bytes,
    *,
    filename: str,
    content_type: str,
    metadata: dict[str, Any] | None = None,
) -> ObjectId:
    """Store raw bytes in GridFS and return the file id."""
    if not filename:
        raise ValueError("filename is required")
    file_id = ObjectId()
    bucket = get_bucket(bucket_name)
    # Motor/PyMongo expose a fixed signature for open_upload_stream, so the
    # id is assigned explicitly and extra fields go through GridIn.set().
    stream = bucket.open_upload_stream_with_id(
        file_id, filename, metadata=metadata or {}
    )
    await stream.set("contentType", content_type)
    await stream.write(data)
    await stream.close()
    logger.debug("stored %s/%s (%d bytes)", bucket_name, filename, len(data))
    return file_id


async def download_bytes(bucket_name: str, file_id: ObjectId | str) -> bytes:
    """Read a whole file back into memory."""
    bucket = get_bucket(bucket_name)
    stream = await bucket.open_download_stream(_coerce_id(file_id))
    return await stream.read()


async def open_stream(bucket_name: str, file_id: ObjectId | str) -> AsyncIOMotorGridOut:
    """Open a GridOut for chunked streaming (returns None when missing)."""
    bucket = get_bucket(bucket_name)
    try:
        return await bucket.open_download_stream(_coerce_id(file_id))
    except NoFile:
        return None


async def iter_chunks(
    stream: AsyncIOMotorGridOut, chunk_size: int = CHUNK_SIZE
) -> AsyncIterator[bytes]:
    """Yield the file body in chunks (used by StreamingResponse)."""
    while True:
        chunk = await stream.read(chunk_size)
        if not chunk:
            break
        yield chunk


async def get_file_info(bucket_name: str, file_id: ObjectId | str) -> dict[str, Any] | None:
    """Return the `<bucket>.files` document (length, contentType, metadata...)."""
    doc = await get_db()[files_collection(bucket_name)].find_one({"_id": _coerce_id(file_id)})
    return doc


async def delete_file(bucket_name: str, file_id: ObjectId | str) -> bool:
    """Delete a file (and its chunks). Returns False when already gone."""
    bucket = get_bucket(bucket_name)
    try:
        await bucket.delete(_coerce_id(file_id))
        return True
    except NoFile:
        return False


def _coerce_id(file_id: ObjectId | str) -> ObjectId:
    if isinstance(file_id, ObjectId):
        return file_id
    if ObjectId.is_valid(file_id):
        return ObjectId(file_id)
    raise ValueError(f"invalid GridFS file id: {file_id!r}")

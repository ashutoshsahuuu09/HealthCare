"""MongoDB connection management (Motor async driver).

The client is created lazily so it always binds to the event loop of the
caller - tests run one loop per test and call :func:`close_db` in teardown.
"""
from __future__ import annotations

import logging
from typing import Any

from motor.motor_asyncio import (
    AsyncIOMotorClient,
    AsyncIOMotorDatabase,
    AsyncIOMotorGridFSBucket,
)

from app.core.config import settings

logger = logging.getLogger(__name__)

# GridFS buckets - one per payload type so downloads can be authorised by type.
IMAGE_BUCKET = "image_files"  # retinal images + Grad-CAM heatmaps
ECG_BUCKET = "ecg_files"  # uploaded ECG signals + derived beat/signal JSON
REPORT_BUCKET = "report_files"  # generated PDF reports
GRIDFS_BUCKETS: tuple[str, ...] = (IMAGE_BUCKET, ECG_BUCKET, REPORT_BUCKET)

_client: AsyncIOMotorClient | None = None


def get_client() -> AsyncIOMotorClient:
    """Return (creating if needed) the shared Motor client."""
    global _client
    if _client is None:
        _client = AsyncIOMotorClient(
            settings.mongo_uri,
            tz_aware=True,
            uuidRepresentation="standard",
            serverSelectionTimeoutMS=settings.mongo_server_selection_timeout_ms,
        )
    return _client


async def connect_db() -> None:
    """Verify connectivity. Raises `pymongo.errors.ServerSelectionTimeoutError`."""
    await get_client().admin.command("ping")


async def close_db() -> None:
    """Close the client and drop the cached handle (loop-safe for tests)."""
    global _client
    if _client is not None:
        _client.close()
        _client = None


def get_db() -> AsyncIOMotorDatabase:
    """The configured application database."""
    return get_client()[settings.mongo_db_name]


def get_bucket(name: str) -> AsyncIOMotorGridFSBucket:
    """A GridFS bucket by name (see the `*_BUCKET` constants)."""
    if name not in GRIDFS_BUCKETS:
        raise ValueError(f"unknown GridFS bucket {name!r}; expected one of {GRIDFS_BUCKETS}")
    return AsyncIOMotorGridFSBucket(get_db(), bucket_name=name)


async def ping_db() -> dict[str, Any]:
    """Cheap health probe used by /health."""
    return await get_client().admin.command("ping")


# FastAPI dependency - used by route handlers from phase 2 onwards.
async def get_database() -> AsyncIOMotorDatabase:
    return get_db()

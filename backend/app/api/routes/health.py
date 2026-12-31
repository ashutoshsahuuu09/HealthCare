"""Liveness / readiness endpoints."""
from __future__ import annotations

import logging

from fastapi import APIRouter, Response

from app.core.config import settings
from app.db.mongo import ping_db

logger = logging.getLogger(__name__)

router = APIRouter(tags=["system"])


@router.get("/health", summary="API + database health probe")
async def health(response: Response) -> dict:
    """200 when MongoDB answers, 503 otherwise (used by Docker healthchecks)."""
    try:
        await ping_db()
        database = "up"
        status = "ok"
    except Exception as exc:  # noqa: BLE001 - probe must never raise
        logger.warning("mongo ping failed: %s", exc)
        database = "down"
        status = "degraded"
        response.status_code = 503
    return {
        "status": status,
        "database": database,
        "service": settings.app_name,
        "version": settings.app_version,
        "environment": settings.environment,
    }

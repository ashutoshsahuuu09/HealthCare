"""FastAPI application entry point.

Startup sequence (lifespan):
  1. refuse to boot in production with placeholder secrets
  2. connect to MongoDB
  3. apply `$jsonSchema` validators (create / collMod)
  4. create indexes

In development a broken MongoDB only degrades startup (logged loudly) so the
API can still boot for local frontend work; `/health` reports the real state.
"""
from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.router import api_router
from app.core.config import settings
from app.db.indexes import create_indexes
from app.db.mongo import close_db, connect_db, get_db
from app.db.validation import apply_schema_validators
from app.utils.validators import FileValidationError

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)-7s | %(name)s | %(message)s",
)
logger = logging.getLogger(__name__)

DISCLAIMER = "Screening aid, not a medical diagnosis."


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings.validate_runtime_secrets()
    try:
        await connect_db()
        await apply_schema_validators(get_db())
        await create_indexes(get_db())
        logger.info("database ready: %s", settings.mongo_db_name)
    except Exception as exc:
        if settings.is_production:
            raise
        logger.error(
            "database initialisation failed (%s) - starting in degraded mode. "
            "Run `docker compose up -d mongo` and restart the API.",
            exc,
        )
    yield
    await close_db()


app = FastAPI(
    title=settings.app_name,
    version=settings.app_version,
    description=(
        "Health screening support API.\n\n"
        f"**{DISCLAIMER}** Outputs are decision support for trained health "
        "workers and must be reviewed by a qualified professional."
    ),
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(api_router, prefix=settings.api_prefix)


@app.get("/", include_in_schema=False)
async def root(request: Request) -> JSONResponse:
    return JSONResponse(
        {
            "service": settings.app_name,
            "version": settings.app_version,
            "docs": str(request.url_for("openapi")),
            "health": f"{settings.api_prefix}/health",
            "disclaimer": DISCLAIMER,
        }
    )


@app.exception_handler(FileValidationError)
async def file_validation_handler(request: Request, exc: FileValidationError) -> JSONResponse:
    """Turn upload validation failures into a clean 400."""
    return JSONResponse(status_code=400, content={"detail": str(exc)})

"""Test bootstrap.

Order matters: the environment variables below are set *before* any `app.*`
module is imported, because `app.core.config.settings` is read at import time.
"""
from __future__ import annotations

import os

# Always use a dedicated test database so a local `pytest` can never touch
# development/production data.
os.environ["MONGO_DB_NAME"] = os.environ.get("TEST_MONGO_DB", "health_screening_test")
if "TEST_MONGO_URI" in os.environ:
    os.environ["MONGO_URI"] = os.environ["TEST_MONGO_URI"]
os.environ.setdefault("ENVIRONMENT", "test")
os.environ.setdefault("JWT_SECRET", "test-secret-value-not-for-production")

import httpx  # noqa: E402
import pytest  # noqa: E402
import pytest_asyncio  # noqa: E402

from app.core.config import settings  # noqa: E402
from app.db.indexes import create_indexes  # noqa: E402
from app.db.mongo import close_db, get_client, get_db  # noqa: E402
from app.db.validation import apply_schema_validators  # noqa: E402
from app.main import app  # noqa: E402

MONGO_URI_FOR_MESSAGES = os.environ.get("MONGO_URI", "mongodb://localhost:27017")

_MONGO_HINT = (
    "MongoDB is not reachable at {uri!r}. Start it with `docker compose up -d mongo` "
    "or point TEST_MONGO_URI at a running instance."
)


@pytest_asyncio.fixture(autouse=True)
async def _close_mongo_client():
    """Guarantee the loop-bound Motor client is discarded after every test.

    Without this, a fixture that fails mid-setup would leave a client bound to
    a dead event loop, breaking the *next* test with a confusing skip.
    """
    yield
    await close_db()


@pytest_asyncio.fixture
async def client():
    """httpx client wired to the ASGI app (one event loop per test)."""
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as http:
        yield http


@pytest.fixture
async def db():
    """Test database with validators + indexes applied, dropped afterwards."""
    try:
        await get_client().admin.command("ping")
    except Exception:  # noqa: BLE001 - any connectivity problem means "skip"
        await close_db()
        pytest.skip(_MONGO_HINT.format(uri=MONGO_URI_FOR_MESSAGES))

    database = get_db()
    try:
        await apply_schema_validators(database)
        await create_indexes(database)
    except Exception:
        await close_db()
        raise
    yield database

    await get_client().drop_database(settings.mongo_db_name)

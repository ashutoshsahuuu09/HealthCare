"""Test bootstrap.

Order matters: the environment variables below are set *before* any `app.*`
module is imported, because `app.core.config.settings` is read at import time.
"""
from __future__ import annotations

import os
from types import SimpleNamespace

# Always use a dedicated test database so a local `pytest` can never touch
# development/production data.
os.environ["MONGO_DB_NAME"] = os.environ.get("TEST_MONGO_DB", "health_screening_test")
if "TEST_MONGO_URI" in os.environ:
    os.environ["MONGO_URI"] = os.environ["TEST_MONGO_URI"]
os.environ.setdefault("ENVIRONMENT", "test")
os.environ.setdefault("JWT_SECRET", "test-secret-value-not-for-production")
# bcrypt is deliberately slow in production; the suite does not need to be.
os.environ.setdefault("BCRYPT_ROUNDS", "4")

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


# --------------------------------------------------------------------------- #
# phase 2 helpers: seeded accounts + live bearer tokens
# --------------------------------------------------------------------------- #
API_PREFIX = settings.api_prefix

# NOTE: `.test`/`.local` domains are rejected by email-validator (special-use),
# so demo addresses use the reserved `example.com` domain instead.
ADMIN_EMAIL = "admin@screening.example.com"
ADMIN_PASSWORD = "AdminPass123!"
WORKER_EMAIL = "worker@screening.example.com"
WORKER_PASSWORD = "WorkerPass123!"


async def insert_user(
    database,
    *,
    email: str,
    password: str,
    role: str,
    full_name: str = "Test User",
):
    """Insert an account directly, bypassing the admin-only register route."""
    from app.core.security import hash_password  # noqa: PLC0415 - after env setup
    from app.models.user import UserDoc  # noqa: PLC0415

    document = UserDoc(
        email=email,
        full_name=full_name,
        password_hash=hash_password(password),
        role=role,
    )
    result = await database.users.insert_one(document.to_mongo())
    document.id = result.inserted_id  # back-fill the generated _id
    return document


def bearer(token: str) -> dict[str, str]:
    """Authorization header helper for the test suite."""
    return {"Authorization": f"Bearer {token}"}


@pytest_asyncio.fixture
async def accounts(client, db):
    """Seeded admin + health worker, each with a freshly issued JWT."""
    admin = await insert_user(
        db,
        email=ADMIN_EMAIL,
        password=ADMIN_PASSWORD,
        role="admin",
        full_name="Admin User",
    )
    worker = await insert_user(
        db,
        email=WORKER_EMAIL,
        password=WORKER_PASSWORD,
        role="health_worker",
        full_name="Health Worker",
    )

    async def _token(email: str, password: str) -> str:
        response = await client.post(
            f"{API_PREFIX}/auth/login",
            json={"email": email, "password": password},
        )
        assert response.status_code == 200, response.text
        return response.json()["access_token"]

    admin_token = await _token(ADMIN_EMAIL, ADMIN_PASSWORD)
    worker_token = await _token(WORKER_EMAIL, WORKER_PASSWORD)

    return SimpleNamespace(
        admin=SimpleNamespace(
            user=admin, email=ADMIN_EMAIL, password=ADMIN_PASSWORD, token=admin_token
        ),
        worker=SimpleNamespace(
            user=worker, email=WORKER_EMAIL, password=WORKER_PASSWORD, token=worker_token
        ),
    )
